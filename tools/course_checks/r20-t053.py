#!/usr/bin/env python3
"""Reusable contract and mutant-rejection check for exercises/practice/kindergarten-garden (R20-T053)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

EXERCISE_NAME = "kindergarten-garden"
ANCHOR_CASES = (
    "garden with single student",
    "different garden with single student",
    "garden with two students",
)
REJECTING_CASE = "garden with two students"
MUTATION_TARGET = "2 * (student.at(0) - 'A')"
MUTATION_REPLACEMENT = "(student.at(0) - 'A')"

CATCH_PASS_RE = re.compile(
    r"All tests passed \((\d+) assertions? in (\d+) test cases?\)"
)
CATCH_FAIL_SUMMARY_RE = re.compile(
    r"test cases:\s*(\d+)\s*\|\s*(\d+)\s*passed\s*\|\s*(\d+)\s*failed"
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_checked(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"cwd: {cwd}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def tool_version(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return f"unavailable (exit {proc.returncode})"
    lines = (proc.stdout or proc.stderr).strip().splitlines()
    return lines[0] if lines else "unknown"


def resolve_exercise_files(ex_dir: Path) -> dict[str, list[Path]]:
    config_path = ex_dir / ".meta" / "config.json"
    if not config_path.is_file():
        raise FileNotFoundError(f"Missing config.json: {config_path}")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files = config.get("files", {})
    resolved: dict[str, list[Path]] = {}
    for key in ("solution", "test", "example"):
        entries = files.get(key)
        if not entries or not isinstance(entries, list):
            raise ValueError(f"Missing or invalid files.{key} in {config_path}")
        resolved[key] = [ex_dir / rel for rel in entries]
        for p in resolved[key]:
            if not p.is_file():
                raise FileNotFoundError(f"Resolved {key} file does not exist: {p}")
    return resolved


def load_enabled_toml_cases(tests_toml: Path) -> list[dict[str, str]]:
    data = tomllib.loads(tests_toml.read_text(encoding="utf-8"))
    enabled: list[dict[str, str]] = []
    for uuid, meta in data.items():
        if not isinstance(meta, dict) or meta.get("include", True) is False:
            continue
        enabled.append({"uuid": uuid, "description": meta.get("description", "")})
    return enabled


def substitute_reference(copy_dir: Path, files: dict[str, list[Path]], ex_dir: Path) -> None:
    solution_by_ext = {p.suffix: copy_dir / p.relative_to(ex_dir) for p in files["solution"]}
    for ex_src in files["example"]:
        src = copy_dir / ex_src.relative_to(ex_dir)
        dst = solution_by_ext.get(src.suffix)
        if dst is None:
            raise ValueError(f"No matching solution file for {src}")
        shutil.copy2(src, dst)


def find_executable(build_dir: Path) -> Path:
    for cand in (
        build_dir / EXERCISE_NAME,
        build_dir / f"{EXERCISE_NAME}.exe",
        build_dir / "Debug" / f"{EXERCISE_NAME}.exe",
    ):
        if cand.is_file():
            return cand
    raise FileNotFoundError(f"Test executable not found in {build_dir}")


def prepare_and_build(
    copy_dir: Path,
    ex_dir: Path,
    files: dict[str, list[Path]],
    mutate: bool = False,
) -> Path:
    shutil.copytree(ex_dir, copy_dir)
    dotfiles = sorted(p.name for p in copy_dir.iterdir() if p.name.startswith("."))
    if ".meta" not in dotfiles or ".docs" not in dotfiles:
        raise AssertionError(f"Expected .meta and .docs in temp copy, got {dotfiles}")

    substitute_reference(copy_dir, files, ex_dir)

    if mutate:
        cpp_path = copy_dir / "kindergarten_garden.cpp"
        original_src = cpp_path.read_text(encoding="utf-8")
        if MUTATION_TARGET not in original_src:
            raise AssertionError(f"Mutation target not found: {MUTATION_TARGET}")
        mutated_src = original_src.replace(MUTATION_TARGET, MUTATION_REPLACEMENT, 1)
        if mutated_src == original_src:
            raise AssertionError("Mutation produced no change")
        cpp_path.write_text(mutated_src, encoding="utf-8")

    run_checked(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=copy_dir)
    # Build the test binary target directly so mutant verification inspects binary exit code.
    run_checked(["cmake", "--build", "build", "--target", EXERCISE_NAME], cwd=copy_dir)
    return find_executable(copy_dir / "build")


def run_check(repo_root: Path, evidence_dir: Path | None = None) -> dict[str, object]:
    ex_dir = repo_root / "exercises" / "practice" / EXERCISE_NAME
    files = resolve_exercise_files(ex_dir)

    stub_hashes_before = {
        str(p.relative_to(repo_root)): sha256_file(p) for p in files["solution"]
    }
    for stub in files["solution"]:
        if "TODO: add your solution here" not in stub.read_text(encoding="utf-8"):
            raise AssertionError(f"Learner stub is not unsolved: {stub}")

    enabled_cases = load_enabled_toml_cases(ex_dir / ".meta" / "tests.toml")
    test_text = files["test"][0].read_text(encoding="utf-8")
    for case in enabled_cases:
        if f'[{case["uuid"]}]' not in test_text:
            raise AssertionError(f"Enabled UUID {case['uuid']} missing from {files['test'][0].name}")
    for anchor in ANCHOR_CASES:
        if f'TEST_CASE("{anchor}"' not in test_text:
            raise AssertionError(f"Anchor case '{anchor}' missing from {files['test'][0].name}")

    with tempfile.TemporaryDirectory(prefix="r20-t053-") as tmp:
        tmp_path = Path(tmp)
        orig_dir = tmp_path / "orig" / EXERCISE_NAME
        mut_dir = tmp_path / "mutant" / EXERCISE_NAME

        orig_exe = prepare_and_build(orig_dir, ex_dir, files, mutate=False)
        orig_run = run_checked([str(orig_exe)], cwd=orig_dir)
        m_pass = CATCH_PASS_RE.search(orig_run.stdout)
        if not m_pass:
            raise AssertionError(f"Could not parse Catch2 pass summary:\n{orig_run.stdout}")
        orig_assertions = int(m_pass.group(1))
        orig_cases = int(m_pass.group(2))
        if orig_cases == 0 or orig_assertions == 0:
            raise AssertionError("Zero-test run on original reference")
        if orig_cases != len(enabled_cases):
            raise AssertionError(f"Expected {len(enabled_cases)} cases, ran {orig_cases}")

        orig_anchor_results: dict[str, dict[str, object]] = {}
        for anchor in ANCHOR_CASES:
            res = run_checked([str(orig_exe), anchor], cwd=orig_dir)
            m_a = CATCH_PASS_RE.search(res.stdout)
            if not m_a or int(m_a.group(2)) != 1:
                raise AssertionError(f"Anchor case '{anchor}' did not pass cleanly:\n{res.stdout}")
            orig_anchor_results[anchor] = {
                "returncode": res.returncode,
                "cases_passed": int(m_a.group(2)),
                "assertions_passed": int(m_a.group(1)),
            }

        mut_exe = prepare_and_build(mut_dir, ex_dir, files, mutate=True)
        mut_run = subprocess.run([str(mut_exe)], cwd=mut_dir, capture_output=True, text=True, check=False)
        if mut_run.returncode == 0:
            raise AssertionError("Mutant unexpectedly passed all tests!")
        m_fail = CATCH_FAIL_SUMMARY_RE.search(mut_run.stdout)
        if not m_fail:
            raise AssertionError(f"Could not parse Catch2 failure summary for mutant:\n{mut_run.stdout}")

        mut_anchor_results: dict[str, dict[str, object]] = {}
        for anchor in ANCHOR_CASES:
            res = subprocess.run(
                [str(mut_exe), anchor],
                cwd=mut_dir,
                capture_output=True,
                text=True,
                check=False,
            )
            mut_anchor_results[anchor] = {
                "returncode": res.returncode,
                "passed": res.returncode == 0,
                "output_tail": res.stdout.strip().splitlines()[-4:],
            }

        if mut_anchor_results[REJECTING_CASE]["passed"]:
            raise AssertionError(f"Expected '{REJECTING_CASE}' to reject the mutant, but it passed!")

    stub_hashes_after = {
        str(p.relative_to(repo_root)): sha256_file(p) for p in files["solution"]
    }
    if stub_hashes_before != stub_hashes_after:
        raise AssertionError("Learner stub files changed during check execution!")

    result: dict[str, object] = {
        "task": "R20-T053",
        "exercise": f"exercises/practice/{EXERCISE_NAME}",
        "inputs": {
            "config_json": str((ex_dir / ".meta" / "config.json").relative_to(repo_root)),
            "tests_toml": str((ex_dir / ".meta" / "tests.toml").relative_to(repo_root)),
            "solution_files": [str(p.relative_to(repo_root)) for p in files["solution"]],
            "test_files": [str(p.relative_to(repo_root)) for p in files["test"]],
            "example_files": [str(p.relative_to(repo_root)) for p in files["example"]],
            "enabled_case_count": len(enabled_cases),
            "anchor_cases": list(ANCHOR_CASES),
            "mutant": {
                "target": MUTATION_TARGET,
                "replacement": MUTATION_REPLACEMENT,
                "rejecting_case": REJECTING_CASE,
                "smallest_diagnostic_input": {"diagram": "GGCC\\nGGGG", "student": "Bob"},
            },
        },
        "expected": {
            "original_cases_passed": len(enabled_cases),
            "original_exit_code": 0,
            "mutant_rejected_by": REJECTING_CASE,
            "learner_stubs_unchanged": True,
        },
        "actual": {
            "original": {
                "returncode": orig_run.returncode,
                "cases_passed": orig_cases,
                "assertions_passed": orig_assertions,
                "anchor_results": orig_anchor_results,
            },
            "mutant": {
                "returncode": mut_run.returncode,
                "total_cases": int(m_fail.group(1)),
                "cases_passed": int(m_fail.group(2)),
                "cases_failed": int(m_fail.group(3)),
                "anchor_results": mut_anchor_results,
            },
            "learner_stub_hashes": stub_hashes_after,
            "learner_stubs_unchanged": True,
        },
        "tool_versions": {
            "python": sys.version.splitlines()[0],
            "cmake": tool_version(["cmake", "--version"]),
            "cxx": tool_version(["c++", "--version"]),
        },
        "status": "PASS",
    }

    if evidence_dir is not None:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        (evidence_dir / "results.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
        lines = [
            f"Task: {result['task']}",
            f"Exercise: {result['exercise']}",
            f"Status: {result['status']}",
            f"Original reference: {orig_cases} cases passed, {orig_assertions} assertions passed (exit {orig_run.returncode})",
            f"Mutant ({MUTATION_TARGET} -> {MUTATION_REPLACEMENT}): {m_fail.group(2)} passed, {m_fail.group(3)} failed (exit {mut_run.returncode})",
            f"Rejecting anchor case '{REJECTING_CASE}': passed={mut_anchor_results[REJECTING_CASE]['passed']} (exit {mut_anchor_results[REJECTING_CASE]['returncode']})",
            f"Learner stubs unchanged: {result['actual']['learner_stubs_unchanged']}",
            f"Python: {result['tool_versions']['python']}",
            f"CMake: {result['tool_versions']['cmake']}",
            f"C++: {result['tool_versions']['cxx']}",
        ]
        (evidence_dir / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify kindergarten-garden contract & mutant rejection (R20-T053).")
    parser.add_argument("--evidence-dir", type=Path, default=None)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    res = run_check(repo_root, evidence_dir=args.evidence_dir)
    orig = res["actual"]["original"]  # type: ignore[index]
    mut = res["actual"]["mutant"]  # type: ignore[index]
    print(
        f"PASS: original={orig['cases_passed']} cases passed ({orig['assertions_passed']} assertions); "
        f"mutant rejected ({mut['cases_failed']} failed, including '{REJECTING_CASE}')"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
