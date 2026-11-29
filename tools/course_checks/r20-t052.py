#!/usr/bin/env python3
"""Reusable reproducibility and test verification check for exercises/practice/acronym (R20-T052)."""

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

ANCHOR_CASES = ("basic", "lowercase_words", "punctuation")
CATCH_SUMMARY_RE = re.compile(
    r"All tests passed \((\d+) assertions? in (\d+) test cases?\)"
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"cwd: {cwd}\n"
            f"stdout:\n{proc.stdout}\n"
            f"stderr:\n{proc.stderr}"
        )
    return proc


def tool_version(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return f"unavailable (exit {proc.returncode})"
    first_line = (proc.stdout or proc.stderr).strip().splitlines()
    return first_line[0] if first_line else "unknown"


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
        for path in resolved[key]:
            if not path.is_file():
                raise FileNotFoundError(f"Resolved {key} file does not exist: {path}")
    return resolved


def load_enabled_toml_cases(tests_toml: Path) -> list[dict[str, str]]:
    data = tomllib.loads(tests_toml.read_text(encoding="utf-8"))
    enabled: list[dict[str, str]] = []
    for uuid, meta in data.items():
        if not isinstance(meta, dict):
            continue
        if meta.get("include", True) is False:
            continue
        desc = meta.get("description", "")
        enabled.append(
            {
                "uuid": uuid,
                "description": desc,
                "case_name": desc.replace(" ", "_"),
            }
        )
    return enabled


def substitute_reference_files(copy_dir: Path, files: dict[str, list[Path]], ex_dir: Path) -> None:
    """Substitute .meta/example.{cpp,h} into solution files only inside copy_dir."""
    solution_by_ext = {p.suffix: copy_dir / p.relative_to(ex_dir) for p in files["solution"]}
    for example_src in files["example"]:
        rel_src = copy_dir / example_src.relative_to(ex_dir)
        target = solution_by_ext.get(rel_src.suffix)
        if target is None:
            raise ValueError(f"No matching solution file for example {rel_src}")
        shutil.copy2(rel_src, target)


def find_test_executable(build_dir: Path, name: str = "acronym") -> Path:
    candidates = [
        build_dir / name,
        build_dir / f"{name}.exe",
        build_dir / "Debug" / f"{name}.exe",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    raise FileNotFoundError(f"Generated test executable not found in {build_dir}")


def verify_copy(
    copy_dir: Path,
    ex_dir: Path,
    files: dict[str, list[Path]],
    expected_cases: list[str],
) -> dict[str, object]:
    shutil.copytree(ex_dir, copy_dir)

    dotfiles = sorted(p.name for p in copy_dir.iterdir() if p.name.startswith("."))
    if ".meta" not in dotfiles or ".docs" not in dotfiles:
        raise AssertionError(f"Expected .meta and .docs in copy, got: {dotfiles}")

    substitute_reference_files(copy_dir, files, ex_dir)

    test_file = copy_dir / files["test"][0].relative_to(ex_dir)
    test_sha256 = sha256_file(test_file)
    cpp_cases = re.findall(r'TEST_CASE\("([^"]+)"\)', test_file.read_text(encoding="utf-8"))
    if cpp_cases != expected_cases:
        raise AssertionError(
            f"Test case mismatch between tests.toml and {test_file.name}: "
            f"expected={expected_cases}, actual={cpp_cases}"
        )

    run_cmd(["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"], cwd=copy_dir)
    run_cmd(["cmake", "--build", "build"], cwd=copy_dir)

    exe_path = find_test_executable(copy_dir / "build", "acronym")
    listed = subprocess.run(
        [str(exe_path), "--list-test-names-only"],
        cwd=copy_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    compiled_cases = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
    if listed.returncode != len(expected_cases) or compiled_cases != expected_cases:
        raise AssertionError(
            f"Compiled test cases mismatch (exit {listed.returncode}): "
            f"expected={expected_cases}, actual={compiled_cases}"
        )

    run_all = run_cmd([str(exe_path)], cwd=copy_dir)
    match = CATCH_SUMMARY_RE.search(run_all.stdout)
    if not match:
        raise AssertionError(f"Could not parse Catch2 summary from output:\n{run_all.stdout}")
    assertions_passed = int(match.group(1))
    cases_passed = int(match.group(2))
    if cases_passed == 0 or assertions_passed == 0:
        raise AssertionError(f"Zero-test run detected: {cases_passed} cases, {assertions_passed} assertions")
    if cases_passed != len(expected_cases):
        raise AssertionError(f"Expected {len(expected_cases)} test cases, ran {cases_passed}")

    anchor_results: dict[str, dict[str, object]] = {}
    for anchor in ANCHOR_CASES:
        res = run_cmd([str(exe_path), anchor], cwd=copy_dir)
        m_anchor = CATCH_SUMMARY_RE.search(res.stdout)
        if not m_anchor or int(m_anchor.group(2)) != 1:
            raise AssertionError(f"Anchor case '{anchor}' failed or did not run 1 case:\n{res.stdout}")
        anchor_results[anchor] = {
            "returncode": res.returncode,
            "assertions_passed": int(m_anchor.group(1)),
            "test_cases_passed": int(m_anchor.group(2)),
        }

    return {
        "dotfiles": dotfiles,
        "acronym_test_sha256": test_sha256,
        "executable": str(exe_path.relative_to(copy_dir)),
        "compiled_cases": compiled_cases,
        "cases_passed": cases_passed,
        "assertions_passed": assertions_passed,
        "anchor_results": anchor_results,
    }


def run_check(repo_root: Path, evidence_dir: Path | None = None) -> dict[str, object]:
    ex_dir = repo_root / "exercises" / "practice" / "acronym"
    files = resolve_exercise_files(ex_dir)

    stub_hashes_before = {
        str(p.relative_to(repo_root)): sha256_file(p) for p in files["solution"]
    }
    for stub_path in files["solution"]:
        text = stub_path.read_text(encoding="utf-8")
        if "TODO: add your solution here" not in text:
            raise AssertionError(f"Learner stub is not unsolved: {stub_path}")

    enabled_cases = load_enabled_toml_cases(ex_dir / ".meta" / "tests.toml")
    expected_case_names = [c["case_name"] for c in enabled_cases]
    for anchor in ANCHOR_CASES:
        if anchor not in expected_case_names:
            raise AssertionError(f"Anchor case '{anchor}' missing from tests.toml")

    orig_test_sha256 = sha256_file(files["test"][0])

    with tempfile.TemporaryDirectory(prefix="r20-t052-") as tmp:
        tmp_path = Path(tmp)
        copy1_res = verify_copy(tmp_path / "copy1" / "acronym", ex_dir, files, expected_case_names)
        copy2_res = verify_copy(tmp_path / "copy2" / "acronym", ex_dir, files, expected_case_names)

    if copy1_res["acronym_test_sha256"] != copy2_res["acronym_test_sha256"]:
        raise AssertionError(
            "acronym_test.cpp SHA256 mismatch between two fresh copies: "
            f"{copy1_res['acronym_test_sha256']} != {copy2_res['acronym_test_sha256']}"
        )
    if copy1_res["acronym_test_sha256"] != orig_test_sha256:
        raise AssertionError(
            "acronym_test.cpp SHA256 mismatch against working tree: "
            f"{copy1_res['acronym_test_sha256']} != {orig_test_sha256}"
        )

    stub_hashes_after = {
        str(p.relative_to(repo_root)): sha256_file(p) for p in files["solution"]
    }
    if stub_hashes_before != stub_hashes_after:
        raise AssertionError("Learner stub files changed during check execution!")

    result: dict[str, object] = {
        "task": "R20-T052",
        "exercise": "exercises/practice/acronym",
        "inputs": {
            "config_json": str((ex_dir / ".meta" / "config.json").relative_to(repo_root)),
            "tests_toml": str((ex_dir / ".meta" / "tests.toml").relative_to(repo_root)),
            "solution_files": [str(p.relative_to(repo_root)) for p in files["solution"]],
            "test_files": [str(p.relative_to(repo_root)) for p in files["test"]],
            "example_files": [str(p.relative_to(repo_root)) for p in files["example"]],
            "enabled_cases": enabled_cases,
        },
        "expected": {
            "total_test_cases": len(expected_case_names),
            "test_cases": expected_case_names,
            "anchor_cases": list(ANCHOR_CASES),
            "original_test_sha256": orig_test_sha256,
            "learner_stubs_unchanged": True,
        },
        "actual": {
            "copy1": copy1_res,
            "copy2": copy2_res,
            "sha256_match_across_copies": True,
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
        summary_lines = [
            f"Task: {result['task']}",
            f"Exercise: {result['exercise']}",
            f"Status: {result['status']}",
            f"Enabled test cases: {len(expected_case_names)} ({', '.join(expected_case_names)})",
            f"Copy 1 tests passed: {copy1_res['cases_passed']} cases, {copy1_res['assertions_passed']} assertions",
            f"Copy 2 tests passed: {copy2_res['cases_passed']} cases, {copy2_res['assertions_passed']} assertions",
            f"acronym_test.cpp SHA256 (orig/copy1/copy2): {orig_test_sha256}",
            f"Learner stubs unchanged: {result['actual']['learner_stubs_unchanged']}",
            f"Python: {result['tool_versions']['python']}",
            f"CMake: {result['tool_versions']['cmake']}",
            f"C++: {result['tool_versions']['cxx']}",
        ]
        (evidence_dir / "report.txt").write_text(
            "\n".join(summary_lines) + "\n", encoding="utf-8"
        )

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify acronym test reproducibility (R20-T052).")
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=None,
        help="Optional directory to write results.json and report.txt.",
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[2]
    result = run_check(repo_root, evidence_dir=args.evidence_dir)
    copy1 = result["actual"]["copy1"]  # type: ignore[index]
    print(
        f"PASS: {copy1['cases_passed']} test cases "
        f"({copy1['assertions_passed']} assertions) passed in both fresh copies; "
        f"SHA256={copy1['acronym_test_sha256']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
