#!/usr/bin/env python3
"""
R20-T029: Run resistor-color without altering its learner files
Exercise: exercises/practice/resistor-color
Issue: s-and-ai-ru-4/cpp#29 (Vishwas Raghuvanshi / 2601010390)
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

TASK_ID = "R20-T029"
SLUG = "resistor-color"
NAMED_CASES = ["Black", "White", "Orange"]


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



def mutate_resistor_color_failing(tmp_ex: Path, config: dict) -> dict:
    """Create a deliberately failing reference implementation in the temporary copy."""
    sol_files = [resolve_inside(tmp_ex, s) for s in config["files"]["solution"]]
    for f in sol_files:
        if f.suffix in (".cpp", ".cc", ".cxx", ".h", ".hpp"):
            src = f.read_text(encoding="utf-8")
            if '"black"' in src:
                f.write_text(src.replace('"black"', '"not_black"', 1), encoding="utf-8")
                return {
                    "file": str(f.relative_to(tmp_ex)),
                    "description": 'Replaced "black" with "not_black" in temporary copy.',
                }
    raise RuntimeError("Could not mutate resistor-color reference in temporary copy")


def evaluate_run(run_result: dict) -> int:
    """Propagate non-zero child exits and fail on zero-test runs."""
    if run_result["stage"] != "test_run":
        return run_result["returncode"] or 1
    if run_result["returncode"] != 0:
        return run_result["returncode"]
    if run_result["test_cases"] <= 0:
        return 2
    return 0


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = repo_root_from_script(Path(__file__))
    exercise_dir = repo_root / "exercises" / "practice" / SLUG
    config = load_exercise_config(exercise_dir)
    learner_files = config["files"]["solution"] + config["files"]["test"]

    hashes_initial = hash_files(exercise_dir, learner_files)

    # 1. Real reference run
    real_run = build_and_run_in_copy(exercise_dir, SLUG, config)
    real_exit = evaluate_run(real_run)
    hashes_after_real = hash_files(exercise_dir, learner_files)

    # 2. Deliberately failing reference run
    fail_run = build_and_run_in_copy(
        exercise_dir, SLUG, config, mutate_fn=mutate_resistor_color_failing
    )
    fail_exit = evaluate_run(fail_run)
    hashes_after_fail = hash_files(exercise_dir, learner_files)

    # 3. Empty test selection run (Catch2 filter matching zero tests)
    zero_run = build_and_run_in_copy(
        exercise_dir,
        SLUG,
        config,
        test_args=["__nonexistent_resistor_color_test__"],
    )
    zero_exit = evaluate_run(zero_run)
    hashes_after_zero = hash_files(exercise_dir, learner_files)

    listed = real_run.get("listed_tests", [])
    named_found = {case: any(case.lower() in t.lower() for t in listed) for case in NAMED_CASES}

    assertions = {
        "named_cases_present": all(named_found.values()),
        "real_reference_succeeded": real_exit == 0 and real_run["test_cases"] > 0,
        "failing_reference_nonzero_exit": fail_run["stage"] == "test_run" and fail_exit != 0,
        "zero_test_selection_nonzero_exit": zero_run["stage"] == "test_run"
        and zero_run["test_cases"] == 0
        and zero_exit != 0,
        "temp_dirs_cleaned": (
            real_run.get("temp_dir_cleaned", True)
            and fail_run.get("temp_dir_cleaned", True)
            and zero_run.get("temp_dir_cleaned", True)
        ),
        "learner_hashes_identical_after_all_runs": (
            hashes_initial == hashes_after_real == hashes_after_fail == hashes_after_zero
        ),
    }

    results = {
        "task_id": TASK_ID,
        "exercise": f"exercises/practice/{SLUG}",
        "tool_versions": get_tool_versions(repo_root),
        "inputs": {
            "named_cases": NAMED_CASES,
            "scenarios": ["real_reference", "failing_reference", "empty_test_selection"],
        },
        "expected": {
            "real_reference_exit": 0,
            "failing_reference_exit": "non-zero",
            "empty_test_selection_exit": "non-zero",
            "temp_dirs_cleaned": True,
            "learner_hashes_unchanged": True,
        },
        "actual": {
            "named_cases_found": named_found,
            "real_reference": {
                "runner_exit": real_exit,
                "child_returncode": real_run["returncode"],
                "test_cases": real_run["test_cases"],
                "assertions": real_run["assertions"],
                "temp_dir_cleaned": real_run.get("temp_dir_cleaned", True),
            },
            "failing_reference": {
                "runner_exit": fail_exit,
                "child_returncode": fail_run["returncode"],
                "test_cases": fail_run["test_cases"],
                "temp_dir_cleaned": fail_run.get("temp_dir_cleaned", True),
                "mutation": fail_run.get("mutation"),
            },
            "empty_test_selection": {
                "runner_exit": zero_exit,
                "child_returncode": zero_run["returncode"],
                "test_cases": zero_run["test_cases"],
                "temp_dir_cleaned": zero_run.get("temp_dir_cleaned", True),
            },
            "learner_hashes_initial": hashes_initial,
            "learner_hashes_after_real": hashes_after_real,
            "learner_hashes_after_fail": hashes_after_fail,
            "learner_hashes_after_zero": hashes_after_zero,
        },
        "assertions": assertions,
        "passed": all(assertions.values()),
    }

    (work_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(
        f"[{TASK_ID}] real={real_run['test_cases']} cases (exit={real_exit}), "
        f"fail_exit={fail_exit}, zero_exit={zero_exit}, passed={results['passed']}"
    )
    return 0 if results["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
