#!/usr/bin/env python3
"""Course check for R20-T039 (isbn-verifier) testing pass, failure, zero-test, and hash invariance."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    exercise_dir = repo_root / "exercises" / "practice" / "isbn-verifier"
    config = json.loads((exercise_dir / ".meta" / "config.json").read_text(encoding="utf-8"))
    learner_files = [exercise_dir / rel for rel in config["files"]["solution"]]

    module_path = repo_root / "tools" / "course_checks" / "r20-t039.py"
    spec = importlib.util.spec_from_file_location("r20_t039", module_path)
    if spec is None or spec.loader is None:
        print(f"FAIL: Could not load {module_path}", file=sys.stderr)
        return 1
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    hashes_initial = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}

    try:
        # 1. Real reference run (all cases)
        ref_res = mod.run_isolated(repo_root)
        if ref_res["returncode"] != 0 or ref_res["executed_cases"] <= 0:
            raise RuntimeError("Real reference run failed")

        # Named cases check
        named_results = {}
        for case_name in mod.NAMED_CASES:
            c_res = mod.run_isolated(repo_root, test_filter=case_name)
            named_results[case_name] = {
                "returncode": c_res["returncode"],
                "executed_cases": c_res["executed_cases"],
                "stdout": c_res["stdout"],
            }

        # 2. Deliberately failing reference
        failing_cpp = (
            '#include "isbn_verifier.h"\n'
            "namespace isbn_verifier {\n"
            "bool is_valid(const std::string&) { return false; }\n"
            "}\n"
        )
        failing_rejected = False
        failing_error = ""
        try:
            mod.run_isolated(repo_root, override_cpp=failing_cpp)
        except RuntimeError as exc:
            failing_rejected = True
            failing_error = str(exc)
        if not failing_rejected:
            raise RuntimeError("Runner failed to reject deliberately failing reference!")

        # 3. Empty test selection (zero-test run)
        zero_rejected = False
        zero_error = ""
        try:
            mod.run_isolated(repo_root, test_filter="nonexistent_test_case_xyz")
        except RuntimeError as exc:
            zero_rejected = True
            zero_error = str(exc)
        if not zero_rejected:
            raise RuntimeError("Runner failed to reject empty test selection!")

        hashes_final = {str(p.relative_to(repo_root)): sha256_file(p) for p in learner_files}
        if hashes_initial != hashes_final:
            raise RuntimeError("Learner stub files were modified!")

        cmake_bin = mod.find_cmake()
        cmake_ver = subprocess.run(
            [cmake_bin, "--version"], cwd=repo_root, text=True, capture_output=True, check=False
        ).stdout.splitlines()[0]
        cxx_ver = subprocess.run(
            ["c++", "--version"], cwd=repo_root, text=True, capture_output=True, check=False
        ).stdout.splitlines()[0]

        result = {
            "status": "PASS",
            "task_id": "R20-T039",
            "exercise": "exercises/practice/isbn-verifier",
            "reference_run": {
                "returncode": ref_res["returncode"],
                "executed_cases": ref_res["executed_cases"],
                "stdout": ref_res["stdout"],
            },
            "named_cases": named_results,
            "failing_reference_rejected": failing_rejected,
            "failing_reference_detail": failing_error.splitlines()[0] if failing_error else "",
            "zero_test_rejected": zero_rejected,
            "zero_test_detail": zero_error.splitlines()[0] if zero_error else "",
            "learner_hashes_before": hashes_initial,
            "learner_hashes_after": hashes_final,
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
            f"PASS: R20-T039 ({ref_res['executed_cases']} reference cases passed; failing reference and zero-test runs rejected)."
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
