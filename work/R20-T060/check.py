#!/usr/bin/env python3
"""Task R20-T060 (space-age): check the hint's decision table against the real tests.

Run from anywhere:  python3 work/R20-T060/check.py
Exits 0 only if every check passes. Any problem exits non-zero.

It checks that:
  1. the learner stub and test files are unchanged
  2. the reference passes every test (built in a temporary copy with
     -DEXERCISM_RUN_ALL_TESTS=ON) and each named case passes on its own
  3. the inputs and expected values in the tests follow from the specification
     (instructions.md), and the reference really returns them
  4. .docs/hints.md contains a decision table row for every selected input and outcome,
     states only what the tests and instructions support, and lists what is unspecified
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent  # work/R20-T060
REPO = HERE.parents[1]  # repository root
EXERCISE = REPO / "exercises" / "practice" / "space-age"
INSTRUCTIONS = EXERCISE / ".docs" / "instructions.md"
HINTS = EXERCISE / ".docs" / "hints.md"
CMAKE_FLAG = "-DEXERCISM_RUN_ALL_TESTS=ON"
PASS_LINE = re.compile(r"All tests passed \((\d+) assertions? in (\d+) test cases?\)")

NAMED_CASES = ["age_in_seconds", "age_in_earth_years", "age_in_mercury_years"]

# Phrases that would turn "unspecified" behaviour into a rule.
IMPOSING_PHRASES = [
    "must throw", "should throw", "throw an exception", "must round", "should round",
    "round to", "must call", "must be called", "call order is required",
]
# Words that must not appear in instructions.md, because the hint says it is silent on them.
SILENT_WORDS = ["negative", "exception", "throw", "error", "invalid", "round", "rounded", "rounding"]

CASE_RE = re.compile(r'TEST_CASE\(\s*"([^"]+)"[^)]*\)\s*\{(.*?)\n\}', re.S)
CTOR_RE = re.compile(r"space_age::space_age\s+\w+\(\s*(\d+)\s*\)")
CHECK_RE = re.compile(
    r"REQUIRE\(\s*\w+\.seconds\(\)\s*==\s*(\d+)\s*\)"
    r"|REQUIRE_THAT\(\s*\w+\.(on_\w+)\(\)\s*,\s*Catch::Matchers::WithinAbs\(\s*([0-9.]+)\s*,\s*accuracy\s*\)\s*\)"
)


class CheckError(Exception):
    """Raised when any check fails."""


def need(condition, message):
    if not condition:
        raise CheckError(message)


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def count_test_cases(source):
    return len(re.findall(r"^\s*TEST_CASE\(", source, re.M))


def save_tool_versions():
    lines = []
    for cmd in (["cmake", "--version"], ["g++", "--version"], [sys.executable, "--version"]):
        result = run(cmd, REPO)
        lines.append("$ " + " ".join(cmd))
        lines.append((result.stdout + result.stderr).strip())
        lines.append("")
    (HERE / "tool_versions.txt").write_text("\n".join(lines))


def parse_tests(source):
    """Return {case name: {"seconds": int, "checks": [(call, expected_text), ...]}}."""
    cases = {}
    for name, body in CASE_RE.findall(source):
        ctor = CTOR_RE.search(body)
        need(ctor, f"could not find the space_age constructor call in test '{name}'")
        checks = []
        for m in CHECK_RE.finditer(body):
            if m.group(1) is not None:
                checks.append(("seconds", m.group(1)))
            else:
                checks.append((m.group(2), m.group(3)))
        need(checks, f"could not find any expected value in test '{name}'")
        cases[name] = {"seconds": int(ctor.group(1)), "checks": checks}
    return cases


def read_spec(text):
    """Earth year in seconds, plus the orbital period (as written) of each other planet."""
    need(re.search(r"31,?557,?600", text), "instructions.md does not give the Earth year as 31,557,600 seconds")
    periods = {}
    for planet in ("Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"):
        m = re.search(rf"^[^\n]*{planet}[^0-9\n]*([0-9]+\.[0-9]+)", text, re.M)
        need(m, f"could not find the orbital period of {planet} in instructions.md")
        periods[planet.lower()] = m.group(1)
    return 31557600, periods


def derived_years(seconds, call, earth_seconds, periods):
    years = seconds / earth_seconds
    if call == "on_earth":
        return years
    return years / float(periods[call.removeprefix("on_")])


def build_and_test_reference(files, expected_cases, cases):
    """Build the exercise in a temporary copy with the reference swapped in, run its tests,
    then call the reference directly for every selected input."""
    reference = {sol: EXERCISE / ex for sol, ex in zip(files["solution"], files["example"])}
    cpp_name = next(name for name in files["solution"] if name.endswith(".cpp"))
    with tempfile.TemporaryDirectory() as tmp:
        # Keep the folder name: CMake names the test program after it.
        copy = Path(tmp) / EXERCISE.name
        shutil.copytree(EXERCISE, copy)  # copies dotfiles such as .meta and .docs too
        for name, source in reference.items():
            shutil.copyfile(source, copy / name)

        step = run(["cmake", "-S", ".", "-B", "build", CMAKE_FLAG], copy)
        need(step.returncode == 0, f"cmake configure failed:\n{step.stdout}{step.stderr}")
        step = run(["cmake", "--build", "build"], copy)
        need(step.returncode == 0, f"build or tests failed (exit code {step.returncode}):\n{step.stdout}{step.stderr}")

        exe = copy / "build" / EXERCISE.name
        need(exe.exists(), f"test program not found at {exe}")

        result = run([str(exe)], copy)
        output = result.stdout + result.stderr
        (HERE / "reference_test_output.txt").write_text(output)
        need(result.returncode == 0, f"tests failed (exit code {result.returncode}):\n{output}")
        match = PASS_LINE.search(output)
        need(match, f"could not find the 'All tests passed' summary:\n{output}")
        ran = int(match.group(2))
        need(ran > 0, "zero test cases ran")
        need(ran == expected_cases, f"expected {expected_cases} test cases but {ran} ran")

        listing = run([str(exe), "--list-test-names-only"], copy)
        names = [line.strip() for line in listing.stdout.splitlines() if line.strip()]
        named = {}
        for case in NAMED_CASES:
            need(case in names, f"named case '{case}' not found. Test names are: {names}")
            single = run([str(exe), case], copy)
            single_out = single.stdout + single.stderr
            found = PASS_LINE.search(single_out)
            need(
                single.returncode == 0 and found and int(found.group(2)) == 1,
                f"named case '{case}' did not pass on its own:\n{single_out}",
            )
            named[case] = "passed"

        # Call the reference directly for every selected input and record the actual values.
        lines = ['#include <cstdio>', '#include "space_age.h"', "", "int main() {"]
        for name in NAMED_CASES:
            for call, _ in cases[name]["checks"]:
                lines += [
                    "    {",
                    f"        const space_age::space_age age({cases[name]['seconds']});",
                    f'        std::printf("{name}|{call}|%.9f\\n", static_cast<double>(age.{call}()));',
                    "    }",
                ]
        lines += ["}", ""]
        (copy / "probe.cpp").write_text("\n".join(lines))
        compiler = shutil.which("g++") or shutil.which("c++")
        need(compiler, "no C++ compiler found (g++ or c++)")
        step = run([compiler, "-std=c++17", "-I.", "probe.cpp", cpp_name, "-o", "probe"], copy)
        need(step.returncode == 0, f"probe failed to compile:\n{step.stdout}{step.stderr}")
        probe = run([str(copy / "probe")], copy)
        need(probe.returncode == 0, f"probe exited with {probe.returncode}")
        actual = {}
        for line in probe.stdout.splitlines():
            name, call, value = line.split("|")
            actual[(name, call)] = float(value)
        (HERE / "probe_output.txt").write_text(probe.stdout)

    return {
        "exit_code": result.returncode,
        "expected_cases": expected_cases,
        "actual_cases": ran,
        "assertions": int(match.group(1)),
        "named_cases": named,
    }, actual


def check_spec_and_tests(test_source, cases, accuracy, actual, earth_seconds, periods):
    """The expected values follow from the specification, and the reference returns them."""
    rows = []
    for name in NAMED_CASES:
        need(name in cases, f"test case '{name}' not found in the test file")
        seconds = cases[name]["seconds"]
        for call, expected_text in cases[name]["checks"]:
            got = actual[(name, call)]
            if call == "seconds":
                expected = float(expected_text)
                need(got == expected, f"[{name}] seconds() should return {expected_text} but returned {got}")
                derived = expected
            else:
                expected = float(expected_text)
                derived = derived_years(seconds, call, earth_seconds, periods)
                need(
                    abs(derived - expected) <= accuracy,
                    f"[{name}] {call}(): the specification gives {derived:.4f} but the test expects {expected_text}",
                )
                need(
                    abs(got - expected) <= accuracy,
                    f"[{name}] {call}(): the reference returned {got:.4f}, expected {expected_text}",
                )
            rows.append({
                "test": name, "input_seconds": seconds, "call": call + "()",
                "expected": expected_text, "derived_from_specification": round(derived, 6),
                "reference_actual": round(got, 6),
            })
    return rows


def has_row(hint, *needles):
    return any(
        line.lstrip().startswith("|") and all(n in line for n in needles)
        for line in hint.splitlines()
    )


def check_hint(test_source, cases, accuracy, earth_seconds, periods, spec_text):
    need(HINTS.exists(), f"missing {HINTS}")
    hint = HINTS.read_text()
    lower = hint.lower()

    # 1. One table row per selected input and outcome, with the working shown.
    for name in NAMED_CASES:
        seconds = cases[name]["seconds"]
        for call, expected_text in cases[name]["checks"]:
            needles = [f"`{name}`", f"{seconds:,}", f"`{call}()`"]
            if call == "seconds":
                needles.append(f"{int(expected_text):,}")
            else:
                derived = derived_years(seconds, call, earth_seconds, periods)
                needles += [expected_text, f"{derived:.3f}"]
                if call == "on_earth":
                    needles.append(f"{earth_seconds:,}")
                else:
                    needles += [periods[call.removeprefix('on_')], f"{seconds / earth_seconds:.3f}"]
            need(
                has_row(hint, *needles),
                f"hints.md needs a table row for {name} {call}() containing: {', '.join(needles)}",
            )
    need(f"{accuracy}" in hint, f"hints.md must mention the test tolerance {accuracy}")

    # 2. The C++ representation claims are true for these tests.
    all_seconds = [int(s) for s in CTOR_RE.findall(test_source)]
    int_max = 2**31 - 1
    selected_max = max(cases[n]["seconds"] for n in NAMED_CASES)
    need(selected_max <= int_max, "a selected input no longer fits in a 32-bit int; the hint's claim is wrong")
    need(f"{int_max - selected_max:,}" in hint, f"hints.md must say the selected inputs are {int_max - selected_max:,} short of {int_max:,}")
    need(f"{int_max:,}" in hint, f"hints.md must mention {int_max:,}")
    larger = sorted(s for s in all_seconds if s > int_max)
    need(len(larger) >= 2, "expected later tests with inputs above the 32-bit int limit")
    for value in (3000000000, 8210123456):
        need(value in all_seconds, f"the test file has no input {value:,}")
        need(f"{value:,}" in hint, f"hints.md must mention the test input {value:,}")
    need("long long" in hint and "double" in hint, "hints.md must name the 64-bit and floating-point types")
    earth_case = cases["age_in_earth_years"]
    need(
        earth_case["seconds"] // earth_seconds == 31 and "31 with integer division" in hint,
        "hints.md must show that integer division gives 31 for the Earth example",
    )
    need(test_source.count("const space_age::space_age") == len(all_seconds), "not every test object is const")
    need("`const`" in hint, "hints.md must explain that the test objects are const")

    # 3. The "unspecified" list is true, and no extra rule is imposed.
    need("What the exercise leaves unspecified" in hint, "hints.md needs the 'What the exercise leaves unspecified' section")
    need(
        len(re.findall(r"space_age::space_age\s+\w+\s*[({]", test_source)) == len(all_seconds),
        "a test builds the object with something other than a positive whole number of seconds",
    )
    need(all(s > 0 for s in all_seconds), "a test uses a zero or negative number of seconds")
    need("THROWS" not in test_source, "a test checks for an exception, so the hint's claim is wrong")
    checks = cases["age_in_mercury_years"]["checks"]
    calls = [c for c, _ in checks]
    need(calls.index("on_earth") < calls.index("on_mercury"), "the Mercury test no longer asks on_earth() first")
    for word in SILENT_WORDS:
        need(
            not re.search(rf"\b{word}\b", spec_text, re.I),
            f"instructions.md mentions '{word}', so the 'unspecified' section needs review",
        )
    need("31.69" in spec_text and "31.69" in hint, "the 31.69 illustration must be in instructions.md and discussed in the hint")
    for phrase in IMPOSING_PHRASES:
        need(phrase not in lower, f"hints.md imposes a rule with '{phrase}', which the specification does not require")

    # 4. No solution listing.
    need("```" not in hint, "hints.md must not contain a code listing")
    return True


def main():
    config = json.loads((EXERCISE / ".meta" / "config.json").read_text())
    files = config["files"]

    # The learner stub and test files must stay exactly as they are in git.
    # (hints.md is allowed to change: that is the contribution.)
    protected = [str(EXERCISE / name) for name in files["solution"] + files["test"]]
    status = run(["git", "status", "--porcelain", "--", *protected], REPO)
    need(status.returncode == 0, f"git status failed: {status.stderr}")
    need(status.stdout.strip() == "", f"learner files were modified:\n{status.stdout}")

    test_source = (EXERCISE / files["test"][0]).read_text()
    expected_cases = count_test_cases(test_source)
    need(expected_cases > 0, "found no TEST_CASE in the test file")

    accuracy_match = re.search(r"const double accuracy\s*=\s*([0-9.]+)\s*;", test_source)
    need(accuracy_match, "could not find the accuracy value in the test file")
    accuracy = float(accuracy_match.group(1))

    spec_text = INSTRUCTIONS.read_text()
    earth_seconds, periods = read_spec(spec_text)
    cases = parse_tests(test_source)

    save_tool_versions()
    build, actual = build_and_test_reference(files, expected_cases, cases)
    rows = check_spec_and_tests(test_source, cases, accuracy, actual, earth_seconds, periods)
    check_hint(test_source, cases, accuracy, earth_seconds, periods, spec_text)

    evidence = {
        "inputs": {
            "declared_files": files,
            "instructions": str(INSTRUCTIONS.relative_to(REPO)),
            "hint": str(HINTS.relative_to(REPO)),
            "earth_year_seconds": earth_seconds,
            "mercury_orbital_period": periods["mercury"],
            "accuracy": accuracy,
            "cmake_flag": CMAKE_FLAG,
        },
        "expected_cases": expected_cases,
        "reference_build": build,
        "decision_table_checks": rows,
    }
    (HERE / "evidence.json").write_text(json.dumps(evidence, indent=2))

    print(f"reference: {build['actual_cases']} test cases ran "
          f"({build['assertions']} assertions), expected {build['expected_cases']}, "
          f"exit code {build['exit_code']}")
    print("named cases: " + ", ".join(f"{k} {v}" for k, v in build["named_cases"].items()))
    for row in rows:
        print(f"{row['test']} {row['call']} for {row['input_seconds']:,} s: "
              f"test expects {row['expected']}, specification gives {row['derived_from_specification']}, "
              f"reference returns {row['reference_actual']}")
    print("PASS: tests, specification, reference and hint all agree")


if __name__ == "__main__":
    try:
        main()
    except CheckError as err:
        print(f"FAIL: {err}")
        sys.exit(1)
    except OSError as err:
        print(f"FAIL: could not run a required tool or read a file: {err}")
        sys.exit(1)