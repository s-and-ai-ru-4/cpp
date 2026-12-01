#!/usr/bin/env python3
"""Verification harness for R20-T038 (exercises/practice/minesweeper)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

NAMED_CASES = ("no rows", "no columns", "no mines")
EXERCISE_REL_PATH = Path("exercises/practice/minesweeper")
CHECKER_REL_PATH = Path("tools/course_checks/r20-t038.py")
DOC_REL_PATH = Path("docs/maintenance/minesweeper.md")


class CheckError(RuntimeError):
    """Raised when any verification step or assertion fails."""


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a command and return the completed process."""
    return subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True, check=False)


def require_ok(cmd: list[str], cwd: Path, label: str) -> subprocess.CompletedProcess[str]:
    """Run a command and raise CheckError if it exits non-zero."""
    proc = run_cmd(cmd, cwd)
    if proc.returncode != 0:
        raise CheckError(
            f"{label} failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def load_enabled_test_count(toml_path: Path) -> int:
    """Count enabled tests in .meta/tests.toml."""
    content = toml_path.read_text(encoding="utf-8")
    try:
        import tomllib

        data = tomllib.loads(content)
        return sum(
            1
            for entry in data.values()
            if isinstance(entry, dict) and entry.get("include", True) is not False
        )
    except ModuleNotFoundError:
        sections: list[dict[str, str]] = []
        current: dict[str, str] | None = None
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                current = {}
                sections.append(current)
            elif "=" in line and current is not None:
                key, val = [part.strip() for part in line.split("=", 1)]
                current[key] = val.strip('"')
        return sum(1 for s in sections if s.get("include", "true").lower() != "false")


def resolve_exercise_files(exercise_dir: Path) -> dict[str, object]:
    """Resolve solution, test, and example paths from .meta/config.json."""
    config = json.loads((exercise_dir / ".meta" / "config.json").read_text(encoding="utf-8"))
    files = config["files"]
    solution_files = [Path(p) for p in files["solution"]]
    test_files = [Path(p) for p in files["test"]]
    example_files = [Path(p) for p in files["example"]]

    sol_by_suffix = {p.suffix: p for p in solution_files}
    substitutions: list[tuple[Path, Path]] = []
    for ex_rel in example_files:
        if ex_rel.suffix not in sol_by_suffix:
            raise CheckError(f"No matching solution file for example {ex_rel}")
        substitutions.append((ex_rel, sol_by_suffix[ex_rel.suffix]))

    for rel in solution_files + test_files + example_files:
        if not (exercise_dir / rel).exists():
            raise CheckError(f"Configured file missing: {exercise_dir / rel}")

    return {
        "solution": solution_files,
        "test": test_files,
        "example": example_files,
        "substitutions": substitutions,
    }


def check_learner_stub_unsolved(exercise_dir: Path, solution_files: list[Path]) -> dict[str, object]:
    """Confirm the working-tree learner stub is unsolved and fails to build."""
    for rel in solution_files:
        text = (exercise_dir / rel).read_text(encoding="utf-8")
        if "annotate(" in text:
            raise CheckError(f"Learner stub {rel} unexpectedly declares or defines annotate()")

    with tempfile.TemporaryDirectory(prefix="minesweeper_stub_") as tmp_dir:
        copy_dir = Path(tmp_dir) / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)
        require_ok(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            copy_dir,
            "Stub cmake configure",
        )
        build_proc = run_cmd(["cmake", "--build", "build"], copy_dir)
        if build_proc.returncode == 0:
            raise CheckError("Learner stub unexpectedly built cleanly")
        return {"unsolved": True, "build_exit_code": build_proc.returncode}


def run_reference_suite(
    exercise_dir: Path,
    substitutions: list[tuple[Path, Path]],
    expected_count: int,
) -> dict[str, object]:
    """Copy the exercise into a temp dir, substitute reference, build, and run tests."""
    with tempfile.TemporaryDirectory(prefix="minesweeper_ref_") as tmp_dir:
        copy_dir = Path(tmp_dir) / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)

        for ex_rel, sol_rel in substitutions:
            shutil.copy2(copy_dir / ex_rel, copy_dir / sol_rel)

        require_ok(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            copy_dir,
            "CMake configure",
        )
        require_ok(["cmake", "--build", "build"], copy_dir, "CMake build")

        exe_path = copy_dir / "build" / exercise_dir.name
        if not exe_path.exists():
            raise CheckError(f"Generated test executable not found: {exe_path}")

        test_proc = require_ok(
            [str(exe_path), "-r", "xml", "-s"],
            copy_dir,
            "Exercise test executable",
        )

        root = ET.fromstring(test_proc.stdout)
        overall = root.find("./Group/OverallResults")
        if overall is None:
            raise CheckError("Missing Catch2 OverallResults element")

        successes = int(overall.attrib.get("successes", "0"))
        failures = int(overall.attrib.get("failures", "0"))
        cases: list[dict[str, object]] = []
        for tc in root.findall("./Group/TestCase"):
            tc_overall = tc.find("./OverallResult")
            passed = tc_overall is not None and tc_overall.attrib.get("success") == "true"
            expr = tc.find("./Expression")
            orig = (expr.findtext("Original") or "").strip() if expr is not None else ""
            exp = (expr.findtext("Expanded") or "").strip() if expr is not None else ""
            cases.append(
                {
                    "name": tc.attrib["name"],
                    "passed": passed,
                    "original": orig,
                    "expanded": exp,
                }
            )

        if len(cases) == 0 or successes == 0:
            raise CheckError("Zero-test run detected")
        if failures != 0 or not all(c["passed"] for c in cases):
            failed = [c["name"] for c in cases if not c["passed"]]
            raise CheckError(f"Assertion failure in cases: {failed}")
        if len(cases) != expected_count:
            raise CheckError(f"Executed {len(cases)} cases, expected {expected_count} from tests.toml")

        case_names = {c["name"] for c in cases}
        missing = [name for name in NAMED_CASES if name not in case_names]
        if missing:
            raise CheckError(f"Missing named baseline cases: {missing}")

        return {
            "executed_cases": len(cases),
            "assertions_passed": successes,
            "assertions_failed": failures,
            "cases": cases,
        }


def run_config_checker_tests(repo_root: Path, exercise_dir: Path) -> dict[str, object]:
    """Run tools/course_checks/r20-t038.py against real metadata and 3 invalid fixtures."""
    checker = repo_root / CHECKER_REL_PATH
    if not checker.is_file():
        raise CheckError(f"Missing path/configuration checker: {checker}")

    real_proc = require_ok(
        [sys.executable, str(checker), str(exercise_dir), "--json"],
        repo_root,
        "Real metadata validation",
    )
    real_payload = json.loads(real_proc.stdout)
    if not real_payload.get("ok"):
        raise CheckError(f"Real metadata check returned not ok: {real_payload}")

    fixtures = [
        ("missing_reference", "missing_reference", lambda copy_dir, cfg: (copy_dir / ".meta" / "example.cpp").unlink()),
        ("missing_test", "missing_test", lambda copy_dir, cfg: (copy_dir / "minesweeper_test.cpp").unlink()),
        (
            "outside_exercise",
            "outside_exercise",
            lambda copy_dir, cfg: cfg["files"]["solution"].append("../outside.cpp"),
        ),
    ]

    fixture_results: list[dict[str, object]] = []
    for name, expected_reason, mutate in fixtures:
        with tempfile.TemporaryDirectory(prefix=f"minesweeper_fix_{name}_") as tmp_dir:
            copy_dir = Path(tmp_dir) / "minesweeper"
            shutil.copytree(exercise_dir, copy_dir, symlinks=True)
            cfg_path = copy_dir / ".meta" / "config.json"
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            mutate(copy_dir, cfg)
            cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

            proc = run_cmd([sys.executable, str(checker), str(copy_dir), "--json"], repo_root)
            if proc.returncode == 0:
                raise CheckError(f"Invalid metadata fixture '{name}' unexpectedly passed")
            payload = json.loads(proc.stdout)
            if payload.get("reason") != expected_reason:
                raise CheckError(
                    f"Invalid fixture '{name}' failed with reason {payload.get('reason')!r}, expected {expected_reason!r}"
                )
            fixture_results.append(
                {
                    "fixture": name,
                    "expected_reason": expected_reason,
                    "actual_reason": payload.get("reason"),
                    "exit_code": proc.returncode,
                    "failed_as_intended": True,
                }
            )

    return {
        "real_config": real_payload,
        "invalid_fixtures": fixture_results,
    }


def verify_maintenance_doc(repo_root: Path) -> dict[str, object]:
    """Verify docs/maintenance/minesweeper.md names real paths and generated artifacts."""
    doc_path = repo_root / DOC_REL_PATH
    if not doc_path.is_file():
        raise CheckError(f"Missing maintenance doc: {doc_path}")
    text = doc_path.read_text(encoding="utf-8")
    required = (
        "exercises/practice/minesweeper/minesweeper.cpp",
        "exercises/practice/minesweeper/minesweeper.h",
        "exercises/practice/minesweeper/.meta/example.cpp",
        "exercises/practice/minesweeper/.meta/example.h",
        "exercises/practice/minesweeper/minesweeper_test.cpp",
        "exercises/practice/minesweeper/.meta/config.json",
        "Generated / Transient Artifacts",
        "tools/course_checks/r20-t038.py",
    )
    missing = [item for item in required if item not in text]
    if missing:
        raise CheckError(f"Maintenance doc missing expected items: {missing}")
    return {"path": DOC_REL_PATH.as_posix(), "verified": True}


def get_tool_versions(repo_root: Path) -> dict[str, str]:
    """Collect Python, CMake, and C++ compiler versions."""
    versions: dict[str, str] = {"python": sys.version.splitlines()[0]}
    for key, cmd in (("cmake", ["cmake", "--version"]), ("cxx", ["c++", "--version"])):
        proc = run_cmd(cmd, repo_root)
        versions[key] = (
            proc.stdout.splitlines()[0].strip()
            if proc.returncode == 0 and proc.stdout.strip()
            else "unavailable"
        )
    return versions


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    exercise_dir = repo_root / EXERCISE_REL_PATH

    resolved = resolve_exercise_files(exercise_dir)
    expected_count = load_enabled_test_count(exercise_dir / ".meta" / "tests.toml")
    stub_status = check_learner_stub_unsolved(exercise_dir, resolved["solution"])  # type: ignore[arg-type]
    suite_result = run_reference_suite(
        exercise_dir,
        resolved["substitutions"],  # type: ignore[arg-type]
        expected_count,
    )
    checker_results = run_config_checker_tests(repo_root, exercise_dir)
    doc_status = verify_maintenance_doc(repo_root)

    payload = {
        "task": "R20-T038",
        "exercise": EXERCISE_REL_PATH.as_posix(),
        "named_cases": list(NAMED_CASES),
        "config_resolved": {
            "solution": [p.as_posix() for p in resolved["solution"]],  # type: ignore[union-attr]
            "test": [p.as_posix() for p in resolved["test"]],  # type: ignore[union-attr]
            "example": [p.as_posix() for p in resolved["example"]],  # type: ignore[union-attr]
        },
        "learner_stub": stub_status,
        "maintenance_doc": doc_status,
        "metadata_checks": checker_results,
        "tool_versions": get_tool_versions(repo_root),
        "executed_cases": suite_result["executed_cases"],
        "assertions_passed": suite_result["assertions_passed"],
        "assertions_failed": suite_result["assertions_failed"],
        "cases": suite_result["cases"],
    }

    (work_dir / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(
        f"PASS: {suite_result['executed_cases']} test cases executed "
        f"({suite_result['assertions_passed']} assertions passed, 0 failed); "
        f"named cases {list(NAMED_CASES)} passed; "
        f"real config passed and 3 invalid fixtures failed as intended; learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
