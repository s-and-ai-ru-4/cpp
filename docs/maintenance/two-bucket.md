# two-bucket maintenance

This note documents the isolated test runner for the `two-bucket` practice exercise: what
it does, the command to run it, and the tools it needs.

## Command

From the repository root:

```bash
python3 tools/course_checks/r20-t059.py
```

The runner reads `exercises/practice/two-bucket/.meta/config.json`, takes the `solution`,
`test` and `example` paths from its `files` object, and tests the reference (the `example`
files) instead of the learner stub. It prints one line such as
`PASS: 9 test cases ran (31 assertions)`, where the number is the real count of test
cases that ran.

| Option | Meaning |
|---|---|
| `--exercise DIR` | Use another exercise folder (default: `exercises/practice/two-bucket`). |
| `--example-cpp FILE` | Use `FILE` instead of the reference `.cpp`. Used to test the runner itself. |
| `--test-filter SPEC` | Run only the tests matching `SPEC` (Catch test-spec syntax). |

## Exit status

| Status | Meaning |
|---|---|
| `0` | Every test passed and at least one test case ran. |
| `1` | A build error, a failing test, a non-zero exit of the test program, a zero-test run, or a changed exercise file. |
| `130` | The run was interrupted (Ctrl+C or SIGTERM). |

## What the runner guarantees

1. It works in a temporary copy of the exercise (dotfiles included) and substitutes the
   reference only in that copy. The learner stub files are never edited.
2. It hashes every file of the exercise folder with sha256 before and after each run,
   including failing and interrupted runs, and fails if any hash changed.
3. It builds with `cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON`, then
   `cmake --build build`, then runs the generated `two-bucket` test program and checks
   its exit status.
4. A zero-test run counts as a failure, not as a pass.
5. The temporary copy is removed on success, on failure and on interruption.

## Tool requirements

- A C++ compiler that matches the exercise's `CMakeLists.txt` (for example `g++` or `clang++`).
- CMake.
- Python 3.
- macOS or Linux (the runner uses process groups to stop a build cleanly).
- `configlet` is only needed to sync `tests.toml` and is not used by the runner. Fetch it
  with the track script `bin/fetch-configlet` when required.

## File roles

| Path | Role |
|---|---|
| `exercises/practice/two-bucket/.meta/config.json` | Declares the solution, test and example files. |
| `exercises/practice/two-bucket/.meta/example.cpp`, `example.h` | Reference implementation, the files under test. |
| `exercises/practice/two-bucket/two_bucket.cpp`, `two_bucket.h` | Learner stub. Must stay unsolved. |
| `exercises/practice/two-bucket/two_bucket_test.cpp` | The tests. |
| `tools/course_checks/r20-t059.py` | The isolated runner. |

## Generated artifacts

The `build/` directory and the test program exist only inside the runner's temporary
copy and are deleted afterwards. The evidence files under `work/R20-T059/` are coursework
evidence and are not part of an upstream change.

## Verifying the runner

```bash
python3 work/R20-T059/check.py
```

This runs the runner against the real reference, a deliberately failing reference, a
failing test, an empty test selection and an interrupted run, and asserts the exit
status, the learner file hashes and the cleanup for each.