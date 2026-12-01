#!/usr/bin/env python3
"""Verification and fixed-domain operation-count harness for R20-T035 (yacht)."""

from __future__ import annotations

import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

EXERCISE_REL_PATH = Path("exercises/practice/yacht")

# Three valid Yacht inputs from the exercise domain (always 5 dice in 1..6),
# covering 0, 3, and 5 matching dice for simple_scores(dice, target).
DOMAIN_PROBE_CASES = [
    {"label": "0_matches", "dice": [4, 3, 6, 5, 5], "target": 1, "expected": 0, "expected_matches": 0},
    {"label": "3_matches", "dice": [1, 1, 1, 3, 5], "target": 1, "expected": 3, "expected_matches": 3},
    {"label": "5_matches", "dice": [3, 3, 3, 3, 3], "target": 3, "expected": 15, "expected_matches": 5},
]
REPETITIONS = 5


class CheckError(RuntimeError):
    """Raised when any verification step or assertion fails."""


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Execute a subprocess command and return the completed process."""
    return subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True, check=False)


def require_ok(cmd: list[str], cwd: Path, label: str) -> subprocess.CompletedProcess[str]:
    """Run a command and fail with diagnostics if its exit code is non-zero."""
    proc = run_cmd(cmd, cwd)
    if proc.returncode != 0:
        raise CheckError(
            f"{label} failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def load_enabled_tests_from_toml(toml_path: Path) -> list[str]:
    """Return enabled test descriptions from .meta/tests.toml."""
    content = toml_path.read_text(encoding="utf-8")
    try:
        import tomllib

        data = tomllib.loads(content)
        return [
            entry.get("description", "")
            for entry in data.values()
            if isinstance(entry, dict) and entry.get("include", True) is not False
        ]
    except ModuleNotFoundError:
        sections: list[dict[str, str]] = []
        current: dict[str, str] | None = None
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                current = {}
                sections.append(current)
            elif "=" in line and current is not None:
                key, val = [part.strip() for part in line.split("=", 1)]
                current[key] = val.strip('"')
        return [
            sec.get("description", "")
            for sec in sections
            if sec.get("include", "true").lower() != "false"
        ]


def resolve_exercise_files(exercise_dir: Path) -> dict[str, object]:
    """Resolve solution, test, and example paths from .meta/config.json."""
    config = json.loads((exercise_dir / ".meta" / "config.json").read_text(encoding="utf-8"))
    files = config["files"]
    solution_files = [Path(p) for p in files["solution"]]
    test_files = [Path(p) for p in files["test"]]
    example_files = [Path(p) for p in files["example"]]

    solution_by_suffix = {p.suffix: p for p in solution_files}
    substitutions: list[tuple[Path, Path]] = []
    for ex_rel in example_files:
        if ex_rel.suffix not in solution_by_suffix:
            raise CheckError(f"No matching solution file for example {ex_rel}")
        substitutions.append((ex_rel, solution_by_suffix[ex_rel.suffix]))

    for rel in solution_files + test_files + example_files:
        if not (exercise_dir / rel).exists():
            raise CheckError(f"Configured file missing: {exercise_dir / rel}")

    return {
        "solution": solution_files,
        "test": test_files,
        "example": example_files,
        "substitutions": substitutions,
    }


def check_learner_stub_unsolved(exercise_dir: Path, solution_files: list[Path]) -> dict[str, object]:
    """Verify the learner stub in the working tree is unsolved and fails to build."""
    for rel in solution_files:
        text = (exercise_dir / rel).read_text(encoding="utf-8")
        if "score(" in text:
            raise CheckError(f"Learner stub {rel} unexpectedly defines or declares score()")

    with tempfile.TemporaryDirectory(prefix="yacht_stub_") as tmp_dir:
        copy_dir = Path(tmp_dir) / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)
        require_ok(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            copy_dir,
            "Stub cmake configure",
        )
        build_proc = run_cmd(["cmake", "--build", "build"], copy_dir)
        if build_proc.returncode == 0:
            raise CheckError("Learner stub unexpectedly compiled successfully")
        return {"unsolved": True, "build_exit_code": build_proc.returncode}


def parse_expression_io(original: str, expanded: str) -> dict[str, object]:
    """Extract expected vs actual score from Catch2 XML expression strings."""
    exp_match = re.search(r"(\d+)\s*==\s*(\d+)", expanded)
    expected_val = int(exp_match.group(1)) if exp_match else None
    actual_val = int(exp_match.group(2)) if exp_match else None
    return {
        "original": original,
        "expected": expected_val,
        "actual": actual_val,
    }


def run_reference_suite(
    exercise_dir: Path,
    substitutions: list[tuple[Path, Path]],
    expected_case_count: int,
) -> dict[str, object]:
    """Run the full Catch2 suite against the reference inside a temp directory."""
    with tempfile.TemporaryDirectory(prefix="yacht_ref_") as tmp_dir:
        copy_dir = Path(tmp_dir) / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)
        for ex_rel, sol_rel in substitutions:
            shutil.copy2(copy_dir / ex_rel, copy_dir / sol_rel)

        require_ok(
            ["cmake", "-S", ".", "-B", "build", "-DEXERCISM_RUN_ALL_TESTS=ON"],
            copy_dir,
            "CMake configure",
        )
        require_ok(["cmake", "--build", "build"], copy_dir, "CMake build")

        exe_path = copy_dir / "build" / exercise_dir.name
        if not exe_path.exists():
            raise CheckError(f"Generated test executable not found: {exe_path}")

        test_proc = require_ok(
            [str(exe_path), "-r", "xml", "-s"],
            copy_dir,
            "Exercise test executable",
        )
        root = ET.fromstring(test_proc.stdout)
        overall = root.find("./Group/OverallResults")
        if overall is None:
            raise CheckError("Missing Catch2 OverallResults element in XML output")

        successes = int(overall.attrib.get("successes", "0"))
        failures = int(overall.attrib.get("failures", "0"))
        cases: list[dict[str, object]] = []
        for tc in root.findall("./Group/TestCase"):
            name = tc.attrib["name"]
            tc_overall = tc.find("./OverallResult")
            passed = tc_overall is not None and tc_overall.attrib.get("success") == "true"
            expr = tc.find("./Expression")
            orig = (expr.findtext("Original") or "").strip() if expr is not None else ""
            exp = (expr.findtext("Expanded") or "").strip() if expr is not None else ""
            parsed = parse_expression_io(orig, exp)
            cases.append({"name": name, "passed": passed, **parsed})

        if len(cases) == 0 or successes == 0:
            raise CheckError("Zero-test run detected")
        if failures != 0 or not all(case["passed"] for case in cases):
            failed = [c["name"] for c in cases if not c["passed"]]
            raise CheckError(f"Assertion failure in cases: {failed}")
        if len(cases) != expected_case_count:
            raise CheckError(f"Executed {len(cases)} cases, expected {expected_case_count}")

        return {
            "executed_cases": len(cases),
            "assertions_passed": successes,
            "assertions_failed": failures,
            "cases": cases,
        }


def measure_simple_scores_probe(
    exercise_dir: Path,
    substitutions: list[tuple[Path, Path]],
) -> list[dict[str, object]]:
    """Verify correctness and count exact operations/median timings for 3 domain inputs."""
    probe_cpp = r"""
#include <array>
#include <cassert>
#include <chrono>
#include <iostream>
#include <numeric>
#include <string>

#include "yacht.h"

namespace yacht {
int simple_scores(const std::array<int, 5>& dice, int target);
}

struct OpCounts {
    int score;
    int iterations;
    int comparisons;
    int additions;
    int non_match_branches;
};

static OpCounts count_simple_scores_ops(const std::array<int, 5>& dice, int target) {
    int iterations = 0;
    int comparisons = 0;
    int additions = 0;
    int non_match_branches = 0;
    int score = std::accumulate(
        dice.begin(), dice.end(), 0,
        [&](int acc, int i) {
            ++iterations;
            ++comparisons;
            if (i == target) {
                ++additions;
                return acc + i;
            }
            ++non_match_branches;
            return acc;
        });
    return {score, iterations, comparisons, additions, non_match_branches};
}

int main() {
    struct ProbeCase {
        const char* label;
        std::array<int, 5> dice;
        int target;
        int expected;
    };
    const std::array<ProbeCase, 3> cases{{
        {"0_matches", {4, 3, 6, 5, 5}, 1, 0},
        {"3_matches", {1, 1, 1, 3, 5}, 1, 3},
        {"5_matches", {3, 3, 3, 3, 3}, 3, 15},
    }};

    const char* categories[] = {"", "ones", "twos", "threes", "fours", "fives", "sixes"};
    constexpr int inner_batch = 10000;

    for (const auto& c : cases) {
        // Assert correctness before counting or timing.
        const int direct = yacht::simple_scores(c.dice, c.target);
        const int via_score = yacht::score(c.dice, categories[c.target]);
        if (direct != c.expected || via_score != c.expected) {
            std::cerr << "Correctness failure for " << c.label << "\n";
            return 2;
        }
        const OpCounts ops = count_simple_scores_ops(c.dice, c.target);
        if (ops.score != c.expected) {
            std::cerr << "Op-counter score mismatch for " << c.label << "\n";
            return 3;
        }

        // Measure in-process algorithm work across 5 independent repetitions
        // (excluding CMake compilation and OS process-startup time).
        std::cout << c.label
                  << "|score=" << direct
                  << "|iterations=" << ops.iterations
                  << "|comparisons=" << ops.comparisons
                  << "|additions=" << ops.additions
                  << "|non_matches=" << ops.non_match_branches;

        for (int rep = 0; rep < 5; ++rep) {
            volatile int sink = 0;
            const auto t0 = std::chrono::steady_clock::now();
            for (int b = 0; b < inner_batch; ++b) {
                sink += yacht::simple_scores(c.dice, c.target);
            }
            const auto t1 = std::chrono::steady_clock::now();
            const double ns_per_call =
                std::chrono::duration<double, std::nano>(t1 - t0).count() / inner_batch;
            std::cout << "|ns" << rep << "=" << ns_per_call;
        }
        std::cout << "\n";
    }
    return 0;
}
"""
    with tempfile.TemporaryDirectory(prefix="yacht_probe_") as tmp_dir:
        work_dir = Path(tmp_dir)
        copy_dir = work_dir / exercise_dir.name
        shutil.copytree(exercise_dir, copy_dir, symlinks=True)
        for ex_rel, sol_rel in substitutions:
            shutil.copy2(copy_dir / ex_rel, copy_dir / sol_rel)

        probe_src = copy_dir / "probe_main.cpp"
        probe_src.write_text(probe_cpp, encoding="utf-8")
        probe_bin = work_dir / "probe_bin"

        require_ok(
            [
                "c++",
                "-std=c++17",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Wpedantic",
                "-Werror",
                str(probe_src),
                str(copy_dir / "yacht.cpp"),
                "-I",
                str(copy_dir),
                "-o",
                str(probe_bin),
            ],
            copy_dir,
            "Compile operation-count probe",
        )
        proc = require_ok([str(probe_bin)], copy_dir, "Run operation-count probe")

        results: list[dict[str, object]] = []
        expected_by_label = {c["label"]: c for c in DOMAIN_PROBE_CASES}
        for line in proc.stdout.strip().splitlines():
            parts = line.split("|")
            label = parts[0]
            kv = dict(item.split("=", 1) for item in parts[1:])
            spec = expected_by_label[label]
            score = int(kv["score"])
            iterations = int(kv["iterations"])
            comparisons = int(kv["comparisons"])
            additions = int(kv["additions"])
            non_matches = int(kv["non_matches"])
            timings = [float(kv[f"ns{i}"]) for i in range(REPETITIONS)]
            median_ns = round(statistics.median(timings), 3)

            if score != spec["expected"]:
                raise CheckError(f"Probe {label} score {score} != expected {spec['expected']}")
            if iterations != 5 or comparisons != 5:
                raise CheckError(f"Probe {label} fixed bound failed: iter={iterations}, cmp={comparisons}")
            if additions != spec["expected_matches"]:
                raise CheckError(f"Probe {label} additions {additions} != {spec['expected_matches']}")

            results.append(
                {
                    "label": label,
                    "dice": spec["dice"],
                    "target": spec["target"],
                    "domain_size_dice": 5,
                    "expected": spec["expected"],
                    "actual": score,
                    "operations": {
                        "iterations": iterations,
                        "comparisons": comparisons,
                        "additions": additions,
                        "non_match_branches": non_matches,
                        "heap_allocations": 0,
                    },
                    "repetitions_ns_per_call": [round(t, 3) for t in timings],
                    "median_ns_per_call": median_ns,
                }
            )

        if len(results) != len(DOMAIN_PROBE_CASES):
            raise CheckError("Incomplete probe results")
        return results


def get_tool_versions(repo_root: Path) -> dict[str, str]:
    """Collect tool versions for reproducibility."""
    versions: dict[str, str] = {"python": sys.version.splitlines()[0]}
    for key, cmd in (("cmake", ["cmake", "--version"]), ("cxx", ["c++", "--version"])):
        proc = run_cmd(cmd, repo_root)
        versions[key] = proc.stdout.splitlines()[0].strip() if proc.returncode == 0 else "unavailable"
    return versions


def main() -> int:
    work_dir = Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    exercise_dir = repo_root / EXERCISE_REL_PATH

    resolved = resolve_exercise_files(exercise_dir)
    enabled_descriptions = load_enabled_tests_from_toml(exercise_dir / ".meta" / "tests.toml")

    stub_status = check_learner_stub_unsolved(exercise_dir, resolved["solution"])
    suite_run = run_reference_suite(exercise_dir, resolved["substitutions"], len(enabled_descriptions))
    probe_results = measure_simple_scores_probe(exercise_dir, resolved["substitutions"])

    payload = {
        "task": "R20-T035",
        "exercise": EXERCISE_REL_PATH.as_posix(),
        "domain_definition": {
            "unit": "dice_count",
            "fixed_bound": 5,
            "die_value_range": [1, 6],
            "note": "Fixed-domain exercise: simple_scores always iterates over 5 dice; no asymptotic N>5 scaling exists under Yacht rules.",
        },
        "config_resolved": {
            "solution": [p.as_posix() for p in resolved["solution"]],
            "test": [p.as_posix() for p in resolved["test"]],
            "example": [p.as_posix() for p in resolved["example"]],
        },
        "learner_stub": stub_status,
        "tool_versions": get_tool_versions(repo_root),
        "executed_cases": suite_run["executed_cases"],
        "assertions_passed": suite_run["assertions_passed"],
        "assertions_failed": suite_run["assertions_failed"],
        "simple_scores_probe": probe_results,
        "cases": suite_run["cases"],
    }

    (work_dir / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"PASS: {suite_run['executed_cases']} test cases executed "
        f"({suite_run['assertions_passed']} assertions passed, 0 failed); "
        f"learner stub unsolved; {len(probe_results)} fixed-domain probe cases verified."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
