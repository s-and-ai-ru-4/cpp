#!/usr/bin/env python3
"""Verification check for exercises/practice/anagram reference refactor (R20-T044)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASELINE_CASES = [
    "no_matches",
    "detects_two_anagrams",
    "does_not_detect_anagram_subsets",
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


def run_in_temp(
    exercise_dir: Path, config: dict, cmake_bin: str, override_cpp: str | None = None
) -> dict:
    files = config["files"]
    with tempfile.TemporaryDirectory(prefix="r20_t044_") as tmp:
        tmp_ex = Path(tmp) / exercise_dir.name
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

        bld = run_cmd([cmake_bin, "--build", "build", "--target", exercise_dir.name], cwd=tmp_ex)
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

        baseline_out = {}
        for case_name in BASELINE_CASES:
            c_res = run_cmd([str(exe), case_name, "--reporter", "compact"], cwd=tmp_ex)
            if c_res.returncode != 0:
                raise RuntimeError(f"Baseline case '{case_name}' failed:\n{c_res.stdout}")
            baseline_out[case_name] = c_res.stdout.strip()

        return {
            "returncode": all_res.returncode,
            "executed_cases": executed_cases,
            "stdout": all_res.stdout.strip(),
            "baseline_cases": baseline_out,
        }


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    exercise_dir = repo_root / "exercises" / "practice" / "anagram"
    config = json.loads((exercise_dir / ".meta" / "config.json").read_text(encoding="utf-8"))
    cmake_bin = find_cmake()

    learner_files = [exercise_dir / rel for rel in config["files"]["solution"]]
    hashes_before = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}

    try:
        # Run refactored reference
        after_res = run_in_temp(exercise_dir, config, cmake_bin)

        # Run original HEAD reference for before/after comparison
        head_show = run_cmd(
            ["git", "show", "HEAD:exercises/practice/anagram/.meta/example.cpp"],
            cwd=repo_root,
        )
        if head_show.returncode != 0:
            raise RuntimeError(f"Could not read HEAD example.cpp:\n{head_show.stderr}")
        before_res = run_in_temp(exercise_dir, config, cmake_bin, override_cpp=head_show.stdout)

        if before_res["executed_cases"] != after_res["executed_cases"]:
            raise RuntimeError(
                f"Case count changed: before={before_res['executed_cases']}, after={after_res['executed_cases']}"
            )
        if before_res["stdout"] != after_res["stdout"]:
            raise RuntimeError("Before/after test outputs differ!")

        hashes_after = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}
        if hashes_before != hashes_after:
            raise RuntimeError("Learner stub files were modified!")

        cmake_ver = run_cmd([cmake_bin, "--version"], repo_root).stdout.splitlines()[0]
        cxx_ver = run_cmd(["c++", "--version"], repo_root).stdout.splitlines()[0]

        result = {
            "status": "PASS",
            "task_id": "R20-T044",
            "exercise": "exercises/practice/anagram",
            "before": before_res,
            "after": after_res,
            "outputs_match": True,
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
            f"PASS: R20-T044 ({after_res['executed_cases']} cases passed; before/after outputs match)."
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
