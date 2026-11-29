#!/usr/bin/env python3
"""Task R20-T059 (two-bucket): verify the isolated runner tools/course_checks/r20-t059.py.

Run from anywhere:  python3 work/R20-T059/check.py
Exits 0 only if every check passes. Any problem exits non-zero.

It runs the runner in five situations and asserts the exit status, the learner file
hashes (before and after each run) and that the temporary files are cleaned up:
  1. the real reference           -> exit 0, real case count reported
  2. a deliberately failing reference (the test program exits non-zero) -> exit 1
  3. a failing test (a real assertion failure)                          -> exit 1
  4. an empty test selection (zero tests)                               -> exit 1
  5. a run interrupted with SIGTERM                                     -> exit 130
It also checks the maintenance document.
"""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent  # work/R20-T059
REPO = HERE.parents[1]  # repository root
EXERCISE = REPO / "exercises" / "practice" / "two-bucket"
RUNNER = REPO / "tools" / "course_checks" / "r20-t059.py"
DOC = REPO / "docs" / "maintenance" / "two-bucket.md"
INTERRUPT_AFTER_SECONDS = 1.5

FAILING_REFERENCE_SUFFIX = """
// ---- appended by work/R20-T059/check.py: a deliberately failing reference ----
#include <cstdlib>
namespace {
struct DeliberateFailure {
    DeliberateFailure() { std::_Exit(1); }
} deliberate_failure;
}  // namespace
"""

FAILING_TEST_SUFFIX = """
// ---- appended by work/R20-T059/check.py: a deliberately failing test ----
TEST_CASE("deliberate failure for R20-T059", "[r20-t059]") {
    REQUIRE(1 == 2);
}
"""


class CheckError(Exception):
    """Raised when any check fails."""


def need(condition, message):
    if not condition:
        raise CheckError(message)


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def hash_files(exercise, names):
    return {n: hashlib.sha256((exercise / n).read_bytes()).hexdigest() for n in names}


def count_test_cases(test_file):
    return len(re.findall(r"^\s*TEST_CASE\(", test_file.read_text(), re.M))


def count_enabled_cases(tests_toml):
    """Count the [uuid] sections in tests.toml that are not marked include = false."""
    count, enabled = 0, None
    for raw in tests_toml.read_text().splitlines():
        line = raw.strip()
        if re.fullmatch(r"\[[0-9a-fA-F-]{36}\]", line):
            if enabled:
                count += 1
            enabled = True
        elif re.fullmatch(r"include\s*=\s*false", line):
            enabled = False
    if enabled:
        count += 1
    return count


def save_tool_versions():
    lines = []
    for cmd in (["cmake", "--version"], ["g++", "--version"], [sys.executable, "--version"]):
        result = run(cmd, REPO)
        lines.append("$ " + " ".join(cmd))
        lines.append((result.stdout + result.stderr).strip())
        lines.append("")
    (HERE / "tool_versions.txt").write_text("\n".join(lines))


def run_runner(label, extra_args, exercise_dir, files, scratch, interrupt_after=None):
    """Run the runner once. Hash the learner files around it and watch its temp folder."""
    temp_root = scratch / label
    temp_root.mkdir()
    env = dict(os.environ, TMPDIR=str(temp_root))
    names = files["solution"] + files["test"]
    before = hash_files(exercise_dir, names)

    cmd = [sys.executable, str(RUNNER), "--exercise", str(exercise_dir), *extra_args]
    proc = subprocess.Popen(cmd, cwd=REPO, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    if interrupt_after is not None:
        time.sleep(interrupt_after)
        need(proc.poll() is None, f"[{label}] the runner finished before it could be interrupted")
        proc.send_signal(signal.SIGTERM)
    output, _ = proc.communicate()

    after = hash_files(exercise_dir, names)
    (HERE / f"{label}_output.txt").write_text(output)
    return {
        "label": label,
        "exit_code": proc.returncode,
        "output": output.strip(),
        "sha256_before": before,
        "sha256_after": after,
        "leftover_temp_entries": sorted(p.name for p in temp_root.iterdir()),
    }


def judge(result, expected_exit, must_contain, must_not_contain=()):
    """Assert the exit status, the output, the learner hashes and the cleanup."""
    label = result["label"]
    need(
        result["exit_code"] == expected_exit,
        f"[{label}] expected exit status {expected_exit} but got {result['exit_code']}:\n{result['output']}",
    )
    for text in must_contain:
        need(text in result["output"], f"[{label}] output should contain {text!r}:\n{result['output']}")
    for text in must_not_contain:
        need(text not in result["output"], f"[{label}] output should not contain {text!r}:\n{result['output']}")
    need(
        result["sha256_before"] == result["sha256_after"],
        f"[{label}] learner file hashes changed during the run",
    )
    need(
        result["leftover_temp_entries"] == [],
        f"[{label}] temporary files were not cleaned up: {result['leftover_temp_entries']}",
    )
    return {
        "label": label,
        "expected_exit": expected_exit,
        "actual_exit": result["exit_code"],
        "learner_files_unchanged": True,
        "temp_files_cleaned": True,
        "learner_sha256": result["sha256_before"],
        "first_output_line": result["output"].splitlines()[0] if result["output"] else "",
    }


def check_doc():
    need(DOC.exists(), f"missing {DOC}")
    text = DOC.read_text()
    for needle in (
        "python3 tools/course_checks/r20-t059.py",
        "python3 work/R20-T059/check.py",
        "CMake",
        "Python 3",
        "C++ compiler",
    ):
        need(needle in text, f"the maintenance doc must mention: {needle}")


def main():
    config = json.loads((EXERCISE / ".meta" / "config.json").read_text())
    files = config["files"]
    need(RUNNER.exists(), f"missing {RUNNER}")

    # The learner stub and test files must stay exactly as they are in git.
    protected = [str(EXERCISE / name) for name in files["solution"] + files["test"]]
    status = run(["git", "status", "--porcelain", "--", *protected], REPO)
    need(status.returncode == 0, f"git status failed: {status.stderr}")
    need(status.stdout.strip() == "", f"learner files were modified:\n{status.stdout}")

    test_file = EXERCISE / files["test"][0]
    expected_cases = count_test_cases(test_file)
    need(expected_cases > 0, "found no TEST_CASE in the test file")
    toml_cases = count_enabled_cases(EXERCISE / ".meta" / "tests.toml")
    if toml_cases != expected_cases:
        print(f"NOTE: tests.toml lists {toml_cases} enabled cases but the test file has {expected_cases}")

    reference_cpp = EXERCISE / next(ex for ex in files["example"] if ex.endswith(".cpp"))
    save_tool_versions()

    with tempfile.TemporaryDirectory(prefix="r20-t059-check-") as tmp:
        scratch = Path(tmp)
        fixtures = scratch / "fixtures"
        fixtures.mkdir()

        # Fixture 1: a reference that makes the test program exit non-zero.
        failing_cpp = fixtures / "failing_example.cpp"
        failing_cpp.write_text(reference_cpp.read_text() + FAILING_REFERENCE_SUFFIX)

        # Fixture 2: a copy of the exercise whose test file has one extra failing test.
        broken_exercise = fixtures / EXERCISE.name
        shutil.copytree(EXERCISE, broken_exercise)
        broken_test = broken_exercise / files["test"][0]
        broken_test.write_text(broken_test.read_text() + FAILING_TEST_SUFFIX)

        scenarios = [
            ("real_reference", [], EXERCISE, None,
             0, [f"PASS: {expected_cases} test cases ran"], ["FAIL"]),
            ("failing_reference", ["--example-cpp", str(failing_cpp)], EXERCISE, None,
             1, ["FAIL: tests failed"], ["PASS"]),
            ("failing_test", [], broken_exercise, None,
             1, ["FAIL: tests failed", "FAILED"], ["PASS"]),
            ("empty_selection", ["--test-filter", "no such test case"], EXERCISE, None,
             1, ["FAIL: zero-test run"], ["PASS"]),
            ("interrupted_run", [], EXERCISE, INTERRUPT_AFTER_SECONDS,
             130, ["INTERRUPTED"], ["PASS"]),
        ]

        judged = []
        for label, extra, exercise_dir, interrupt_after, exit_code, contains, not_contains in scenarios:
            result = run_runner(label, extra, exercise_dir, files, scratch, interrupt_after)
            judged.append(judge(result, exit_code, contains, not_contains))
            print(f"{label}: exit {result['exit_code']} (expected {exit_code}), "
                  f"learner files unchanged, temp files cleaned up")

    check_doc()

    evidence = {
        "inputs": {
            "declared_files": files,
            "runner": str(RUNNER.relative_to(REPO)),
            "doc": str(DOC.relative_to(REPO)),
            "interrupt_after_seconds": INTERRUPT_AFTER_SECONDS,
        },
        "expected_cases": expected_cases,
        "tests_toml_enabled": toml_cases,
        "scenarios": judged,
    }
    (HERE / "evidence.json").write_text(json.dumps(evidence, indent=2))

    print(f"real reference: {expected_cases} test cases ran, expected {expected_cases}")
    print("PASS: the runner reports the real case count and handles success, failure, "
          "zero tests and interruption correctly")


if __name__ == "__main__":
    try:
        main()
    except CheckError as err:
        print(f"FAIL: {err}")
        sys.exit(1)
    except OSError as err:
        print(f"FAIL: could not run a required tool or read a file: {err}")
        sys.exit(1)