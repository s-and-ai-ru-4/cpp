#!/usr/bin/env python3
"""Verification harness for R20-T034 (exercises/practice/roman-numerals)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

NAMED_BASELINE_CASES = ("1_is_i", "2_is_ii", "3_is_iii")
EXERCISE_REL_PATH = Path("exercises/practice/roman-numerals")


class CheckError(RuntimeError):
    """Raised when any verification step or assertion fails."""


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Execute a subprocess command and return the completed process."""
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        text=True,
        capture_output=True,
        check=False,
    )


def require_ok(cmd: list[str], cwd: Path, label: str) -> subprocess.CompletedProcess[str]:
    """Run a command and fail with diagnostics if its exit code is non-zero."""
    proc = run_cmd(cmd, cwd)
    if proc.returncode != 0:
        raise CheckError(
            f"{label} failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def load_enabled_tests_from_toml(toml_path: Path) -> list[str]:
    """Return enabled test descriptions from .meta/tests.toml."""
    content = toml_path.read_text(encoding="utf-8")
    try:
        import tomllib  # Python 3.11+

        data = tomllib.loads(content)
        enabled = []
        for entry in data.values():
            if isinstance(entry, dict) and entry.get("include", True) is not False:
                desc = entry.get("description", "")
                enabled.append(desc)
        return enabled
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
        return [
            sec.get("description", "")
            for sec in sections
            if sec.get("include", "true").lower() != "false"
        ]


def resolve_exercise_files(exercise_dir: Path) -> dict[str, object]:
    """Resolve solution, test, and example file mappings from .meta/config.json."""
    config_path = exercise_dir / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files = config["files"]
    solution_files = [Path(p) for p in files["solution"]]
    test_files = [Path(p) for p in files["test"]]
    example_files = [Path(p) for p in files["example"]]

    solution_by_suffix = {p.suffix: p for p in solution_files}
    example_to_solution: list[tuple[Path, Path]] = []
    for ex_rel in example_files:
        if ex_rel.suffix not in solution_by_suffix:
            raise CheckError(f"No matching solution file for example {ex_rel}")
        example_to_solution.append((ex_rel, solution_by_suffix[ex_rel.suffix]))

    for rel in solution_files + test_files + example_files:
        if not (exercise_dir / rel).exists():
            raise CheckError(f"Configured file missing: {exercise_dir / rel}")

    return {
        "solution": solution_files,
        "test": test_files,
        "example": example_files,
        "substitutions": example_to_solution,
    }


def check_learner_stub_unsolved(exercise_dir: Path, solution_files: list[Path]) -> dict[str, object]:
    """Verify the learner stub in the working tree is unsolved and fails to build."""
    stub_details: dict[str, object] = {}
    for rel in solution_files:
        text = (exercise_dir / rel).read_text(encoding="utf-8")
        if "convert(" in text:
            raise CheckError(f"Learner stub {rel} unexpectedly defines or declares convert()")

    with tempfile.TemporaryDirectory(prefix="roman_stub_") as tmp_dir:
        copy_dir = Path(tmp_dir) / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)
        require_ok(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            copy_dir,
            "Stub cmake configure",
        )
        build_proc = run_cmd(["cmake", "--build", "build"], copy_dir)
        if build_proc.returncode == 0:
            raise CheckError("Learner stub unexpectedly compiled successfully")
        stub_details = {
            "unsolved": True,
            "build_exit_code": build_proc.returncode,
        }
    return stub_details


def parse_expression_io(original: str, expanded: str) -> tuple[int | None, str, str]:
    """Extract input integer, expected numeral, and actual numeral from Catch2 strings."""
    orig_match = re.search(r'"([^"]*)"\s*==\s*roman_numerals::convert\((\d+)\)', original)
    exp_match = re.search(r'"([^"]*)"\s*==\s*"([^"]*)"', expanded)
    input_val = int(orig_match.group(2)) if orig_match else None
    expected_val = exp_match.group(1) if exp_match else (orig_match.group(1) if orig_match else "")
    actual_val = exp_match.group(2) if exp_match else ""
    return input_val, expected_val, actual_val


def run_reference_suite(
    exercise_dir: Path,
    substitutions: list[tuple[Path, Path]],
    cpp_override: str | None = None,
) -> dict[str, object]:
    """Copy the exercise to a temp dir, substitute reference files, build, and run tests."""
    with tempfile.TemporaryDirectory(prefix="roman_ref_") as tmp_dir:
        copy_dir = Path(tmp_dir) / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)

        for ex_rel, sol_rel in substitutions:
            dst = copy_dir / sol_rel
            if ex_rel.suffix == ".cpp" and cpp_override is not None:
                dst.write_text(cpp_override, encoding="utf-8")
            else:
                shutil.copy2(copy_dir / ex_rel, dst)

        require_ok(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            copy_dir,
            "CMake configure",
        )
        require_ok(
            ["cmake", "--build", "build"],
            copy_dir,
            "CMake build",
        )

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
            raise CheckError("Missing Catch2 OverallResults element in XML output")

        successes = int(overall.attrib.get("successes", "0"))
        failures = int(overall.attrib.get("failures", "0"))
        cases: list[dict[str, object]] = []
        for tc in root.findall("./Group/TestCase"):
            name = tc.attrib["name"]
            tc_overall = tc.find("./OverallResult")
            passed = tc_overall is not None and tc_overall.attrib.get("success") == "true"
            expr = tc.find("./Expression")
            orig = (expr.findtext("Original") or "").strip() if expr is not None else ""
            exp = (expr.findtext("Expanded") or "").strip() if expr is not None else ""
            input_val, expected_val, actual_val = parse_expression_io(orig, exp)
            cases.append(
                {
                    "name": name,
                    "input": input_val,
                    "expected": expected_val,
                    "actual": actual_val,
                    "passed": passed,
                }
            )

        if len(cases) == 0 or successes == 0:
            raise CheckError("Zero-test run detected")
        if failures != 0 or not all(case["passed"] for case in cases):
            failed_names = [c["name"] for c in cases if not c["passed"]]
            raise CheckError(f"Test assertion failure in cases: {failed_names}")

        case_names = {c["name"] for c in cases}
        missing_baseline = [name for name in NAMED_BASELINE_CASES if name not in case_names]
        if missing_baseline:
            raise CheckError(f"Missing named baseline cases: {missing_baseline}")

        return {
            "executed_cases": len(cases),
            "assertions_passed": successes,
            "assertions_failed": failures,
            "cases": cases,
        }


def get_tool_versions(repo_root: Path) -> dict[str, str]:
    """Collect tool versions used for building and running the checks."""
    versions: dict[str, str] = {"python": sys.version.splitlines()[0]}
    for key, cmd in (
        ("cmake", ["cmake", "--version"]),
        ("cxx", ["c++", "--version"]),
    ):
        proc = run_cmd(cmd, repo_root)
        versions[key] = (
            proc.stdout.splitlines()[0].strip()
            if proc.returncode == 0 and proc.stdout.strip()
            else "unavailable"
        )
    return versions


def get_git_before_example(repo_root: Path) -> str | None:
    """Fetch the pre-refactor .meta/example.cpp from main if available and different."""
    proc = run_cmd(
        ["git", "show", f"main:{EXERCISE_REL_PATH.as_posix()}/.meta/example.cpp"],
        repo_root,
    )
    if proc.returncode != 0 or not proc.stdout:
        return None
    current = (repo_root / EXERCISE_REL_PATH / ".meta" / "example.cpp").read_text(encoding="utf-8")
    return proc.stdout if proc.stdout != current else None


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    exercise_dir = repo_root / EXERCISE_REL_PATH

    resolved = resolve_exercise_files(exercise_dir)
    enabled_descriptions = load_enabled_tests_from_toml(exercise_dir / ".meta" / "tests.toml")

    stub_status = check_learner_stub_unsolved(exercise_dir, resolved["solution"])
    after_run = run_reference_suite(exercise_dir, resolved["substitutions"])

    if after_run["executed_cases"] != len(enabled_descriptions):
        raise CheckError(
            f"Executed {after_run['executed_cases']} cases, expected {len(enabled_descriptions)} from tests.toml"
        )

    before_source = get_git_before_example(repo_root)
    before_comparison: dict[str, object]
    if before_source is not None:
        before_run = run_reference_suite(
            exercise_dir,
            resolved["substitutions"],
            cpp_override=before_source,
        )
        if before_run["cases"] != after_run["cases"]:
            raise CheckError("Before/after outputs differ across enabled test cases")
        before_comparison = {
            "source": "git:main",
            "executed_cases": before_run["executed_cases"],
            "all_cases_identical": True,
        }
    else:
        before_comparison = {
            "source": "not_applicable_same_as_main",
            "all_cases_identical": True,
        }

    results_payload = {
        "task": "R20-T034",
        "exercise": EXERCISE_REL_PATH.as_posix(),
        "named_baseline_cases": list(NAMED_BASELINE_CASES),
        "config_resolved": {
            "solution": [p.as_posix() for p in resolved["solution"]],
            "test": [p.as_posix() for p in resolved["test"]],
            "example": [p.as_posix() for p in resolved["example"]],
        },
        "learner_stub": stub_status,
        "tool_versions": get_tool_versions(repo_root),
        "executed_cases": after_run["executed_cases"],
        "assertions_passed": after_run["assertions_passed"],
        "assertions_failed": after_run["assertions_failed"],
        "before_after_comparison": before_comparison,
        "cases": after_run["cases"],
    }

    results_path = work_dir / "results.json"
    results_path.write_text(json.dumps(results_payload, indent=2) + "\n", encoding="utf-8")

    print(
        f"PASS: {after_run['executed_cases']} test cases executed "
        f"({after_run['assertions_passed']} assertions passed, 0 failed); "
        f"named baseline {list(NAMED_BASELINE_CASES)} passed; "
        f"learner stub unsolved; before/after match={before_comparison['all_cases_identical']}."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
