#!/usr/bin/env python3
"""Verification harness for R20-T037 (exercises/practice/sieve)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

NAMED_CASES = ("no_primes_under_two", "find_first_prime", "find_primes_up_to_10")
EXERCISE_REL_PATH = Path("exercises/practice/sieve")
EXPECTED_MICRO_OUTPUTS = (
    "2 3 4 5 6 7 8 9 10",
    "2 3 4 5 6 7 8 9 10 11",
)


class CheckError(RuntimeError):
    """Raised when any verification step or assertion fails."""


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return the completed process."""
    return subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True, check=False)


def require_ok(cmd: list[str], cwd: Path, label: str) -> subprocess.CompletedProcess[str]:
    """Run a command and fail on non-zero exit status."""
    proc = run_cmd(cmd, cwd)
    if proc.returncode != 0:
        raise CheckError(
            f"{label} failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def load_enabled_test_count(toml_path: Path) -> int:
    """Count enabled test cases in .meta/tests.toml."""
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
    """Verify the working-tree learner stub is unsolved and fails to build."""
    for rel in solution_files:
        text = (exercise_dir / rel).read_text(encoding="utf-8")
        if "primes(" in text:
            raise CheckError(f"Learner stub {rel} unexpectedly declares or defines primes()")

    with tempfile.TemporaryDirectory(prefix="sieve_stub_") as tmp_dir:
        copy_dir = Path(tmp_dir) / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)
        require_ok(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            copy_dir,
            "Stub cmake configure",
        )
        build_proc = run_cmd(["cmake", "--build", "build"], copy_dir)
        if build_proc.returncode == 0:
            raise CheckError("Learner stub unexpectedly built successfully")
        return {"unsolved": True, "build_exit_code": build_proc.returncode}


def run_reference_suite(
    exercise_dir: Path,
    substitutions: list[tuple[Path, Path]],
    expected_count: int,
) -> dict[str, object]:
    """Copy the exercise to a temp dir, substitute reference files, build, and run tests."""
    with tempfile.TemporaryDirectory(prefix="sieve_ref_") as tmp_dir:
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


def verify_hints_and_micro_examples(exercise_dir: Path) -> list[dict[str, object]]:
    """Extract micro-examples from hints.md, compile/run them, and assert published outputs."""
    hints_path = exercise_dir / ".docs" / "hints.md"
    if not hints_path.exists():
        raise CheckError(f"Missing hints file: {hints_path}")
    text = hints_path.read_text(encoding="utf-8")

    for marker in ("std::iota", "https://en.cppreference.com/w/cpp/algorithm/iota"):
        if marker not in text:
            raise CheckError(f"hints.md missing required marker: {marker}")

    cpp_blocks = re.findall(r"```cpp\n(.*?)```", text, flags=re.DOTALL)
    text_blocks = [b.strip() for b in re.findall(r"```text\n(.*?)```", text, flags=re.DOTALL)]
    if len(cpp_blocks) != 2 or len(text_blocks) != 2:
        raise CheckError(
            f"Expected 2 cpp blocks and 2 text output blocks in hints.md, found {len(cpp_blocks)} cpp / {len(text_blocks)} text"
        )

    results: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="sieve_micro_") as tmp_dir:
        tmp = Path(tmp_dir)
        for idx, (code, published, expected) in enumerate(
            zip(cpp_blocks, text_blocks, EXPECTED_MICRO_OUTPUTS), start=1
        ):
            if "remove_if" in code or "primes(" in code:
                raise CheckError(f"Micro-example {idx} solves the whole exercise instead of a small snippet")
            src = tmp / f"micro_{idx}.cpp"
            exe = tmp / f"micro_{idx}"
            src.write_text(code, encoding="utf-8")
            require_ok(
                ["c++", "-std=c++17", "-Wall", "-Wextra", "-Wpedantic", "-Werror", str(src), "-o", str(exe)],
                tmp,
                f"Micro-example {idx} compile",
            )
            run_proc = require_ok([str(exe)], tmp, f"Micro-example {idx} run")
            actual = run_proc.stdout.strip()
            if actual != expected:
                raise CheckError(f"Micro-example {idx} output {actual!r} != expected {expected!r}")
            if published != actual:
                raise CheckError(f"Micro-example {idx} published output {published!r} != actual {actual!r}")
            results.append(
                {
                    "id": idx,
                    "label": "inclusive_range" if idx == 1 else "pitfall_off_by_one",
                    "expected": expected,
                    "published_in_hints": published,
                    "actual": actual,
                    "passed": True,
                }
            )
    return results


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
    micro_results = verify_hints_and_micro_examples(exercise_dir)

    payload = {
        "task": "R20-T037",
        "exercise": EXERCISE_REL_PATH.as_posix(),
        "named_cases": list(NAMED_CASES),
        "chosen_construct": "integer_range_std_iota",
        "config_resolved": {
            "solution": [p.as_posix() for p in resolved["solution"]],  # type: ignore[union-attr]
            "test": [p.as_posix() for p in resolved["test"]],  # type: ignore[union-attr]
            "example": [p.as_posix() for p in resolved["example"]],  # type: ignore[union-attr]
        },
        "learner_stub": stub_status,
        "tool_versions": get_tool_versions(repo_root),
        "executed_cases": suite_result["executed_cases"],
        "assertions_passed": suite_result["assertions_passed"],
        "assertions_failed": suite_result["assertions_failed"],
        "cases": suite_result["cases"],
        "micro_examples": micro_results,
    }

    (work_dir / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(
        f"PASS: {suite_result['executed_cases']} test cases executed "
        f"({suite_result['assertions_passed']} assertions passed, 0 failed); "
        f"named cases {list(NAMED_CASES)} passed; "
        f"both micro-examples verified; learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
