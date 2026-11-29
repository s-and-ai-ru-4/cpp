# Acronym Exercise Maintenance

This page documents the test-generation and verification route for `exercises/practice/acronym`, covering the path from `exercises/practice/acronym/.meta/tests.toml` to `exercises/practice/acronym/acronym_test.cpp` and its CMake build/test execution.

## File Ownership: Generated vs. Manually Maintained

| File | Maintenance Model | Notes |
| --- | --- | --- |
| `exercises/practice/acronym/.meta/tests.toml` | Auto-generated / synced | Synced from upstream `problem-specifications` via `configlet sync`. |
| `exercises/practice/acronym/acronym_test.cpp` | Manually maintained | Hand-written Catch2 C++ test suite; no per-exercise Jinja template or C++ test generator exists on `main`. |
| `exercises/practice/acronym/.meta/example.cpp` | Manually maintained | Reference implementation source. |
| `exercises/practice/acronym/.meta/example.h` | Manually maintained | Reference implementation header. |
| `exercises/practice/acronym/.meta/config.json` | Manually maintained | Exercise manifest (`solution`, `test`, `example` paths); formatted by `configlet fmt`. |
| `exercises/practice/acronym/acronym.cpp` | Manually maintained (stub) | Learner stub; must remain unsolved in the repository. |
| `exercises/practice/acronym/acronym.h` | Manually maintained (stub) | Learner stub; must remain unsolved in the repository. |
| `exercises/practice/acronym/CMakeLists.txt` | Manually maintained | Exercise CMake recipe; defines target `acronym` and custom target `test_acronym`. |

## Reproducing the Tests

1. **Metadata / formatting check** (from repo root):
   ```sh
   bin/fetch-configlet
   bin/check-configlet-fmt.sh
   ```
   To sync canonical test metadata for this exercise:
   ```sh
   bin/configlet sync --exercise acronym --tests
   ```

2. **Build and run tests in a temporary copy** (never overwrite the learner stubs in the working tree):
   Copy `exercises/practice/acronym` (including dotfiles `.meta/` and `.docs/`) to a temporary directory, copy `.meta/example.h` to `acronym.h` and `.meta/example.cpp` to `acronym.cpp`, and run:
   ```sh
   cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON
   cmake --build build
   ./build/acronym
   ```
   - **Generated test executable**: `build/acronym` (relative to the copied exercise directory).
   - **Compiler flags**: `CMakeLists.txt` enables `-Wall -Wextra -Wpedantic -Werror` on GNU/Clang and compiles all 9 test cases only when `-DEXERCISM_RUN_ALL_TESTS=ON` is set.

3. **Automated reproducibility & verification check**:
   ```sh
   python3 tools/course_checks/r20-t052.py
   ```
   Or for the task-local check with evidence output in `work/R20-T052/`:
   ```sh
   python3 work/R20-T052/check.py
   ```

## Case-to-Output Mapping (`tests.toml` → `acronym_test.cpp`)

All 9 enabled entries in `exercises/practice/acronym/.meta/tests.toml` map 1-to-1 to `TEST_CASE` blocks in `exercises/practice/acronym/acronym_test.cpp`:

| `tests.toml` UUID | `tests.toml` `description` | `acronym_test.cpp` `TEST_CASE` | Input Phrase | Expected Output | Guard |
| --- | --- | --- | --- | --- | --- |
| `1e22cceb-c5e4-4562-9afe-aef07ad1eaf4` | `"basic"` | `basic` | `"Portable Network Graphics"` | `"PNG"` | Unconditional |
| `79ae3889-a5c0-4b01-baf0-232d31180c08` | `"lowercase words"` | `lowercase_words` | `"Ruby on Rails"` | `"ROR"` | `EXERCISM_RUN_ALL_TESTS` |
| `ec7000a7-3931-4a17-890e-33ca2073a548` | `"punctuation"` | `punctuation` | `"First In, First Out"` | `"FIFO"` | `EXERCISM_RUN_ALL_TESTS` |
| `32dd261c-0c92-469a-9c5c-b192e94a63b0` | `"all caps word"` | `all_caps_word` | `"GNU Image Manipulation Program"` | `"GIMP"` | `EXERCISM_RUN_ALL_TESTS` |
| `ae2ac9fa-a606-4d05-8244-3bcc4659c1d4` | `"punctuation without whitespace"` | `punctuation_without_whitespace` | `"Complementary metal-oxide semiconductor"` | `"CMOS"` | `EXERCISM_RUN_ALL_TESTS` |
| `0e4b1e7c-1a6d-48fb-81a7-bf65eb9e69f9` | `"very long abbreviation"` | `very_long_abbreviation` | `"Rolling On The Floor Laughing So Hard That My Dogs Came Over And Licked Me"` | `"ROTFLSHTMDCOALM"` | `EXERCISM_RUN_ALL_TESTS` |
| `6a078f49-c68d-4b7b-89af-33a1a98c28cc` | `"consecutive delimiters"` | `consecutive_delimiters` | `"Something - I made up from thin air"` | `"SIMUFTA"` | `EXERCISM_RUN_ALL_TESTS` |
| `5118b4b1-4572-434c-8d57-5b762e57973e` | `"apostrophes"` | `apostrophes` | `"Halley's Comet"` | `"HC"` | `EXERCISM_RUN_ALL_TESTS` |
| `adc12eab-ec2d-414f-b48c-66a4fc06cdef` | `"underscore emphasis"` | `underscore_emphasis` | `"The Road _Not_ Taken"` | `"TRNT"` | `EXERCISM_RUN_ALL_TESTS` |

### Anchor Cases
- **`basic`** (`1e22cceb-c5e4-4562-9afe-aef07ad1eaf4`): Compiled unconditionally so learners can run the first test immediately; tests standard capitalized words (`"Portable Network Graphics"` → `"PNG"`).
- **`lowercase_words`** (`79ae3889-a5c0-4b01-baf0-232d31180c08`): Verifies lowercase words are uppercased in the acronym (`"Ruby on Rails"` → `"ROR"`).
- **`punctuation`** (`ec7000a7-3931-4a17-890e-33ca2073a548`): Verifies comma punctuation is ignored as a word character while preserving word boundaries (`"First In, First Out"` → `"FIFO"`).
