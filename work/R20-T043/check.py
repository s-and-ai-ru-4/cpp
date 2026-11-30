#!/usr/bin/env python3
"""Mutation-driven regression check for exercises/practice/dnd-character (R20-T043)."""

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
    "ability modifier for score 3 is -4",
    "ability modifier for score 4 is -3",
    "ability modifier for score 5 is -3",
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
    m = re.search(r"Failed\s+(\d+)\s+test case.*?passed\s+(\d+)\s+test case", stdout, re.IGNORECASE)
    if m:
        return int(m.group(1)) + int(m.group(2))
    return 0


def run_variant(exercise_dir: Path, config: dict, cmake_bin: str, mutate: bool) -> dict:
    files = config["files"]
    with tempfile.TemporaryDirectory(prefix="r20_t043_") as tmp:
        tmp_ex = Path(tmp) / exercise_dir.name
        shutil.copytree(exercise_dir, tmp_ex, symlinks=True)

        for sol_rel, ex_rel in zip(files["solution"], files["example"]):
            shutil.copy2(tmp_ex / ex_rel, tmp_ex / sol_rel)

        if mutate:
            cpp_path = tmp_ex / files["solution"][0]
            original = cpp_path.read_text(encoding="utf-8")
            target = "return std::floor((static_cast<double>(score) - 10) / 2);"
            replacement = "return (score - 10) / 2;"
            if target not in original:
                raise RuntimeError("Could not locate modifier return statement to mutate")
            cpp_path.write_text(original.replace(target, replacement, 1), encoding="utf-8")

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
        named_out = {}
        for case_name in NAMED_CASES:
            c_res = run_cmd([str(exe), case_name, "--reporter", "compact"], cwd=tmp_ex)
            named_out[case_name] = {
                "returncode": c_res.returncode,
                "output": c_res.stdout.strip(),
            }

        return {
            "returncode": all_res.returncode,
            "stdout": all_res.stdout.strip(),
            "executed_cases": parse_case_count(all_res.stdout),
            "named_cases": named_out,
        }


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    exercise_dir = repo_root / "exercises" / "practice" / "dnd-character"
    config = json.loads((exercise_dir / ".meta" / "config.json").read_text(encoding="utf-8"))
    cmake_bin = find_cmake()

    learner_files = [exercise_dir / rel for rel in config["files"]["solution"]]
    hashes_before = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}

    try:
        ref_res = run_variant(exercise_dir, config, cmake_bin, mutate=False)
        if ref_res["returncode"] != 0:
            raise RuntimeError(f"Reference failed:\n{ref_res['stdout']}")
        if ref_res["executed_cases"] <= 0:
            raise RuntimeError("Zero-test run detected on reference!")
        for name in NAMED_CASES:
            if ref_res["named_cases"][name]["returncode"] != 0:
                raise RuntimeError(f"Reference failed named case '{name}'")

        mut_res = run_variant(exercise_dir, config, cmake_bin, mutate=True)
        if mut_res["returncode"] == 0:
            raise RuntimeError("Mutant unexpectedly passed all tests!")
        if mut_res["named_cases"]["ability modifier for score 3 is -4"]["returncode"] == 0:
            raise RuntimeError("Mutant was not rejected by 'ability modifier for score 3 is -4'")
        if mut_res["named_cases"]["ability modifier for score 5 is -3"]["returncode"] == 0:
            raise RuntimeError("Mutant was not rejected by 'ability modifier for score 5 is -3'")

        hashes_after = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}
        if hashes_before != hashes_after:
            raise RuntimeError("Learner stub files were modified!")

        cmake_ver = run_cmd([cmake_bin, "--version"], repo_root).stdout.splitlines()[0]
        cxx_ver = run_cmd(["c++", "--version"], repo_root).stdout.splitlines()[0]

        result = {
            "status": "PASS",
            "task_id": "R20-T043",
            "exercise": "exercises/practice/dnd-character",
            "mutant": "return (score - 10) / 2; (integer division truncating toward zero)",
            "smallest_rejecting_input": 3,
            "rejecting_test_uuid": "1e9ae1dc-35bd-43ba-aa08-e4b94c20fa37",
            "reference": ref_res,
            "mutant_run": mut_res,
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
            f"PASS: R20-T043 ({ref_res['executed_cases']} reference cases passed; mutant rejected by score 3 and score 5)."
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
