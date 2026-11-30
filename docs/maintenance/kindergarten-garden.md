# Kindergarten Garden Exercise Maintenance

This page documents the `kindergarten_garden::plants` contract, mutant-rejection verification, and test reproduction commands for `exercises/practice/kindergarten-garden`.

## Contract Summary

`kindergarten_garden::plants(std::string_view diagram, std::string_view student)` returns `std::array<Plants, 4>`:

- Students are ordered alphabetically (`Alice` = 0, `Bob` = 1, ..., `Larry` = 11).
- Each student owns **2 adjacent cups per row** (stride `2 * (student[0] - 'A')`), across **2 rows** separated by `'\n'`.
- The returned array lists the student's 2 cups from row 1 (nearest the window) followed by their 2 cups from row 2, mapped by character: `'G'` (`grass`), `'C'` (`clover`), `'R'` (`radishes`), `'V'` (`violets`).

## Anchor Cases

| `tests.toml` UUID | `TEST_CASE` | Input (`diagram`, `student`) | Expected Output |
| --- | --- | --- | --- |
| `1fc316ed-17ab-4fba-88ef-3ae78296b692` | `garden with single student` | `"RC\nGG"`, `"Alice"` | `{radishes, clover, grass, grass}` |
| `acd19dc1-2200-4317-bc2a-08f021276b40` | `different garden with single student` | `"VC\nRC"`, `"Alice"` | `{violets, clover, radishes, clover}` |
| `c376fcc8-349c-446c-94b0-903947315757` | `garden with two students` | `"VVCG\nVVRC"`, `"Bob"` | `{clover, grass, radishes, clover}` |

## Deliberate Mutant & Rejecting Case

- **Mutant (in temporary copy only)**: Change the student cup offset in `plants` from `2 * (student.at(0) - 'A')` to `(student.at(0) - 'A')` (stride `1` instead of `2`).
- **Why single-student cases pass**: For `"Alice"`, `'A' - 'A' == 0`, so both `2 * 0` and `1 * 0` index column `0`. Both `garden with single student` and `different garden with single student` pass under the mutant.
- **Existing rejecting case**: `garden with two students` (`"VVCG\nVVRC"`, `"Bob"`) rejects the mutant:
  - **Original**: `{clover, grass, radishes, clover}` (columns 2–3: `"CG"` and `"RC"`).
  - **Mutant**: `{violets, clover, violets, radishes}` (columns 1–2: `"VC"` and `"VR"`).
- **Smallest diagnostic input**: A 2-student garden (4 cups per row) is the smallest valid input that distinguishes stride `1` from stride `2`. For example, `plants("GGCC\nGGGG", "Bob")` expects `{clover, clover, grass, grass}`, whereas a stride-1 implementation returns `{grass, clover, grass, grass}`.

## Learner Hint

Each student's offset in a row is `2 * student_index` (two cups per student per row), not `1 * student_index`. To check your indexing on a minimal 2-student diagram, test `plants("GGCC\nGGGG", "Bob")`: Bob's cups are at columns 2 and 3 of each row, so the result must be `{clover, clover, grass, grass}`.

## Reproducing the Tests

In a temporary copy of `exercises/practice/kindergarten-garden` (including dotfiles) with `.meta/example.h` → `kindergarten_garden.h` and `.meta/example.cpp` → `kindergarten_garden.cpp`:

```sh
cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON
cmake --build build
./build/kindergarten-garden
```

- **Generated test executable**: `build/kindergarten-garden`
- **Automated check**:
  ```sh
  python3 tools/course_checks/r20-t053.py
  python3 work/R20-T053/check.py
  ```
