#!/usr/bin/env python3

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises/practice/pascals-triangle"
TASK = ROOT / "work/R20-T054"

def run_command(command, cwd):
    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(command)}\n"
            f"Exit code: {result.returncode}\n"
            f"STDOUT:\n{result.stdout}\n"
            f"STDERR:\n{result.stderr}"
        )
    return result

def count_tests(output):
    patterns = [
        r"(\d+)\s+test cases?",
        r"test cases:\s*(\d+)"
    ]

    for pattern in patterns:
        matches = re.findall(pattern, output, re.IGNORECASE)
        if matches:
            return int(matches[-1])

    raise RuntimeError("Could not determine executed test count.")

def find_executable(build_dir, exercise_name):
    valid_names = {
        exercise_name,
        exercise_name.replace("-", "_")
    }

    candidates = [
        path for path in build_dir.rglob("*")
        if path.is_file()
        and path.name in valid_names
        and os.access(path, os.X_OK)
    ]

    if not candidates:
        raise RuntimeError("Exercise test executable not found.")

    return candidates[0]

def prepare_and_test(reference, label):
    config = json.loads(
        (EXERCISE / ".meta/config.json").read_text()
    )

    solution_files = config["files"]["solution"]
    example_files = config["files"]["example"]
    test_files = config["files"]["test"]

    if not all((EXERCISE / item).is_file() for item in test_files):
        raise RuntimeError("Configured test file is missing.")

    with tempfile.TemporaryDirectory(prefix=f"r20-t054-{label}-") as temp:
        temp_exercise = Path(temp) / EXERCISE.name

        shutil.copytree(EXERCISE, temp_exercise)

        reference = Path(reference)

        for solution_file in solution_files:
            suffix = Path(solution_file).suffix

            matching = [
                item for item in example_files
                if Path(item).suffix == suffix
            ]

            if len(matching) != 1:
                raise RuntimeError(
                    f"Cannot uniquely match reference for {solution_file}"
                )

            source = temp_exercise / matching[0]
            destination = temp_exercise / solution_file

            if suffix == ".cpp":
                source = reference

            if not source.is_file():
                raise RuntimeError(f"Missing reference file: {source}")

            shutil.copy2(source, destination)

        configure = run_command(
            ["cmake", "-S", ".", "-B", "build",
             "-DEXERCISM_RUN_ALL_TESTS=ON"],
            temp_exercise
        )

        build = run_command(
            ["cmake", "--build", "build"],
            temp_exercise
        )

        executable = find_executable(
            temp_exercise / "build",
            EXERCISE.name
        )

        tests = subprocess.run(
            [str(executable)],
            cwd=temp_exercise,
            capture_output=True,
            text=True
        )

        output = tests.stdout + "\n" + tests.stderr

        if tests.returncode != 0:
            raise RuntimeError(
                f"{label}: Tests failed with exit code "
                f"{tests.returncode}\n{output}"
            )

        count = count_tests(output)

        if count == 0:
            raise RuntimeError("Zero-test run detected.")

        (TASK / f"{label}_configure.log").write_text(
            configure.stdout + configure.stderr
        )
        (TASK / f"{label}_build.log").write_text(
            build.stdout + build.stderr
        )
        (TASK / f"{label}_output.txt").write_text(output)

        return {
            "label": label,
            "exit_code": tests.returncode,
            "test_count": count,
            "stdout": tests.stdout,
            "stderr": tests.stderr
        }

def main():
    TASK.mkdir(parents=True, exist_ok=True)

    versions = {}
    for name, command in {
        "Python": ["python3", "--version"],
        "CMake": ["cmake", "--version"],
        "Compiler": ["clang++", "--version"]
    }.items():
        result = subprocess.run(
            command, capture_output=True, text=True
        )
        versions[name] = (result.stdout or result.stderr).splitlines()[0]

    (TASK / "versions.txt").write_text(
        "\n".join(f"{key}: {value}" for key, value in versions.items())
        + "\n"
    )

    original = TASK / "before.cpp"
    improved = TASK / "after.cpp"

    if not original.is_file() or not improved.is_file():
        raise RuntimeError("before.cpp or after.cpp is missing.")

    before = prepare_and_test(original, "before")
    after = prepare_and_test(improved, "after")

    if before["test_count"] != after["test_count"]:
        raise RuntimeError("Before/after test counts do not match.")

    if before["test_count"] != 8:
        raise RuntimeError(
            f"Expected 8 enabled test cases, got {before['test_count']}."
        )

    if before["stdout"] != after["stdout"]:
        raise RuntimeError("Before/after test outputs differ.")

    if before["stderr"] != after["stderr"]:
        raise RuntimeError("Before/after stderr differs.")

    results = {
        "task": "R20-T054",
        "exercise": "pascals-triangle",
        "versions": versions,
        "before": {
            "exit_code": before["exit_code"],
            "test_count": before["test_count"]
        },
        "after": {
            "exit_code": after["exit_code"],
            "test_count": after["test_count"]
        },
        "behavior_matches": True,
        "learner_files_modified": False
    }

    (TASK / "results.json").write_text(
        json.dumps(results, indent=2) + "\n"
    )

    print("R20-T054 verification successful.")
    print(f"Before: {before['test_count']} tests passed.")
    print(f"After:  {after['test_count']} tests passed.")
    print("Before/after output matches.")
    print("Learner solution was not modified.")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"VERIFICATION FAILED: {error}", file=sys.stderr)
        sys.exit(1)
