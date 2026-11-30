# Hints

## General

- The C++ interface is `int chicken_coop::positions_to_quantity(int display_value)`. The input `display_value` is a signed `int` representing the decimal number shown on the coop display, and the return value is an `int` equal to the number of `1` bits in its binary representation.
- Do **not** use standard library bit-counting helpers (such as `std::popcount`); count the set bits directly using division/modulo or bitwise operations.
- No extra ordering or exception-throwing requirement is imposed by the specification: the function simply returns the `1`-bit count as an `int`.

## Case Walkthrough & Decision Table

| Test Case | Input (`display_value`) | Binary Representation | Expected Output | Why It Follows from the Spec |
| :--- | :---: | :--- | :---: | :--- |
| `0 eggs` | `0` | `0` | `0` | Zero has no `1` bits, so the egg count is `0`. |
| `1 egg` | `16` | `10000` | `1` | $16 = 2^4$ has a single `1` bit at position 4 (0-indexed), so the count is `1`. |
| `4 eggs` | `89` | `1011001` | `4` | $89 = 64 + 16 + 8 + 1$ has four `1` bits (`1011001`), so the count is `4`. |

## Unspecified Behavior

- The exercise specification and canonical test suite cover non-negative coop display values (`0` and positive integers fitting in `int`, up to `2000000000` in the test suite).
- Behavior for negative `int` inputs (where two's-complement sign bits or arithmetic right-shift / signed `% 2` semantics differ from unsigned bit counting) is **left unspecified** by the exercise; no exception or coercion rule is required.
