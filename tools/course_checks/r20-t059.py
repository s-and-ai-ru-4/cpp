#!/usr/bin/env python3
"""Isolated test runner for exercises/practice/two-bucket.

Builds the exercise's reference implementation in a temporary copy, runs its tests,
and reports the real number of test cases that ran. The exercise folder itself is
never written to: the files are hashed before and after every run, and the temporary
copy is removed even when the run fails or is interrupted.

Usage:
    python3 tools/course_checks/r20-t059.py [--exercise DIR] [--example-cpp FILE]
                                            [--test-filter SPEC]

    --exercise DIR       exercise folder (default: exercises/practice/two-bucket)
    --example-cpp FILE   use FILE instead of the reference .cpp (for testing the runner)
    --test-filter SPEC   run only the tests matching SPEC (Catch test-spec syntax)

Exit status: 0 = every test passed, 1 = failure (build error, failing tests, zero tests
ran, or an exercise file changed), 130 = interrupted.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE = REPO / "exercises" / "practice" / "two-bucket"
CMAKE_FLAG = "-DEXERCISM_RUN_ALL_TESTS=ON"
PASS_LINE = re.compile(r"All tests passed \((\d+) assertions? in (\d+) test cases?\)")
IGNORED_FILES = {".DS_Store"}


class RunnerFailure(Exception):
    """The run failed for a reason worth reporting."""


class Interrupted(BaseException):
    """Raised when the runner receives SIGTERM."""


def on_sigterm(signum, frame):
    raise Interrupted()


def need(condition, message):
    if not condition:
        raise RunnerFailure(message)


def run(cmd, cwd):
    """Run a command in its own process group; kill the whole group if we are interrupted."""
    proc = subprocess.Popen(
        cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, start_new_session=True,
    )
    try:
        output, _ = proc.communicate()
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        raise
    return proc.returncode, output


def hash_tree(root):
    """sha256 of every file under root (dotfiles included), keyed by relative path."""
    digests = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name not in IGNORED_FILES:
            digests[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def count_test_cases(test_file):
    return len(re.findall(r"^\s*TEST_CASE\(", test_file.read_text(), re.M))


def run_in_copy(exercise, files, example_cpp, test_filter):
    """Build and test the reference in a temporary copy. Returns (cases, assertions)."""
    solution, test, example = files["solution"], files["test"], files["example"]
    need(len(solution) == len(example), "config.json: solution and example lists differ in length")

    replacements = {sol: exercise / ex for sol, ex in zip(solution, example)}
    if example_cpp is not None:
        cpp_name = next(name for name in solution if name.endswith(".cpp"))
        replacements[cpp_name] = example_cpp
    for source in replacements.values():
        need(source.is_file(), f"missing reference file: {source}")

    expected = None if test_filter else count_test_cases(exercise / test[0])

    with tempfile.TemporaryDirectory(prefix="r20-t059-") as tmp:
        # Keep the folder name: CMake names the test program after it.
        copy = Path(tmp) / exercise.name
        shutil.copytree(exercise, copy)  # copies dotfiles too
        for name, source in replacements.items():
            shutil.copyfile(source, copy / name)

        code, out = run(["cmake", "-S", ".", "-B", "build", CMAKE_FLAG], copy)
        need(code == 0, f"cmake configure failed (exit code {code}):\n{out}")

        exe = copy / "build" / exercise.name
        code, out = run(["cmake", "--build", "build"], copy)
        if code != 0:
            # The track's CMakeLists also runs the tests as part of the build, so a failing
            # test shows up here. If the test program exists, it compiled and linked,
            # which means the tests are what failed.
            if exe.is_file():
                raise RunnerFailure(f"tests failed (the build runs the tests; exit code {code}):\n{out}")
            raise RunnerFailure(f"build failed (exit code {code}):\n{out}")
        need(exe.is_file(), f"test program not found at {exe}")

        code, out = run([str(exe)] + ([test_filter] if test_filter else []), copy)

    if "No test cases matched" in out or "No tests ran" in out:
        raise RunnerFailure(f"zero-test run: no test cases ran\n{out}")
    need(code == 0, f"tests failed (exit code {code}):\n{out}")

    match = PASS_LINE.search(out)
    need(match, f"could not find the 'All tests passed' summary:\n{out}")
    assertions, cases = int(match.group(1)), int(match.group(2))
    need(cases > 0, "zero-test run: 0 test cases ran")
    if expected is not None:
        need(cases == expected, f"expected {expected} test cases but {cases} ran")
    return cases, assertions


def main(argv):
    parser = argparse.ArgumentParser(description="Isolated test runner for two-bucket")
    parser.add_argument("--exercise", default=str(DEFAULT_EXERCISE))
    parser.add_argument("--example-cpp")
    parser.add_argument("--test-filter")
    args = parser.parse_args(argv[1:])

    signal.signal(signal.SIGTERM, on_sigterm)
    exercise = Path(args.exercise).resolve()
    example_cpp = Path(args.example_cpp).resolve() if args.example_cpp else None

    try:
        config = json.loads((exercise / ".meta" / "config.json").read_text())
        files = config["files"]
    except (OSError, ValueError, KeyError) as err:
        print(f"FAIL: cannot read the exercise metadata: {err}")
        return 1

    before = hash_tree(exercise)
    status = 0
    try:
        cases, assertions = run_in_copy(exercise, files, example_cpp, args.test_filter)
        print(f"PASS: {cases} test cases ran ({assertions} assertions)")
    except RunnerFailure as err:
        print(f"FAIL: {err}")
        status = 1
    except OSError as err:
        print(f"FAIL: could not run a required tool or read a file: {err}")
        status = 1
    except (KeyboardInterrupt, Interrupted):
        print("INTERRUPTED: the run was stopped and the temporary copy was removed")
        status = 130
    finally:
        after = hash_tree(exercise)

    if before != after:
        changed = sorted(
            (set(before) ^ set(after)) | {k for k in before if k in after and before[k] != after[k]}
        )
        print(f"FAIL: files in the exercise changed during the run: {changed}")
        return 1
    print("exercise files unchanged: sha256 of every file matches before and after the run")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv))