# Minesweeper Maintenance & Metadata Map

## Maintained File-Role Map (`exercises/practice/minesweeper`)

| Role | Maintained Path(s) | Notes |
| --- | --- | --- |
| Metadata manifest | `exercises/practice/minesweeper/.meta/config.json` | Declares `"solution"`, `"test"`, and `"example"` roles (no `"editor"` key is declared). |
| Canonical test mapping | `exercises/practice/minesweeper/.meta/tests.toml` | Lists the 12 enabled canonical test cases (`no rows`, `no columns`, `no mines`, etc.). |
| Learner stub (`solution`) | `exercises/practice/minesweeper/minesweeper.cpp`, `exercises/practice/minesweeper/minesweeper.h` | Kept unsolved in the repository (`TODO: add your solution here`). |
| Test suite (`test`) | `exercises/practice/minesweeper/minesweeper_test.cpp` | Catch2 test cases exercising `minesweeper::annotate(...)`. |
| Reference solution (`example`) | `exercises/practice/minesweeper/.meta/example.cpp`, `exercises/practice/minesweeper/.meta/example.h` | Track reference solution substituted only in temporary build copies. |
| Build & Catch2 harness | `exercises/practice/minesweeper/CMakeLists.txt`, `exercises/practice/minesweeper/test/catch.hpp`, `exercises/practice/minesweeper/test/tests-main.cpp` | Exercise-level CMake definition and bundled Catch2 runner. |
| Learner instructions | `exercises/practice/minesweeper/.docs/instructions.md` | Problem statement shown to learners. |

## How the Runner Finds `minesweeper_test.cpp` and `.meta/example.cpp`

1. **Exercise-level CMake (`exercises/practice/minesweeper/CMakeLists.txt`):**
   - Reads the exercise directory name (`minesweeper`) and replaces `-` with `_` to compute `${file}` (`minesweeper`).
   - Adds executable target `minesweeper` from `${file}_test.cpp` (`minesweeper_test.cpp`), `${file}.cpp` (`minesweeper.cpp`), and `${file}.h` (`minesweeper.h`), plus `test/tests-main.cpp` (or Catch2), then defines custom target `test_minesweeper` to execute `./minesweeper`.
2. **Track-level CMake (`CMakeLists.txt` at repository root):**
   - Calls `add_exercises("practice" "example")`, which discovers `exercises/practice/minesweeper`.
   - `build_fixup` copies the exercise into `build_exercises/practice/minesweeper/` and renames `.meta/example.h` -> `minesweeper.h` and `.meta/example.cpp` -> `minesweeper.cpp` inside that staging copy before adding it as a subdirectory.
3. **Config-driven checker (`tools/course_checks/r20-t038.py` and `work/R20-T038/check.py`):**
   - Reads `exercises/practice/minesweeper/.meta/config.json` directly instead of guessing filenames, verifies every path in `"files"` stays inside `exercises/practice/minesweeper` (rejecting parent traversal `..` or absolute paths), and substitutes `.meta/example.*` onto `minesweeper.*` only inside an isolated temporary copy.

## Generated / Transient Artifacts (Not Maintained Source Files)

- `build/` and `build/minesweeper` (temporary CMake build directory and compiled test binary created inside the isolated temp copy, or locally if a developer runs CMake).
- `build_exercises/` (staging copy created when running root `CMakeLists.txt`).
- `work/R20-T038/results.json` (coursework check output; omitted from any later upstream branch).

## Reproducible Validation Commands

```bash
python3 tools/course_checks/r20-t038.py
python3 work/R20-T038/check.py
```
