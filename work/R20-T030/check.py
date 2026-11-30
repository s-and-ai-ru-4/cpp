#!/usr/bin/env python3
"""
R20-T030: Explain the subtle contract cases in spiral-matrix
Exercise: exercises/practice/spiral-matrix
Issue: s-and-ai-ru-4/cpp#30 (Vishwas Raghuvanshi / 2601010390)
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

TASK_ID = "R20-T030"
SLUG = "spiral-matrix"
NAMED_CASES = [
    "empty spiral",
    "trivial spiral",
    "spiral of size 2",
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



def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = repo_root_from_script(Path(__file__))
    exercise_dir = repo_root / "exercises" / "practice" / SLUG
    config = load_exercise_config(exercise_dir)
    learner_files = config["files"]["solution"] + config["files"]["test"]
    hashes_before = hash_files(exercise_dir, learner_files)

    full_run = build_and_run_in_copy(exercise_dir, SLUG, config)
    listed = full_run.get("listed_tests", [])

    # Match named cases flexibly (Catch2 test names may use spaces or underscores)
    case_runs = {}
    for case in NAMED_CASES:
        norm = re.sub(r"[^a-z0-9]+", " ", case.lower()).strip()
        matched = [
            t for t in listed if norm in re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()
        ]
        if matched:
            sub = build_and_run_in_copy(
                exercise_dir, SLUG, config, test_args=[matched[0]]
            )
            case_runs[case] = {
                "matched_test_name": matched[0],
                "returncode": sub["returncode"],
                "test_cases": sub["test_cases"],
                "assertions": sub["assertions"],
            }
        else:
            case_runs[case] = {
                "matched_test_name": None,
                "returncode": 1,
                "test_cases": 0,
                "assertions": 0,
            }

    hashes_after = hash_files(exercise_dir, learner_files)

    assertions = {
        "full_suite_passed": full_run["returncode"] == 0 and full_run["test_cases"] > 0,
        "all_named_cases_matched_and_passed": all(
            c["matched_test_name"] is not None
            and c["returncode"] == 0
            and c["test_cases"] >= 1
            for c in case_runs.values()
        ),
        "learner_files_unchanged": hashes_before == hashes_after,
    }

    results = {
        "task_id": TASK_ID,
        "exercise": f"exercises/practice/{SLUG}",
        "tool_versions": get_tool_versions(repo_root),
        "inputs": {
            "named_cases": NAMED_CASES,
            "decision_table_inputs": [
                {"case": "empty spiral", "size": 0, "expected": []},
                {"case": "trivial spiral", "size": 1, "expected": [[1]]},
                {"case": "spiral of size 2", "size": 2, "expected": [[1, 2], [4, 3]]},
            ],
        },
        "expected": {
            "full_suite_exit_code": 0,
            "min_test_cases": 1,
            "all_named_cases_pass": True,
            "learner_files_unchanged": True,
        },
        "actual": {
            "full_suite_returncode": full_run["returncode"],
            "full_suite_test_cases": full_run["test_cases"],
            "full_suite_assertions": full_run["assertions"],
            "named_case_runs": case_runs,
            "learner_hashes_before": hashes_before,
            "learner_hashes_after": hashes_after,
        },
        "assertions": assertions,
        "passed": all(assertions.values()),
    }

    (work_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(
        f"[{TASK_ID}] executed={full_run['test_cases']} cases "
        f"(assertions={full_run['assertions']}), passed={results['passed']}"
    )
    return 0 if results["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
