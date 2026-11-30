# Hints

## General

- In C++, integer division (`/`) **truncates toward zero**, whereas the exercise requires rounding **down** (toward negative infinity) after subtracting `10` and dividing by `2`.
- When `score < 10` and `score` is odd, `(score - 10) / 2` produces a result that is off by `1`:
  - For example, with `score = 3`, `3 - 10 = -7`. Integer division gives `-7 / 2 == -3`, but rounding down gives `-4`.
  - Similarly, with `score = 5`, `5 - 10 = -5`. Integer division gives `-5 / 2 == -2`, whereas the specification requires `-3`.
- Consider using floating-point division with `std::floor` (from `<cmath>`), or adjusting negative odd numerators before integer division.
