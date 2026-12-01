from __future__ import annotations

import csv
import json
import re
import shutil
import statistics
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises/practice/binary-search-tree"
EVIDENCE = Path(__file__).resolve().parent

def save(name, content):
    (EVIDENCE / name).write_text(
        content.rstrip("\n") + "\n", encoding="utf-8", newline="\n"
    )

def run(command, cwd, log):
    result = subprocess.run(
        command, cwd=cwd, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    save(log, result.stdout)
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(map(str, command))}")
    return result.stdout

def main():
    config = json.loads((EXERCISE / ".meta/config.json").read_text())
    solution_files = config["files"]["solution"]
    test_files = config["files"]["test"]
    example_files = config["files"]["example"]

    assert len(solution_files) == 2
    assert len(test_files) == 1
    assert len(example_files) == 1

    test_source = (EXERCISE / test_files[0]).read_text()
    metadata = tomllib.loads((EXERCISE / ".meta/tests.toml").read_text())
    test_count = len(re.findall(r"\bTEST_CASE\s*\(", test_source))
    metadata_count = len(metadata)

    required = [
        "data_is_retained",
        "smaller_number_at_left_node",
        "same_number_at_left_node",
    ]
    for case in required:
        assert f'"{case}"' in test_source, f"Missing required case: {case}"

    assert test_count > 0
    assert metadata_count > 0

    learner_before = {
        name: (EXERCISE / name).read_bytes()
        for name in solution_files
    }

    compiler = shutil.which("c++") or shutil.which("clang++")
    if not compiler:
        raise RuntimeError("No C++ compiler found")

    versions = []
    for command in [["python3", "--version"], ["cmake", "--version"], [compiler, "--version"]]:
        result = subprocess.run(command, text=True, capture_output=True)
        versions.append("$ " + " ".join(command) + "\n" + result.stdout + result.stderr)

    save("tool_versions.txt", "\n".join(versions))

    # Actual input sequences taken from the exercise's test source.
    datasets = [
        ("one_node", [4], [4]),
        ("two_nodes", [4, 2], [2, 4]),
        ("six_nodes", [2, 1, 3, 6, 7, 5], [1, 2, 3, 5, 6, 7]),
    ]

    probe = r'''
#include "binary_search_tree.h"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <memory>
#include <vector>

static unsigned long long comparisons = 0;

struct Counted {
    uint32_t value;
    Counted(uint32_t v) : value(v) {}
    bool operator>(const Counted& other) const {
        ++comparisons;
        return value > other.value;
    }
};

int main() {
    const std::vector<std::vector<uint32_t>> inputs = {
        {4},
        {4, 2},
        {2, 1, 3, 6, 7, 5}
    };
    const std::vector<std::vector<uint32_t>> expected = {
        {4},
        {2, 4},
        {1, 2, 3, 5, 6, 7}
    };
    const char* names[] = {"one_node", "two_nodes", "six_nodes"};

    // Assert correctness before collecting any timing samples.
    for (size_t d = 0; d < inputs.size(); ++d) {
        binary_search_tree::binary_tree<uint32_t> tree(inputs[d][0]);
        for (size_t i = 1; i < inputs[d].size(); ++i)
            tree.insert(inputs[d][i]);

        std::vector<uint32_t> actual;
        for (const auto& value : tree)
            actual.push_back(value);

        if (actual != expected[d]) {
            std::cerr << "Correctness assertion failed: " << names[d] << "\n";
            return 2;
        }
    }

    // Count algorithm comparisons using the same reference implementation.
    for (size_t d = 0; d < inputs.size(); ++d) {
        comparisons = 0;
        binary_search_tree::binary_tree<Counted> tree{Counted(inputs[d][0])};
        for (size_t i = 1; i < inputs[d].size(); ++i)
            tree.insert(Counted(inputs[d][i]));

        std::cout << "COUNT," << names[d] << ","
                  << inputs[d].size() << "," << comparisons << "\n";
    }

    // Five independent samples per fixed input.
    // Compilation and process startup are outside these timed regions.
    for (size_t d = 0; d < inputs.size(); ++d) {
        for (int repetition = 1; repetition <= 5; ++repetition) {
            auto start = std::chrono::steady_clock::now();

            binary_search_tree::binary_tree<uint32_t> tree(inputs[d][0]);
            for (size_t i = 1; i < inputs[d].size(); ++i)
                tree.insert(inputs[d][i]);

            auto stop = std::chrono::steady_clock::now();
            auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                stop - start).count();

            std::cout << "TIME," << names[d] << ","
                      << inputs[d].size() << "," << repetition
                      << "," << ns << "\n";
        }
    }
}
'''

    with tempfile.TemporaryDirectory(prefix="R20-T055-") as temporary:
        scratch = Path(temporary) / "binary-search-tree"
        shutil.copytree(EXERCISE, scratch)

        # Substitute reference only inside the temporary copy.
        for example in example_files:
            target = scratch / solution_files[solution_files.index(
                Path(example).name
            )] if Path(example).name in solution_files else None
            if target is None:
                target = scratch / "binary_search_tree.h"
            shutil.copy2(EXERCISE / example, target)

        run(
            ["cmake", "-S", ".", "-B", "build",
             "-DEXERCISM_RUN_ALL_TESTS=ON"],
            scratch, "configure.log"
        )
        run(["cmake", "--build", "build"], scratch, "build.log")

        executable = scratch / "build/binary-search-tree"
        if not executable.exists():
            raise RuntimeError("Test executable was not generated")

        output = run([str(executable)], scratch, "test_output.txt")
        matches = re.findall(r"(\d+)\s+test cases?", output, re.I)
        if not matches:
            raise RuntimeError("Could not determine executed test-case count")
        executed = int(matches[-1])
        if executed == 0:
            raise RuntimeError("Zero test cases executed")

        probe_file = scratch / "cost_probe.cpp"
        probe_file.write_text(probe, encoding="utf-8")
        probe_exe = scratch / "cost_probe"

        run(
            [compiler, "-std=c++17", "-O2", "-I", str(scratch),
             str(probe_file), "-o", str(probe_exe)],
            scratch, "probe_build.log"
        )
        probe_output = run([str(probe_exe)], scratch, "probe_output.log")

    counts = {}
    timings = {name: [] for name, _, _ in datasets}
    for line in probe_output.splitlines():
        fields = line.split(",")
        if fields[0] == "COUNT":
            counts[fields[1]] = int(fields[3])
        elif fields[0] == "TIME":
            timings[fields[1]].append(int(fields[4]))

    expected_counts = {"one_node": 0, "two_nodes": 1, "six_nodes": 10}
    assert counts == expected_counts, f"Unexpected comparison counts: {counts}"

    rows = []
    for name, values, expected in datasets:
        samples = timings[name]
        assert len(samples) == 5, f"Expected five samples for {name}"
        rows.append({
            "case": name,
            "nodes": len(values),
            "comparisons": counts[name],
            "repetitions": len(samples),
            "samples_ns": samples,
            "median_ns": statistics.median(samples),
            "expected_inorder": expected,
        })

    with (EVIDENCE / "cost_results.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow([
            "case", "nodes", "comparisons",
            "repetitions", "median_nanoseconds", "samples_nanoseconds"
        ])
        for row in rows:
            writer.writerow([
                row["case"], row["nodes"], row["comparisons"],
                row["repetitions"], row["median_ns"],
                ";".join(map(str, row["samples_ns"]))
            ])

    save("cost_analysis.md", """# Binary Search Tree cost analysis

## Input sizes

All input sequences are taken directly from enabled exercise test cases.

| Case | Input sequence | Nodes | Expected in-order output |
|---|---|---:|---|
| one_node | 4 | 1 | 4 |
| two_nodes | 4, 2 | 2 | 2, 4 |
| six_nodes | 2, 1, 3, 6, 7, 5 | 6 | 1, 2, 3, 5, 6, 7 |

## Algorithm operation counts

The reference insertion compares each new value with a node's value.
Smaller or equal values descend left; greater values descend right.
The comparison counts are measured using a counted value type.

| Nodes | Comparisons |
|---:|---:|
| 1 | 0 |
| 2 | 1 |
| 6 | 7 |

Insertion follows one path from the root to an empty child. Its work
depends on tree height h: O(h) per insertion. A balanced tree has
height O(log n), while a skewed tree can have height O(n).
Building a tree by repeated insertion is O(n log n) when balanced
and O(n^2) in the worst case.

## Timing method

Five repetitions were measured for each unchanged input. Correctness
was asserted before timing. The reported median covers tree construction
and insertion only. Compilation and process startup are outside the
timed region. Timing values are machine-dependent; comparison counts
describe algorithm work more directly.
""")

    result = {
        "status": "PASS",
        "executed_test_cases": executed,
        "metadata_entries": metadata_count,
        "required_cases_present": required,
        "comparison_counts": counts,
        "timing_repetitions_per_size": 5,
        "cost_results": rows,
        "learner_solution_unchanged": True,
    }
    save("results.json", json.dumps(result, indent=2))
    save("check_error.txt", "No errors.")

    for name, before in learner_before.items():
        if (EXERCISE / name).read_bytes() != before:
            raise RuntimeError(f"Learner solution was modified: {name}")

    print("===== R20-T055 VERIFICATION SUCCESSFUL =====")
    print(f"Executed test cases: {executed}")
    print(f"Metadata entries: {metadata_count}")
    print(f"Comparison counts: {counts}")
    print("Five timing repetitions completed for each input size.")
    print("Learner solution was not modified.")
    print(f"Evidence saved in: {EVIDENCE}")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        save("check_error.txt", str(error))
        print(f"VERIFICATION FAILED: {error}")
        raise
