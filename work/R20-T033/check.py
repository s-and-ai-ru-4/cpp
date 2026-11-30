#!/usr/bin/env python3
"""
R20-T033: Find a test that distinguishes a wrong isogram implementation
Exercise: exercises/practice/isogram
Issue: s-and-ai-ru-4/cpp#27 (Vishwas Raghuvanshi / 2601010390)
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TASK_ID = "R20-T033"
SLUG = "isogram"
NAMED_CASES = [
    "empty_string",
    "isogram_with_only_lower_case_characters",
    "word_with_one_duplicated_character",
]


def repo_root_from_script(script_path: Path) -> Path:
    return script_path.resolve().parents[2]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def hash_files(base_dir: Path, rel_paths: list[str]) -> dict[str, str]:
    result = {}
    for rel in rel_paths:
        p = base_dir / rel
        if p.exists() and p.is_file():
            result[rel] = sha256_file(p)
    return result


def get_tool_versions(repo_root: Path) -> dict[str, str]:
    versions: dict[str, str] = {"python3": sys.version.split()[0]}
    for tool, args in [
        ("cmake", ["cmake", "--version"]),
        ("c++", ["c++", "--version"]),
        ("git_head", ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"]),
    ]:
        try:
            proc = subprocess.run(
                args, capture_output=True, text=True, check=False, timeout=15
            )
            out = (proc.stdout or proc.stderr or "").strip().splitlines()
            versions[tool] = out[0] if out else f"exit={proc.returncode}"
        except FileNotFoundError:
            versions[tool] = "not-found"
        except Exception as exc:
            versions[tool] = f"error:{exc}"
    return versions


def resolve_inside(base_dir: Path, rel_path: str) -> Path:
    rel = Path(rel_path)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Path escapes exercise directory: {rel_path}")
    resolved_base = base_dir.resolve()
    resolved_target = (base_dir / rel).resolve()
    try:
        resolved_target.relative_to(resolved_base)
    except ValueError as exc:
        raise ValueError(f"Resolved path escapes exercise directory: {rel_path}") from exc
    return resolved_target


def load_exercise_config(exercise_dir: Path) -> dict:
    config_path = exercise_dir / ".meta" / "config.json"
    if not config_path.is_file():
        raise FileNotFoundError(f"Missing config.json: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def substitute_reference(tmp_exercise: Path, config: dict) -> list[dict[str, str]]:
    files = config.get("files", {})
    solutions = files.get("solution", [])
    examples = files.get("example", [])
    if not solutions or not examples:
        raise ValueError("config.json must declare non-empty files.solution and files.example")

    sol_by_ext: dict[str, list[Path]] = {}
    for s in solutions:
        p = resolve_inside(tmp_exercise, s)
        sol_by_ext.setdefault(p.suffix, []).append(p)

    mappings = []
    for ex_rel in examples:
        ex_path = resolve_inside(tmp_exercise, ex_rel)
        if not ex_path.is_file():
            raise FileNotFoundError(f"Missing example file: {ex_rel}")
        candidates = sol_by_ext.get(ex_path.suffix, [])
        if len(candidates) == 1:
            target = candidates[0]
        elif len(candidates) > 1:
            # Prefer matching stem or first remaining candidate
            target = candidates[0]
            for c in candidates:
                if c.stem == ex_path.stem:
                    target = c
                    break
        elif len(solutions) == 1:
            target = resolve_inside(tmp_exercise, solutions[0])
        else:
            raise ValueError(f"Cannot map example file {ex_rel} to solution files {solutions}")
        shutil.copy2(ex_path, target)
        mappings.append({"example": ex_rel, "solution": str(target.relative_to(tmp_exercise))})
    return mappings


def find_test_executable(build_dir: Path, slug: str) -> Path:
    candidates = [
        build_dir / slug,
        build_dir / slug.replace("-", "_"),
        build_dir / f"{slug}.exe",
        build_dir / "Debug" / slug,
        build_dir / "Release" / slug,
    ]
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand

    # Fallback: scan build_dir (excluding CMakeFiles) for executable
    for root, dirs, filenames in os.walk(build_dir):
        dirs[:] = [d for d in dirs if d != "CMakeFiles"]
        for name in filenames:
            p = Path(root) / name
            if p.is_file() and os.access(p, os.X_OK) and not name.endswith((".sh", ".py", ".cmake")):
                return p
    raise FileNotFoundError(f"Could not locate built test executable in {build_dir}")


def parse_catch2_counts(output: str) -> dict[str, int]:
    # Catch2 v2/v3 patterns:
    # "All tests passed (12 assertions in 5 test cases)"
    # "test cases: 5 | 4 passed | 1 failed"
    # "No tests ran"
    if re.search(r"No tests ran", output, re.IGNORECASE):
        return {"test_cases": 0, "assertions": 0}
    m = re.search(r"(\d+)\s+assertions?\s+in\s+(\d+)\s+test\s+cases?", output)
    if m:
        return {"test_cases": int(m.group(2)), "assertions": int(m.group(1))}
    m2 = re.search(r"test cases:\s*(\d+)", output)
    m3 = re.search(r"assertions:\s*(\d+)", output)
    if m2:
        return {
            "test_cases": int(m2.group(1)),
            "assertions": int(m3.group(1)) if m3 else 0,
        }
    return {"test_cases": 0, "assertions": 0}


def build_and_run_in_copy(
    exercise_dir: Path,
    slug: str,
    config: dict,
    mutate_fn=None,
    test_args: list[str] | None = None,
) -> dict:
    temp_path_str = ""
    with tempfile.TemporaryDirectory(prefix=f"{slug}_check_") as tmpdir:
        temp_path_str = tmpdir
        tmp_ex = Path(tmpdir) / slug
        shutil.copytree(exercise_dir, tmp_ex)
        mappings = substitute_reference(tmp_ex, config)
        mutation_info = None
        if mutate_fn is not None:
            mutation_info = mutate_fn(tmp_ex, config)

        build_dir = tmp_ex / "build"
        cfg_proc = subprocess.run(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            cwd=tmp_ex,
            capture_output=True,
            text=True,
            check=False,
        )
        if cfg_proc.returncode != 0:
            return {
                "stage": "cmake_configure",
                "returncode": cfg_proc.returncode,
                "stdout": cfg_proc.stdout,
                "stderr": cfg_proc.stderr,
                "test_cases": 0,
                "assertions": 0,
                "mappings": mappings,
                "mutation": mutation_info,
                "temp_dir": temp_path_str,
            }

        bld_proc = subprocess.run(
            ["cmake", "--build", "build"],
            cwd=tmp_ex,
            capture_output=True,
            text=True,
            check=False,
        )
        try:
            _built_exe = find_test_executable(build_dir, slug)
        except FileNotFoundError:
            _built_exe = None
        if bld_proc.returncode != 0 and _built_exe is None:
            return {
                "stage": "cmake_build",
                "returncode": bld_proc.returncode,
                "stdout": bld_proc.stdout,
                "stderr": bld_proc.stderr,
                "test_cases": 0,
                "assertions": 0,
                "mappings": mappings,
                "mutation": mutation_info,
                "temp_dir": temp_path_str,
            }

        exe = find_test_executable(build_dir, slug)
        list_proc = subprocess.run(
            [str(exe), "--list-test-names-only"],
            cwd=tmp_ex,
            capture_output=True,
            text=True,
            check=False,
        )
        listed_tests = [
            line.strip()
            for line in (list_proc.stdout or "").splitlines()
            if line.strip()
        ]

        cmd = [str(exe)] + (test_args or [])
        run_proc = subprocess.run(
            cmd,
            cwd=tmp_ex,
            capture_output=True,
            text=True,
            check=False,
        )
        combined = (run_proc.stdout or "") + "\n" + (run_proc.stderr or "")
        counts = parse_catch2_counts(combined)

    cleaned_up = not Path(temp_path_str).exists()
    return {
        "stage": "test_run",
        "returncode": run_proc.returncode,
        "test_cases": counts["test_cases"],
        "assertions": counts["assertions"],
        "listed_tests": listed_tests,
        "stdout": run_proc.stdout,
        "stderr": run_proc.stderr,
        "mappings": mappings,
        "mutation": mutation_info,
        "temp_dir_cleaned": cleaned_up,
    }



def mutate_isogram_reference(tmp_ex: Path, config: dict) -> dict:
    """
    Create a deliberate, semantic (non-formatting) mutant of is_isogram in the
    temporary copy: disable duplicate-letter rejection so repeated letters are
    incorrectly accepted as isograms, while still compiling cleanly.
    """
    sol_files = [resolve_inside(tmp_ex, s) for s in config["files"]["solution"]]
    for p in sol_files:
        if p.suffix in (".cpp", ".cc", ".cxx"):
            src = p.read_text(encoding="utf-8")
            if "return false;" in src:
                mutated = src.replace("return false;", "return true;", 1)
                p.write_text(mutated, encoding="utf-8")
                return {
                    "file": str(p.relative_to(tmp_ex)),
                    "kind": "flip_duplicate_rejection",
                    "description": "Replaced first `return false;` with `return true;` in is_isogram so duplicate characters are not rejected.",
                }
            # Fallback: force is_isogram to return true after signature opening brace
            m = re.search(r"(bool\s+is_isogram\s*\([^)]*\)\s*\{)", src)
            if m:
                mutated = src[: m.end()] + "\n    return true;\n" + src[m.end() :]
                p.write_text(mutated, encoding="utf-8")
                return {
                    "file": str(p.relative_to(tmp_ex)),
                    "kind": "early_return_true",
                    "description": "Inserted `return true;` at start of is_isogram so duplicate characters are not rejected.",
                }
    raise RuntimeError("Could not locate mutable is_isogram implementation in temporary copy")


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = repo_root_from_script(Path(__file__))
    exercise_dir = repo_root / "exercises" / "practice" / SLUG
    config = load_exercise_config(exercise_dir)
    learner_files = config["files"]["solution"] + config["files"]["test"]
    hashes_before = hash_files(exercise_dir, learner_files)

    # 1. Original reference must pass all enabled cases
    orig_run = build_and_run_in_copy(exercise_dir, SLUG, config)

    # 2. Mutated reference must compile cleanly and FAIL the suite
    mutant_run = build_and_run_in_copy(
        exercise_dir, SLUG, config, mutate_fn=mutate_isogram_reference
    )

    # 3. Verify named cases exist and check specifically that mutant fails the rejecting case
    listed = orig_run.get("listed_tests", [])
    named_found = {
        case: any(case in t for t in listed) for case in NAMED_CASES
    }

    mutant_reject_run = build_and_run_in_copy(
        exercise_dir,
        SLUG,
        config,
        mutate_fn=mutate_isogram_reference,
        test_args=["word_with_one_duplicated_character"],
    )

    hashes_after = hash_files(exercise_dir, learner_files)

    assertions = {
        "named_cases_present": all(named_found.values()),
        "original_passed": orig_run["returncode"] == 0 and orig_run["test_cases"] > 0,
        "mutant_compiled": mutant_run["stage"] == "test_run",
        "mutant_rejected_by_suite": mutant_run["returncode"] != 0 and mutant_run["test_cases"] > 0,
        "mutant_rejected_by_named_case": (
            mutant_reject_run["stage"] == "test_run"
            and mutant_reject_run["returncode"] != 0
            and mutant_reject_run["test_cases"] >= 1
        ),
        "learner_files_unchanged": hashes_before == hashes_after,
    }

    results = {
        "task_id": TASK_ID,
        "exercise": f"exercises/practice/{SLUG}",
        "tool_versions": get_tool_versions(repo_root),
        "inputs": {
            "named_cases": NAMED_CASES,
            "minimal_diagnostic_input": "aa",
            "rejecting_suite_case": "word_with_one_duplicated_character",
        },
        "expected": {
            "original_exit_code": 0,
            "mutant_exit_code": "non-zero",
            "mutant_named_case_exit_code": "non-zero",
            "min_test_cases": 1,
            "learner_files_unchanged": True,
        },
        "actual": {
            "named_cases_found": named_found,
            "original_returncode": orig_run["returncode"],
            "original_test_cases": orig_run["test_cases"],
            "original_assertions": orig_run["assertions"],
            "mutant_info": mutant_run.get("mutation"),
            "mutant_stage": mutant_run["stage"],
            "mutant_returncode": mutant_run["returncode"],
            "mutant_test_cases": mutant_run["test_cases"],
            "mutant_reject_case_returncode": mutant_reject_run["returncode"],
            "mutant_reject_case_count": mutant_reject_run["test_cases"],
            "learner_hashes_before": hashes_before,
            "learner_hashes_after": hashes_after,
        },
        "assertions": assertions,
        "passed": all(assertions.values()),
    }

    (work_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(
        f"[{TASK_ID}] original={orig_run['test_cases']} cases (rc={orig_run['returncode']}), "
        f"mutant_rc={mutant_run['returncode']}, rejecting_case_rc={mutant_reject_run['returncode']}, "
        f"passed={results['passed']}"
    )
    return 0 if results["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
