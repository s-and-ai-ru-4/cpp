#!/usr/bin/env python3
"""Verification harness for R20-T036 (exercises/practice/clock)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

NAMED_CASES = ("time_tests", "add_tests", "equal_tests")
EXERCISE_REL_PATH = Path("exercises/practice/clock")


class CheckError(RuntimeError):
    """Raised when any verification step or assertion fails."""


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a command in cwd and capture output."""
    return subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True, check=False)


def require_ok(cmd: list[str], cwd: Path, label: str) -> subprocess.CompletedProcess[str]:
    """Run a command and raise CheckError if exit status is non-zero."""
    proc = run_cmd(cmd, cwd)
    if proc.returncode != 0:
        raise CheckError(
            f"{label} failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def resolve_exercise_files(exercise_dir: Path) -> dict[str, list[Path] | list[tuple[Path, Path]]]:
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
            raise CheckError(f"Missing configured file: {exercise_dir / rel}")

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
        if "class clock" in text or "clock::at" in text:
            raise CheckError(f"Learner stub {rel} appears solved")

    with tempfile.TemporaryDirectory(prefix="clock_stub_") as tmp_dir:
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


def run_suite(
    exercise_dir: Path,
    file_mapping: dict[Path, Path],
    label: str,
) -> dict[str, object]:
    """Copy the exercise into a temp dir, apply file_mapping (src->dst), build, and run tests."""
    with tempfile.TemporaryDirectory(prefix=f"clock_{label}_") as tmp_dir:
        copy_dir = Path(tmp_dir) / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)

        for src_abs, dst_rel in file_mapping.items():
            shutil.copy2(src_abs, copy_dir / dst_rel)

        require_ok(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            copy_dir,
            f"{label} cmake configure",
        )
        require_ok(
            ["cmake", "--build", "build"],
            copy_dir,
            f"{label} cmake build",
        )

        exe_path = copy_dir / "build" / exercise_dir.name
        if not exe_path.exists():
            raise CheckError(f"{label} test executable not found: {exe_path}")

        test_proc = require_ok(
            [str(exe_path), "-r", "xml", "-s"],
            copy_dir,
            f"{label} test execution",
        )

        root = ET.fromstring(test_proc.stdout)
        overall = root.find("./Group/OverallResults")
        if overall is None:
            raise CheckError(f"{label}: missing Catch2 OverallResults element")

        successes = int(overall.attrib.get("successes", "0"))
        failures = int(overall.attrib.get("failures", "0"))
        cases: list[dict[str, object]] = []
        for tc in root.findall("./Group/TestCase"):
            tc_overall = tc.find("./OverallResult")
            passed = tc_overall is not None and tc_overall.attrib.get("success") == "true"
            sub_exprs = tc.findall("./Expression")
            cases.append(
                {
                    "name": tc.attrib["name"],
                    "passed": passed,
                    "assertions": len(sub_exprs),
                }
            )

        if len(cases) == 0 or successes == 0:
            raise CheckError(f"{label}: zero-test run detected")
        if failures != 0 or not all(c["passed"] for c in cases):
            failed = [c["name"] for c in cases if not c["passed"]]
            raise CheckError(f"{label}: test assertion failure in {failed}")

        case_names = {c["name"] for c in cases}
        missing = [name for name in NAMED_CASES if name not in case_names]
        if missing:
            raise CheckError(f"{label}: missing named cases {missing}")

        return {
            "executed_cases": len(cases),
            "assertions_passed": successes,
            "assertions_failed": failures,
            "cases": cases,
        }


def check_hints_file(exercise_dir: Path) -> dict[str, object]:
    """Verify hints.md includes the approach-selection comparison without a full listing."""
    hints_path = exercise_dir / ".docs" / "hints.md"
    if not hints_path.exists():
        raise CheckError(f"Missing hints file: {hints_path}")
    text = hints_path.read_text(encoding="utf-8")
    required_markers = (
        "Choosing a Data Representation",
        "minutes_since_midnight",
        "Worked Example",
        "at(1, -40)",
        "plus(2)",
    )
    missing = [m for m in required_markers if m not in text]
    if missing:
        raise CheckError(f"hints.md missing expected sections/markers: {missing}")
    if "ostringstream" in text:
        raise CheckError("hints.md should not include a full implementation listing")
    return {"path": hints_path.relative_to(exercise_dir.parents[2]).as_posix(), "verified": True}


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
    stub_status = check_learner_stub_unsolved(exercise_dir, resolved["solution"])  # type: ignore[arg-type]
    hints_status = check_hints_file(exercise_dir)

    ref_mapping = {
        exercise_dir / ex_rel: sol_rel
        for ex_rel, sol_rel in resolved["substitutions"]  # type: ignore[misc]
    }
    alt_mapping = {
        work_dir / "alt_clock.cpp": Path("clock.cpp"),
        work_dir / "alt_clock.h": Path("clock.h"),
    }

    ref_result = run_suite(exercise_dir, ref_mapping, "reference")
    alt_result = run_suite(exercise_dir, alt_mapping, "alternative")

    if ref_result["cases"] != alt_result["cases"]:
        raise CheckError("Reference and alternative implementations differ on test results")

    payload = {
        "task": "R20-T036",
        "exercise": EXERCISE_REL_PATH.as_posix(),
        "named_cases": list(NAMED_CASES),
        "config_resolved": {
            "solution": [p.as_posix() for p in resolved["solution"]],  # type: ignore[union-attr]
            "test": [p.as_posix() for p in resolved["test"]],  # type: ignore[union-attr]
            "example": [p.as_posix() for p in resolved["example"]],  # type: ignore[union-attr]
        },
        "learner_stub": stub_status,
        "hints": hints_status,
        "tool_versions": get_tool_versions(repo_root),
        "reference_approach": {
            "representation": "Normalized (hour_, minute_) pair (8 bytes, conditional clean())",
            "executed_cases": ref_result["executed_cases"],
            "assertions_passed": ref_result["assertions_passed"],
            "assertions_failed": ref_result["assertions_failed"],
            "cases": ref_result["cases"],
        },
        "alternative_approach": {
            "representation": "Single minutes_since_midnight_ int in [0, 1439] (4 bytes, modulo normalization)",
            "executed_cases": alt_result["executed_cases"],
            "assertions_passed": alt_result["assertions_passed"],
            "assertions_failed": alt_result["assertions_failed"],
            "cases": alt_result["cases"],
        },
        "both_approaches_agree": True,
    }

    (work_dir / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(
        f"PASS: reference ({ref_result['executed_cases']} cases, {ref_result['assertions_passed']} assertions) "
        f"and alternative ({alt_result['executed_cases']} cases, {alt_result['assertions_passed']} assertions) "
        f"agree on all cases including {list(NAMED_CASES)}; learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
