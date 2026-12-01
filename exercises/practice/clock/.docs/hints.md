# Hints

## General

- Keep the learner API inside `namespace date_independent` with `clock::at(int hour, int minute = 0)`, `plus(int minutes)`, `minus(int minutes)`, `operator std::string() const`, `operator==`, and `operator!=`.
- Canonicalize negative and overflow values immediately on construction and after adding or subtracting minutes so equality and formatting always observe a normalized 24-hour time.

## Choosing a Data Representation (Approach Selection)

Two common representations satisfy the `clock` contract and agree across `time_tests`, `add_tests`, and `equal_tests`:

1. **Normalized `(hour, minute)` pair (`0..23`, `0..59`)**
   - **How it works:** Store separate `hour` and `minute` fields and run a normalization helper whenever `at`, `plus`, or `minus` updates the time—borrowing from `hour` when `minute < 0`, carrying `minute / 60` into `hour`, and wrapping both into `[0, 24)` and `[0, 60)`.
   - **Trade-off:** Uses two `int` fields (`8` bytes on typical 64-bit targets) and needs separate negative-minute and negative-hour wrap logic, but string formatting reads `hour` and `minute` directly with no extra division and avoids multiplying large `hour` inputs by `60`.

2. **Single `minutes_since_midnight` scalar (`0..1439`)**
   - **How it works:** Fold both `hour` and `minute` into one total minute count modulo `1440` (`24 * 60`), normalizing negative values with `((total % 1440) + 1440) % 1440`.
   - **Trade-off:** Uses one `int` field (`4` bytes), removes separate borrow/carry branches in `plus`, `minus`, and `operator==` (a single integer comparison), and keeps normalization uniform. In exchange, `operator std::string()` must compute `total / 60` and `total % 60` on each formatting call, and callers must watch for signed `int` overflow if `hour * 60 + minute` could exceed `INT_MAX`.

### Worked Example: `clock::at(1, -40)` and `clock::at(23, 59).plus(2)`

- **Input `at(1, -40)`:**
  - `(hour, minute)` approach: `minute = -40 < 0` borrows `1` hour (`hour = 0`, `minute = 20`), formatting `"00:20"`.
  - `minutes_since_midnight` approach: `1 * 60 + (-40) = 20`; `((20 % 1440) + 1440) % 1440 = 20`, yielding `20 / 60 = 0` and `20 % 60 = 20` -> `"00:20"`.
- **Input `at(23, 59).plus(2)`:**
  - `(hour, minute)` approach: `minute = 61` carries `1` into `hour = 24`, then `24 % 24 = 0` and `61 % 60 = 1` -> `"00:01"`.
  - `minutes_since_midnight` approach: `(23 * 60 + 59) + 2 = 1441`; `1441 % 1440 = 1`, yielding `1 / 60 = 0` and `1 % 60 = 1` -> `"00:01"`.

For formatting to `HH:MM`, see [`std::setw`][setw] and [`std::setfill`][setfill].

[setw]: https://en.cppreference.com/w/cpp/io/manip/setw
[setfill]: https://en.cppreference.com/w/cpp/io/manip/setfill
