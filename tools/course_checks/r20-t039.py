#!/usr/bin/env python3
"""Isolated test runner for exercises/practice/isbn-verifier (R20-T039)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NAMED_CASES = [
    "valid_isbn",
    "invalid_isbn_check_digit",
    "valid_isbn_with_a_check_digit_of_10",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_cmake() -> str:
    for candidate in ("cmake", "/opt/homebrew/bin/cmake", "/usr/local/bin/cmake"):
        found = shutil.which(candidate)
        if found:
            return found
    raise FileNotFoundError("cmake executable not found")


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)


def parse_case_count(stdout: str) -> int:
    m = re.search(r"Passed\s+(?:all\s+)?(\d+)\s+test case", stdout)
    if m:
        return int(m.group(1))
    m = re.search(r"All tests passed\s+\(\d+\s+assertions in\s+(\d+)\s+test cases?\)", stdout)
    if m:
        return int(m.group(1))
    return 0


def run_isolated(
    repo_root: Path,
    test_filter: str | None = None,
    override_cpp: str | None = None,
) -> dict:
    exercise_dir = repo_root / "exercises" / "practice" / "isbn-verifier"
    config = json.loads((exercise_dir / ".meta" / "config.json").read_text(encoding="utf-8"))
    files = config["files"]
    cmake_bin = find_cmake()

    learner_files = [exercise_dir / rel for rel in files["solution"]]
    hashes_before = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}

    temp_root: Path | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="r20_t039_") as tmp:
            temp_root = Path(tmp)
            tmp_ex = temp_root / exercise_dir.name
            shutil.copytree(exercise_dir, tmp_ex, symlinks=True)

            for sol_rel, ex_rel in zip(files["solution"], files["example"]):
                shutil.copy2(tmp_ex / ex_rel, tmp_ex / sol_rel)

            if override_cpp is not None:
                (tmp_ex / files["solution"][0]).write_text(override_cpp, encoding="utf-8")

            cfg = run_cmd(
                [cmake_bin, "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
                cwd=tmp_ex,
            )
            if cfg.returncode != 0:
                raise RuntimeError(f"CMake configure failed:\n{cfg.stdout}\n{cfg.stderr}")

            bld = run_cmd(
                [cmake_bin, "--build", "build", "--target", exercise_dir.name],
                cwd=tmp_ex,
            )
            if bld.returncode != 0:
                raise RuntimeError(f"CMake build failed:\n{bld.stdout}\n{bld.stderr}")

            exe = tmp_ex / "build" / exercise_dir.name
            if not exe.exists():
                raise FileNotFoundError(f"Missing test executable: {exe}")

            cmd = [str(exe)]
            if test_filter is not None:
                cmd.append(test_filter)
            cmd.extend(["--reporter", "compact"])

            res = run_cmd(cmd, cwd=tmp_ex)
            executed_cases = parse_case_count(res.stdout)
            if res.returncode != 0:
                raise RuntimeError(
                    f"Test run failed (exit={res.returncode}):\n{res.stdout.strip()}\n{res.stderr.strip()}"
                )
            if executed_cases <= 0:
                raise RuntimeError(f"Zero-test run detected:\n{res.stdout.strip()}")

            return {
                "returncode": res.returncode,
                "executed_cases": executed_cases,
                "stdout": res.stdout.strip(),
                "temp_cleaned": True,
                "learner_hashes_before": hashes_before,
                "learner_hashes_after": {
                    str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files
                },
            }
    finally:
        hashes_after = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}
        if hashes_before != hashes_after:
            raise RuntimeError("Learner files were modified during isolated run!")
        if temp_root is not None and temp_root.exists():
            shutil.rmtree(temp_root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Isolated runner for isbn-verifier")
    parser.add_argument("--filter", default=None, help="Optional Catch2 test case filter")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    try:
        res = run_isolated(repo_root, test_filter=args.filter)
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    print(f"PASS: isbn-verifier ({res['executed_cases']} test cases passed).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
