# R20-T028 Maintenance Map — `exercises/practice/raindrops`

## Maintained Files (Resolved from `.meta/config.json`)

The runner parses `exercises/practice/raindrops/.meta/config.json` (`files` object) directly instead of guessing filenames, rejects parent traversal (`..`) or paths outside `exercises/practice/raindrops`, and verifies every declared file exists:

| Category (`config.json`) | Tracked Path(s) | Purpose |
| :--- | :--- | :--- |
| `files.solution` | `raindrops.cpp`, `raindrops.h` | Unsolved learner starter stub (never modified in working tree) |
| `files.test` | `raindrops_test.cpp` | Catch2 test suite (`the_sound_for_1_is_1`, `the_sound_for_3_is_pling`, `the_sound_for_5_is_plang`, and all enabled cases) |
| `files.example` | `.meta/example.cpp`, `.meta/example.h` | Maintainer reference implementation substituted only inside the temporary copy |
| `files.editor` | `CMakeLists.txt` (and any declared editor/support files) | Build configuration and test harness files |

## How the Runner Finds Tests and Reference Files

1. Reads `exercises/practice/raindrops/.meta/config.json`.
2. Resolves `files.test` -> `exercises/practice/raindrops/raindrops_test.cpp` and `files.example` -> `exercises/practice/raindrops/.meta/example.cpp` (plus `.meta/example.h` if declared).
3. Copies `exercises/practice/raindrops` (including dotfiles) into a temporary directory, copies each file in `files.example` over its matching extension in `files.solution` inside that temporary copy, configures with `cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON`, builds with `cmake --build build`, and executes the compiled test binary.

## Tracked Sources vs. Generated Artifacts

- **Tracked source files:** `raindrops.cpp`, `raindrops.h`, `raindrops_test.cpp`, `CMakeLists.txt`, `.meta/config.json`, `.meta/example.cpp`, `.meta/example.h`, `.meta/tests.toml`, `.docs/instructions.md`.
- **Generated artifacts (temporary only, never committed):** `build/` directory, CMake cache/Makefiles, object files (`.o`), and the compiled `raindrops` test binary.

## Reproducing Command

```bash
python3 work/R20-T028/check.py
```
