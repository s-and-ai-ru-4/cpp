#!/usr/bin/env python3
"""Focused reproducibility & verification check for exercises/practice/pig-latin (R20-T042)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ANCHOR_CASES = [
    "word beginning with a",
    "word beginning with e",
    "word beginning with i",
]

TIMESTAMP_LINE_RE = re.compile(r"^.*generated.*timestamp.*$", re.IGNORECASE | re.MULTILINE)
TEST_CASE_RE = re.compile(
    r'TEST_CASE\(\s*"([^"]+)"\s*,\s*"\[([0-9a-fA-F-]+)\]"\s*\)'
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_cmake() -> str:
    for candidate in ("cmake", "/opt/homebrew/bin/cmake", "/usr/local/bin/cmake"):
        found = shutil.which(candidate)
        if found:
            return found
    raise FileNotFoundError("cmake executable not found in PATH or standard locations")


def normalize_test_source(text: str) -> str:
    return TIMESTAMP_LINE_RE.sub("<TIMESTAMP>", text)


def parse_tests_toml(toml_path: Path) -> dict[str, dict]:
    with toml_path.open("rb") as f:
        data = tomllib.load(f)
    return {
        uuid: meta
        for uuid, meta in data.items()
        if isinstance(meta, dict) and meta.get("include", True) is not False
    }


def parse_cpp_test_cases(test_cpp_path: Path) -> list[tuple[str, str]]:
    text = test_cpp_path.read_text(encoding="utf-8")
    return TEST_CASE_RE.findall(text)


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def build_and_run_in_temp(exercise_dir: Path, config: dict, cmake_bin: str) -> dict:
    files = config["files"]
    solution_files = files["solution"]
    example_files = files["example"]
    test_files = files["test"]

    with tempfile.TemporaryDirectory(prefix="r20_t042_") as tmp:
        tmp_ex = Path(tmp) / exercise_dir.name
        shutil.copytree(exercise_dir, tmp_ex, symlinks=True)

        # Substitute reference implementation into solution paths inside temp copy only
        for sol_rel, ex_rel in zip(solution_files, example_files):
            shutil.copy2(tmp_ex / ex_rel, tmp_ex / sol_rel)

        cfg_res = run_cmd(
            [cmake_bin, "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            cwd=tmp_ex,
        )
        if cfg_res.returncode != 0:
            raise RuntimeError(f"CMake configure failed:\n{cfg_res.stdout}\n{cfg_res.stderr}")

        bld_res = run_cmd([cmake_bin, "--build", "build"], cwd=tmp_ex)
        if bld_res.returncode != 0:
            raise RuntimeError(f"CMake build failed:\n{bld_res.stdout}\n{bld_res.stderr}")

        exe_path = tmp_ex / "build" / exercise_dir.name
        if not exe_path.exists():
            raise FileNotFoundError(f"Expected test executable not found: {exe_path}")

        test_res = run_cmd([str(exe_path), "--reporter", "compact"], cwd=tmp_ex)
        if test_res.returncode != 0:
            raise RuntimeError(
                f"Test executable exited {test_res.returncode}:\n{test_res.stdout}\n{test_res.stderr}"
            )

        # Verify anchor cases individually
        anchor_results = {}
        for case_name in ANCHOR_CASES:
            a_res = run_cmd([str(exe_path), case_name, "--reporter", "compact"], cwd=tmp_ex)
            if a_res.returncode != 0:
                raise RuntimeError(
                    f"Anchor case '{case_name}' failed:\n{a_res.stdout}\n{a_res.stderr}"
                )
            anchor_results[case_name] = a_res.stdout.strip()

        # Parse executed test case count from Catch2 compact output
        m = re.search(r"Passed\s+(?:all\s+)?(\d+)\s+test case", test_res.stdout)
        if not m and re.search(r"Passed\s+both\s+2\s+test cases", test_res.stdout):
            executed_cases = 2
        else:
            if not m:
                m = re.search(r"All tests passed\s+\(\d+\s+assertions in\s+(\d+)\s+test cases?\)", test_res.stdout)
            executed_cases = int(m.group(1)) if m else 0
        if executed_cases <= 0:
            raise RuntimeError(f"Zero-test run detected! Output:\n{test_res.stdout}")

        test_contents = {
            tf: (tmp_ex / tf).read_text(encoding="utf-8") for tf in test_files
        }
        return {
            "executed_cases": executed_cases,
            "test_stdout": test_res.stdout.strip(),
            "anchor_results": anchor_results,
            "test_contents": test_contents,
        }


def run_check(repo_root: Path) -> dict:
    exercise_dir = repo_root / "exercises" / "practice" / "pig-latin"
    meta_dir = exercise_dir / ".meta"
    config = json.loads((meta_dir / "config.json").read_text(encoding="utf-8"))
    cmake_bin = find_cmake()

    # Hash learner solution files before
    learner_files = [exercise_dir / rel for rel in config["files"]["solution"]]
    hashes_before = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}

    # Verify tests.toml -> pig_latin_test.cpp UUID mapping
    enabled_toml = parse_tests_toml(meta_dir / "tests.toml")
    test_cpp_path = exercise_dir / config["files"]["test"][0]
    cpp_cases = parse_cpp_test_cases(test_cpp_path)
    cpp_uuids = {uuid for _, uuid in cpp_cases}
    cpp_names = {name for name, _ in cpp_cases}

    missing_in_cpp = sorted(set(enabled_toml.keys()) - cpp_uuids)
    extra_in_cpp = sorted(cpp_uuids - set(enabled_toml.keys()))
    if missing_in_cpp or extra_in_cpp:
        raise RuntimeError(
            f"UUID mismatch between tests.toml and {test_cpp_path.name}: "
            f"missing={missing_in_cpp}, extra={extra_in_cpp}"
        )

    for anchor in ANCHOR_CASES:
        if anchor not in cpp_names:
            raise RuntimeError(f"Anchor case '{anchor}' missing from {test_cpp_path.name}")

    # Run twice in fresh temporary copies and compare test files
    run1 = build_and_run_in_temp(exercise_dir, config, cmake_bin)
    run2 = build_and_run_in_temp(exercise_dir, config, cmake_bin)

    for tf in config["files"]["test"]:
        norm1 = normalize_test_source(run1["test_contents"][tf])
        norm2 = normalize_test_source(run2["test_contents"][tf])
        if norm1 != norm2:
            raise RuntimeError(f"Test file {tf} differed between two isolated runs!")

    if run1["executed_cases"] != len(enabled_toml):
        raise RuntimeError(
            f"Executed {run1['executed_cases']} cases, expected {len(enabled_toml)} enabled in tests.toml"
        )

    # Hash learner solution files after
    hashes_after = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}
    if hashes_before != hashes_after:
        raise RuntimeError("Learner solution files were modified during check!")

    # Tool versions
    cmake_ver = run_cmd([cmake_bin, "--version"], repo_root).stdout.splitlines()[0]
    cxx_ver = run_cmd(["c++", "--version"], repo_root).stdout.splitlines()[0]

    return {
        "task_id": "R20-T042",
        "exercise": "exercises/practice/pig-latin",
        "enabled_toml_cases": len(enabled_toml),
        "executed_cases_run1": run1["executed_cases"],
        "executed_cases_run2": run2["executed_cases"],
        "anchor_cases": ANCHOR_CASES,
        "anchor_results": run1["anchor_results"],
        "reproducible_test_files": True,
        "learner_hashes_before": hashes_before,
        "learner_hashes_after": hashes_after,
        "tool_versions": {
            "python": sys.version.split()[0],
            "cmake": cmake_ver,
            "cxx": cxx_ver,
        },
        "test_output_run1": run1["test_stdout"],
    }


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    try:
        result = run_check(repo_root)
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    print(
        f"PASS: R20-T042 pig-latin verified ({result['executed_cases_run1']} cases passed in both isolated runs)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
