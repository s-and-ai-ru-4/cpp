#!/usr/bin/env python3
"""Contract & test verification check for exercises/practice/eliuds-eggs (R20-T040)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NAMED_CASES = [
    ("0 eggs", 0, 0),
    ("1 egg", 16, 1),
    ("4 eggs", 89, 4),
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
    return int(m.group(1)) if m else 0


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    exercise_dir = repo_root / "exercises" / "practice" / "eliuds-eggs"
    config = json.loads((exercise_dir / ".meta" / "config.json").read_text(encoding="utf-8"))
    files = config["files"]
    cmake_bin = find_cmake()

    learner_files = [exercise_dir / rel for rel in files["solution"]]
    hashes_before = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}

    try:
        with tempfile.TemporaryDirectory(prefix="r20_t040_") as tmp:
            tmp_ex = Path(tmp) / exercise_dir.name
            shutil.copytree(exercise_dir, tmp_ex, symlinks=True)

            for sol_rel, ex_rel in zip(files["solution"], files["example"]):
                shutil.copy2(tmp_ex / ex_rel, tmp_ex / sol_rel)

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

            all_res = run_cmd([str(exe), "--reporter", "compact"], cwd=tmp_ex)
            if all_res.returncode != 0:
                raise RuntimeError(f"Tests failed:\n{all_res.stdout}\n{all_res.stderr}")

            executed_cases = parse_case_count(all_res.stdout)
            if executed_cases <= 0:
                raise RuntimeError(f"Zero-test run detected:\n{all_res.stdout}")

            named_results = {}
            for case_name, input_val, expected_val in NAMED_CASES:
                c_res = run_cmd([str(exe), case_name, "--reporter", "compact"], cwd=tmp_ex)
                if c_res.returncode != 0:
                    raise RuntimeError(f"Named case '{case_name}' failed:\n{c_res.stdout}")
                named_results[case_name] = {
                    "input": input_val,
                    "binary": bin(input_val)[2:],
                    "expected": expected_val,
                    "returncode": c_res.returncode,
                    "output": c_res.stdout.strip(),
                }

        hashes_after = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}
        if hashes_before != hashes_after:
            raise RuntimeError("Learner stub files were modified!")

        cmake_ver = run_cmd([cmake_bin, "--version"], repo_root).stdout.splitlines()[0]
        cxx_ver = run_cmd(["c++", "--version"], repo_root).stdout.splitlines()[0]

        result = {
            "status": "PASS",
            "task_id": "R20-T040",
            "exercise": "exercises/practice/eliuds-eggs",
            "executed_cases": executed_cases,
            "all_tests_output": all_res.stdout.strip(),
            "named_cases": named_results,
            "learner_hashes_before": hashes_before,
            "learner_hashes_after": hashes_after,
            "tool_versions": {
                "python": sys.version.split()[0],
                "cmake": cmake_ver,
                "cxx": cxx_ver,
            },
        }
        (work_dir / "result.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
        print(
            f"PASS: R20-T040 ({executed_cases} cases passed; 0/1/4 eggs contract verified)."
        )
        return 0
    except Exception as exc:
        (work_dir / "result.json").write_text(
            json.dumps({"status": "FAIL", "error": str(exc)}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
