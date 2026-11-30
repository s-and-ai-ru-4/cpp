# Maintenance Guide: `isbn-verifier`

## Isolated Test Runner (R20-T039)

`tools/course_checks/r20-t039.py` runs the `exercises/practice/isbn-verifier` test suite against `.meta/example.cpp` and `.meta/example.h` inside an isolated temporary copy, leaving the unsolved learner stub files (`isbn_verifier.cpp`, `isbn_verifier.h`) untouched.

### Tool Requirements

- **Python**: Python 3.10+ (uses standard library `subprocess`, `tempfile`, `shutil`, `json`, `hashlib`, `pathlib`)
- **CMake**: CMake >= 3.5.1 (verified with CMake 4.5.1)
- **C++ Compiler**: C++17-compatible compiler (`clang++` or `g++`) matching `exercises/practice/isbn-verifier/CMakeLists.txt`

### Commands

Run all enabled tests against the reference solution in an isolated temporary directory:

```sh
python3 tools/course_checks/r20-t039.py
```

Run a specific Catch2 test case filter:

```sh
python3 tools/course_checks/r20-t039.py --filter "valid_isbn"
```

Run the full verification suite (reference pass, deliberately failing reference, empty test selection, and learner file hash invariance):

```sh
python3 work/R20-T039/check.py
```

### Failure & Exit-Code Guarantees

- Exits `0` only when CMake configure/build succeed, the test executable exits `0`, and at least 1 test case is executed.
- Exits non-zero on CMake failure, test assertion failure, or a zero-test run.
- Cleans up temporary directories in all cases (`tempfile.TemporaryDirectory` + `finally` guard).
- Verifies SHA-256 hashes of `isbn_verifier.cpp` and `isbn_verifier.h` remain identical before and after every run.
