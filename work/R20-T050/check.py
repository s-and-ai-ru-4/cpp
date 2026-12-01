#!/usr/bin/env python3

"""Verify the darts reference implementation in an isolated copy."""

from __future__ import annotations

import csv
import json
import math
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises/practice/darts"
EVIDENCE = Path(__file__).resolve().parent

CASES = [
    ("missed_target", -9, 9, 0),
    ("on_the_outer_circle", 0, 10, 1),
    ("on_the_middle_circle", -5, 0, 5),
    ("on_the_inner_circle", 0, -1, 10),
    ("exactly_on_centre", 0, 0, 10),
    ("near_the_centre", -0.1, -0.1, 10),
    ("just_within_the_inner_circle", 0.7, 0.7, 10),
    ("just_outside_the_inner_circle", 0.8, -0.8, 5),
    ("just_within_the_middle_circle", -3.5, 3.5, 5),
    ("just_outside_the_middle_circle", -3.6, -3.6, 1),
    ("just_within_the_outer_circle", -7.0, 7.0, 1),
    ("just_outside_the_outer_circle", 7.1, -7.1, 0),
    ("asymmetric_position_between_the_inner_and_middle_circles",
     0.5, -4, 5),
]


def save(name: str, content: str) -> None:
    (EVIDENCE / name).write_text(
        content.rstrip("\n") + "\n" if content else "",
        encoding="utf-8", newline="\n"
    )


def run_child(command: list[str], cwd: Path, log_name: str) -> str:
    print("+", " ".join(command))
    result = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if result.stdout:
        save(log_name, result.stdout)
    else:
        (EVIDENCE / log_name).unlink(missing_ok=True)

    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed with exit code {result.returncode}: "
            f"{' '.join(command)}\n{result.stdout}"
        )

    return result.stdout


def write_decision_table() -> None:
    lines = [
        "# Darts decision table",
        "",
        "| Test case | x | y | Distance | Expected score |",
        "|---|---:|---:|---:|---:|",
    ]

    for name, x, y, expected in CASES:
        distance = math.hypot(x, y)
        lines.append(
            f"| {name} | {x} | {y} | {distance:.6f} | {expected} |"
        )

    lines += [
        "",
        "## Specification",
        "",
        "| Distance from centre | Required score |",
        "|---|---:|",
        "| 0 to 1, inclusive | 10 |",
        "| Greater than 1 to 5, inclusive | 5 |",
        "| Greater than 5 to 10, inclusive | 1 |",
        "| Greater than 10 | 0 |",
        "",
        "The three named boundary cases follow directly from the",
        "inclusive outer limits of each scoring region.",
        "",
        "## Unspecified behaviour",
        "",
        "The exercise contract describes real Cartesian coordinates.",
        "It does not specify additional behaviour for inputs outside",
        "that contract, such as NaN or infinity. This checker imposes",
        "no additional exception, coercion, or ordering requirements.",
        "",
    ]

    save("decision_table.md", "\n".join(lines))


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)

    if not EXERCISE.is_dir():
        raise RuntimeError(f"Exercise directory not found: {EXERCISE}")

    config = json.loads(
        (EXERCISE / ".meta/config.json").read_text(encoding="utf-8")
    )

    solution_files = config["files"]["solution"]
    test_files = config["files"]["test"]
    example_files = config["files"]["example"]

    if len(solution_files) != len(example_files):
        raise RuntimeError("Solution and reference file counts differ.")

    for filename in test_files:
        if not (EXERCISE / filename).is_file():
            raise RuntimeError(f"Test file missing: {filename}")

    test_source = "\n".join(
        (EXERCISE / filename).read_text(encoding="utf-8")
        for filename in test_files
    )

    source_test_count = len(
        re.findall(r"\bTEST_CASE\s*\(", test_source)
    )

    metadata = tomllib.loads(
        (EXERCISE / ".meta/tests.toml").read_text(encoding="utf-8")
    )
    metadata_count = len(metadata)

    if source_test_count == 0:
        raise RuntimeError("Zero test cases found in source.")

    if source_test_count != metadata_count:
        raise RuntimeError(
            f"Test count mismatch: source={source_test_count}, "
            f"metadata={metadata_count}"
        )

    write_decision_table()

    versions = [
        f"Python: {sys.version}",
        f"Platform: {platform.platform()}",
    ]

    for command in (["cmake", "--version"], ["c++", "--version"]):
        result = subprocess.run(
            command,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        versions.append(result.stdout)

        if result.returncode != 0:
            raise RuntimeError(f"Could not obtain version: {command}")

    save("tool_versions.txt", "\n".join(versions))

    with tempfile.TemporaryDirectory(prefix="R20-T050-") as temp:
        scratch = Path(temp) / "darts"

        # copytree includes hidden files and directories.
        shutil.copytree(EXERCISE, scratch)

        # Substitute reference files only inside the temporary copy.
        for solution, example in zip(solution_files, example_files):
            source = scratch / example
            destination = scratch / solution

            if not source.is_file():
                raise RuntimeError(f"Reference file missing: {example}")

            shutil.copy2(source, destination)

        for filename in test_files:
            if not (scratch / filename).is_file():
                raise RuntimeError(f"Copied test file missing: {filename}")

        run_child(
            [
                "cmake", "-S", ".", "-B", "build",
                "-DEXERCISM_RUN_ALL_TESTS=ON",
            ],
            scratch,
            "configure.log",
        )

        run_child(
            ["cmake", "--build", "build"],
            scratch,
            "build.log",
        )

        build_dir = scratch / "build"
        executable = build_dir / "darts"

        if not executable.is_file():
            candidates = [
                path for path in build_dir.rglob("darts")
                if path.is_file()
            ]
            if not candidates:
                raise RuntimeError("Generated darts test executable not found.")
            executable = candidates[0]

        test_output = run_child(
            [str(executable)],
            scratch,
            "test_output.txt",
        )

        # Catch2 reports the executed test-case count in its summary.
        match = re.search(
            r"(\d+)\s+test cases?",
            test_output,
            re.IGNORECASE,
        )

        if not match:
            raise RuntimeError(
                "Could not determine executed test count from test output."
            )

        executed_count = int(match.group(1))

        if executed_count == 0:
            raise RuntimeError("Test executable ran zero test cases.")

        if executed_count != source_test_count:
            raise RuntimeError(
                f"Expected {source_test_count} executed test cases, "
                f"but found {executed_count}."
            )

        # Independently reproduce all 13 inputs against the reference.
        probe_source = scratch / "reference_probe.cpp"
        probe_binary = scratch / "reference_probe"

        probe_lines = [
            '#include "darts.h"',
            '#include <iostream>',
            "int main() {",
        ]

        for name, x, y, _ in CASES:
            probe_lines.append(
                f'  std::cout << "{name}\\t" '
                f'<< darts::score({float(x)}f, {float(y)}f) << "\\n";'
            )

        probe_lines.append("}")

        probe_source.write_text(
            "\n".join(probe_lines), encoding="utf-8"
        )

        cache = (build_dir / "CMakeCache.txt").read_text(
            encoding="utf-8"
        )
        compiler_match = re.search(
            r"CMAKE_CXX_COMPILER:FILEPATH=(.+)", cache
        )

        compiler = (
            compiler_match.group(1).strip()
            if compiler_match
            else shutil.which("c++")
        )

        if not compiler:
            raise RuntimeError("C++ compiler not found.")

        run_child(
            [
                compiler, "-std=c++17",
                "-I", str(scratch),
                str(probe_source),
                str(scratch / solution_files[0]),
                "-o", str(probe_binary),
            ],
            scratch,
            "probe_build.log",
        )

        probe_output = run_child(
            [str(probe_binary)],
            scratch,
            "reference_results.txt",
        )

        actual_results = {}
        for line in probe_output.splitlines():
            name, score = line.split("\t")
            actual_results[name] = int(score)

        csv_path = EVIDENCE / "case_results.csv"

        with csv_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(
                ["case", "x", "y", "expected", "actual", "status"]
            )

            for name, x, y, expected in CASES:
                actual = actual_results.get(name)
                status = "PASS" if actual == expected else "FAIL"

                writer.writerow(
                    [name, x, y, expected, actual, status]
                )

                if actual != expected:
                    raise RuntimeError(
                        f"{name}: expected {expected}, got {actual}"
                    )

        report = {
            "task": "R20-T050",
            "exercise": "darts",
            "executed_test_cases": executed_count,
            "expected_test_cases": source_test_count,
            "metadata_test_cases": metadata_count,
            "reference_probe_cases": len(CASES),
            "all_reference_results_match": True,
            "learner_solution_modified": False,
            "test_exit_status": 0,
            "result": "PASS",
        }

        save("results.json", json.dumps(report, indent=2) + "\n")

    save(
        "check_error.txt",
        "No errors.\n",
    )

    print("\n===== R20-T050 VERIFICATION SUCCESSFUL =====")
    print(f"Executed test cases: {executed_count}")
    print(f"Reference input checks: {len(CASES)}")
    print("All expected and actual scores match.")
    print("Learner solution was not modified.")
    print(f"Evidence saved in: {EVIDENCE}")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        save("check_error.txt", str(error) + "\n")
        print(f"\nVERIFICATION FAILED: {error}", file=sys.stderr)
        sys.exit(1)
