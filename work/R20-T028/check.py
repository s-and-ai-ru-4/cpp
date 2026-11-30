#!/usr/bin/env python3
"""
R20-T028: Map the maintained files for raindrops
Exercise: exercises/practice/raindrops
Issue: s-and-ai-ru-4/cpp#28 (Vishwas Raghuvanshi / 2601010390)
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

TASK_ID = "R20-T028"
SLUG = "raindrops"
NAMED_CASES = [
    "the_sound_for_1_is_1",
    "the_sound_for_3_is_pling",
    "the_sound_for_5_is_plang",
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
        if bld_proc.returncode != 0:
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



def validate_metadata(exercise_dir: Path, config: dict) -> tuple[bool, list[dict]]:
    """
    Validate solution, test, example, and editor entries from .meta/config.json:
    - Parse config["files"] directly (no filename heuristics)
    - Reject parent traversal or paths resolving outside exercise_dir
    - Verify every declared file exists
    """
    errors: list[dict] = []
    files = config.get("files")
    if not isinstance(files, dict):
        return False, [{"code": "missing_files_object", "detail": "config.json lacks files object"}]

    for category in ("solution", "test", "example", "editor"):
        entries = files.get(category, [])
        if category in ("solution", "test", "example") and not entries:
            errors.append({"code": f"empty_{category}", "detail": f"files.{category} is empty"})
            continue
        for rel in entries:
            try:
                resolved = resolve_inside(exercise_dir, rel)
            except ValueError as exc:
                errors.append(
                    {
                        "code": "outside_exercise",
                        "category": category,
                        "path": rel,
                        "detail": str(exc),
                    }
                )
                continue
            if not resolved.is_file():
                code = (
                    "missing_reference"
                    if category == "example"
                    else f"missing_{category}"
                )
                errors.append(
                    {
                        "code": code,
                        "category": category,
                        "path": rel,
                        "detail": f"Declared {category} file does not exist: {rel}",
                    }
                )
    return len(errors) == 0, errors


def run_invalid_fixture_checks(exercise_dir: Path, real_config: dict) -> dict:
    fixtures = {}
    # 1. Missing reference
    cfg_missing_ref = json.loads(json.dumps(real_config))
    cfg_missing_ref["files"]["example"] = [".meta/does_not_exist_example.cpp"]
    ok1, errs1 = validate_metadata(exercise_dir, cfg_missing_ref)
    fixtures["missing_reference"] = {
        "passed_validation": ok1,
        "failed_for_intended_reason": (not ok1) and any(e["code"] == "missing_reference" for e in errs1),
        "errors": errs1,
    }

    # 2. Missing test
    cfg_missing_test = json.loads(json.dumps(real_config))
    cfg_missing_test["files"]["test"] = ["does_not_exist_raindrops_test.cpp"]
    ok2, errs2 = validate_metadata(exercise_dir, cfg_missing_test)
    fixtures["missing_test"] = {
        "passed_validation": ok2,
        "failed_for_intended_reason": (not ok2) and any(e["code"] == "missing_test" for e in errs2),
        "errors": errs2,
    }

    # 3. Outside-exercise path (parent traversal)
    cfg_outside = json.loads(json.dumps(real_config))
    cfg_outside["files"]["solution"] = ["../outside_escape.cpp"]
    ok3, errs3 = validate_metadata(exercise_dir, cfg_outside)
    fixtures["outside_exercise"] = {
        "passed_validation": ok3,
        "failed_for_intended_reason": (not ok3) and any(e["code"] == "outside_exercise" for e in errs3),
        "errors": errs3,
    }
    return fixtures


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = repo_root_from_script(Path(__file__))
    exercise_dir = repo_root / "exercises" / "practice" / SLUG
    config = load_exercise_config(exercise_dir)
    learner_files = config["files"]["solution"] + config["files"]["test"]
    hashes_before = hash_files(exercise_dir, learner_files)

    real_valid, real_errors = validate_metadata(exercise_dir, config)
    fixture_results = run_invalid_fixture_checks(exercise_dir, config)
    ref_run = build_and_run_in_copy(exercise_dir, SLUG, config)
    listed = ref_run.get("listed_tests", [])
    named_found = {case: any(case in t for t in listed) for case in NAMED_CASES}
    hashes_after = hash_files(exercise_dir, learner_files)

    assertions = {
        "real_metadata_valid": real_valid,
        "fixture_missing_reference_rejected": fixture_results["missing_reference"]["failed_for_intended_reason"],
        "fixture_missing_test_rejected": fixture_results["missing_test"]["failed_for_intended_reason"],
        "fixture_outside_exercise_rejected": fixture_results["outside_exercise"]["failed_for_intended_reason"],
        "named_cases_present": all(named_found.values()),
        "reference_tests_passed": ref_run["returncode"] == 0 and ref_run["test_cases"] > 0,
        "learner_files_unchanged": hashes_before == hashes_after,
    }

    results = {
        "task_id": TASK_ID,
        "exercise": f"exercises/practice/{SLUG}",
        "tool_versions": get_tool_versions(repo_root),
        "inputs": {
            "config_files": config["files"],
            "named_cases": NAMED_CASES,
        },
        "expected": {
            "real_metadata_valid": True,
            "invalid_fixtures_rejected": 3,
            "reference_exit_code": 0,
            "min_test_cases": 1,
            "learner_files_unchanged": True,
        },
        "actual": {
            "real_metadata_valid": real_valid,
            "real_metadata_errors": real_errors,
            "fixtures": fixture_results,
            "named_cases_found": named_found,
            "reference_returncode": ref_run["returncode"],
            "reference_test_cases": ref_run["test_cases"],
            "reference_assertions": ref_run["assertions"],
            "learner_hashes_before": hashes_before,
            "learner_hashes_after": hashes_after,
        },
        "assertions": assertions,
        "passed": all(assertions.values()),
    }

    (work_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(
        f"[{TASK_ID}] real_meta={real_valid}, executed={ref_run['test_cases']} cases, "
        f"passed={results['passed']}"
    )
    return 0 if results["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
