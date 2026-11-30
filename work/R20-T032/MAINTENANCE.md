# R20-T032 Maintenance Note — `exercises/practice/list-ops`

## Test Source & Generation Path

The `exercism/cpp` track does **not** use a per-exercise Jinja template for `list-ops`. Instead:

| File | Role | Generated or Hand-Maintained |
| :--- | :--- | :--- |
| `exercises/practice/list-ops/.meta/tests.toml` | Canonical test-case selection synced via `configlet` from Exercism `problem-specifications` | Synced by `configlet sync --tests` |
| `exercises/practice/list-ops/list_ops_test.cpp` | Catch2 C++ test suite implementing enabled cases from `.meta/tests.toml` | Hand-maintained C++ test source |
| `exercises/practice/list-ops/.meta/config.json` | Exercise manifest declaring `solution`, `test`, `example`, and `editor` paths | Maintained metadata |
| `exercises/practice/list-ops/.meta/example.cpp` / `.meta/example.h` | Maintainer reference implementation (never shipped to learners) | Hand-maintained reference |
| `exercises/practice/list-ops/list_ops.cpp` / `list_ops.h` | Unsolved learner starter stub | Hand-maintained stub (kept untouched) |
| `build/` (temporary copy only) | CMake configuration, object files, and compiled test executable | Generated build artifacts (never committed) |

## Anchored Test Cases

The three anchored cases are defined in `exercises/practice/list-ops/.meta/tests.toml` (sourced from Exercism `problem-specifications/exercises/list-ops/canonical-data.json`) and implemented in `exercises/practice/list-ops/list_ops_test.cpp`:

1. `append: empty lists`
2. `append: list to empty list`
3. `append: empty list to list`

## Reproducing Command

Run the isolated reproducibility and reference verification check from the repository root:

```bash
python3 work/R20-T032/check.py
```

The checker:
- Resolves `solution`, `test`, and `example` paths directly from `exercises/practice/list-ops/.meta/config.json`.
- Copies `exercises/practice/list-ops` (including dotfiles) into two fresh temporary directories, substitutes the reference only in the temporary copies, builds with `cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON` and `cmake --build build`, and runs the compiled test binary.
- Verifies that both runs produce identical `list_ops_test.cpp` contents (modulo any documented generated timestamp) and identical executed test-case lists, with non-zero test counts and unchanged learner stub hashes.
- Writes inputs, expected vs. actual results, and tool versions to `work/R20-T032/results.json`.
