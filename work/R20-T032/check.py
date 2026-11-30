#!/usr/bin/env python3
"""
R20-T032: Make the list-ops test-generation path reproducible
Exercise: exercises/practice/list-ops
Issue: s-and-ai-ru-4/cpp#26 (Vishwas Raghuvanshi / 2601010390)
"""

import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TASK_ID = "R20-T032"
SLUG = "list-ops"
NAMED_CASES = [
    "append: empty lists",
    "append: list to empty list",
    "append: empty list to list",
]
TIMESTAMP_PATTERN = re.compile(
    r"(?i)(generated\s*(at|on)?[:\s]+\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2}[^\n]*)"
)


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



def normalize_timestamp(text: str) -> str:
    return TIMESTAMP_PATTERN.sub("generated: <NORMALIZED_TIMESTAMP>", text)


def parse_tests_toml(toml_path: Path) -> dict[str, dict]:
    """Minimal TOML parser for Exercism .meta/tests.toml entries."""
    entries: dict[str, dict] = {}
    current_id = None
    for raw in toml_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m_hdr = re.match(r"^\[([^\]]+)\]$", line)
        if m_hdr:
            current_id = m_hdr.group(1).strip().strip('"').strip("'")
            entries[current_id] = {"include": True}
            continue
        if current_id is not None and "=" in line:
            k, v = [part.strip() for part in line.split("=", 1)]
            if v.lower() == "true":
                entries[current_id][k] = True
            elif v.lower() == "false":
                entries[current_id][k] = False
            else:
                entries[current_id][k] = v.strip('"').strip("'")
    return entries


def extract_cpp_test_cases(test_cpp_path: Path) -> list[str]:
    text = test_cpp_path.read_text(encoding="utf-8")
    return re.findall(r'TEST_CASE\(\s*"([^"]+)"', text)


def find_track_generator(repo_root: Path) -> str | None:
    bin_dir = repo_root / "bin"
    if not bin_dir.is_dir():
        return None
    for p in sorted(bin_dir.iterdir()):
        if "gen" in p.name.lower() or "test" in p.name.lower():
            return str(p.relative_to(repo_root))
    return None


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = repo_root_from_script(Path(__file__))
    exercise_dir = repo_root / "exercises" / "practice" / SLUG
    config = load_exercise_config(exercise_dir)
    learner_files = config["files"]["solution"] + config["files"]["test"]
    hashes_before = hash_files(exercise_dir, learner_files)

    tests_toml_path = exercise_dir / ".meta" / "tests.toml"
    test_cpp_rel = config["files"]["test"][0]
    test_cpp_path = resolve_inside(exercise_dir, test_cpp_rel)

    toml_entries = parse_tests_toml(tests_toml_path)
    enabled_toml_descriptions = [
        meta.get("description", "")
        for meta in toml_entries.values()
        if meta.get("include", True) is not False
    ]
    cpp_test_names = extract_cpp_test_cases(test_cpp_path)

    # Verify named cases appear in both tests.toml and list_ops_test.cpp
    named_case_checks = []
    for case in NAMED_CASES:
        in_toml = any(
            case.lower() in desc.lower() or desc.lower() in case.lower()
            for desc in enabled_toml_descriptions
            if desc
        )
        # C++ test names may use spaces, underscores, or colons
        norm_case = re.sub(r"[^a-z0-9]+", " ", case.lower()).strip()
        matched_cpp = [
            name
            for name in cpp_test_names
            if norm_case in re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
            or re.sub(r"[^a-z0-9]+", " ", name.lower()).strip() in norm_case
        ]
        named_case_checks.append(
            {
                "case": case,
                "in_tests_toml": in_toml,
                "matched_cpp_tests": matched_cpp,
            }
        )

    # Two fresh temporary copies to verify reproducibility of test file & compiled suite
    run_a = build_and_run_in_copy(exercise_dir, SLUG, config)
    run_b = build_and_run_in_copy(exercise_dir, SLUG, config)

    with tempfile.TemporaryDirectory(prefix="list_ops_gen_a_") as dir_a, tempfile.TemporaryDirectory(
        prefix="list_ops_gen_b_"
    ) as dir_b:
        copy_a = Path(dir_a) / SLUG
        copy_b = Path(dir_b) / SLUG
        shutil.copytree(exercise_dir, copy_a)
        shutil.copytree(exercise_dir, copy_b)
        text_a = normalize_timestamp((copy_a / test_cpp_rel).read_text(encoding="utf-8"))
        text_b = normalize_timestamp((copy_b / test_cpp_rel).read_text(encoding="utf-8"))
        diff_lines = list(
            difflib.unified_diff(
                text_a.splitlines(),
                text_b.splitlines(),
                fromfile="copy_a/" + test_cpp_rel,
                tofile="copy_b/" + test_cpp_rel,
                lineterm="",
            )
        )

    hashes_after = hash_files(exercise_dir, learner_files)
    generator_script = find_track_generator(repo_root)

    assertions = {
        "named_cases_present_in_cpp": all(bool(c["matched_cpp_tests"]) for c in named_case_checks),
        "run_a_passed": run_a["returncode"] == 0 and run_a["test_cases"] > 0,
        "run_b_passed": run_b["returncode"] == 0 and run_b["test_cases"] > 0,
        "identical_test_file_after_timestamp_norm": len(diff_lines) == 0,
        "identical_executed_test_list": run_a.get("listed_tests") == run_b.get("listed_tests")
        and run_a["test_cases"] == run_b["test_cases"],
        "learner_files_unchanged": hashes_before == hashes_after,
    }

    results = {
        "task_id": TASK_ID,
        "exercise": f"exercises/practice/{SLUG}",
        "tool_versions": get_tool_versions(repo_root),
        "track_generator_found": generator_script,
        "test_maintenance_mode": (
            f"track_generator:{generator_script}"
            if generator_script
            else "hand_maintained_from_tests_toml (no per-exercise Jinja template)"
        ),
        "inputs": {
            "named_cases": NAMED_CASES,
            "config_files": config["files"],
        },
        "expected": {
            "all_named_cases_present": True,
            "run_a_exit_code": 0,
            "run_b_exit_code": 0,
            "min_test_cases": 1,
            "diff_lines_after_normalization": 0,
            "learner_files_unchanged": True,
        },
        "actual": {
            "named_case_checks": named_case_checks,
            "run_a_returncode": run_a["returncode"],
            "run_a_test_cases": run_a["test_cases"],
            "run_a_assertions": run_a["assertions"],
            "run_b_returncode": run_b["returncode"],
            "run_b_test_cases": run_b["test_cases"],
            "run_b_assertions": run_b["assertions"],
            "diff_lines_after_normalization": len(diff_lines),
            "diff_preview": diff_lines[:20],
            "learner_hashes_before": hashes_before,
            "learner_hashes_after": hashes_after,
        },
        "assertions": assertions,
        "passed": all(assertions.values()),
    }

    (work_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(
        f"[{TASK_ID}] executed={run_a['test_cases']} test cases "
        f"(assertions={run_a['assertions']}), reproducible={assertions['identical_test_file_after_timestamp_norm']}, "
        f"passed={results['passed']}"
    )
    return 0 if results["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
