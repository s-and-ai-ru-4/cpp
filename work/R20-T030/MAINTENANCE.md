# R20-T030 Contract Guidance & Decision Table — `exercises/practice/spiral-matrix`

## Subtle Contract Cases Decision Table

The `spiral-matrix` specification asks for a square matrix of size `N x N` filled with natural numbers `1` through `N^2` starting at the top-left corner and spiraling clockwise inward.

| Test Case | Input (`size`) | Required Output (`std::vector<std::vector<uint32_t>>`) | Why It Follows from the Specification |
| :--- | :--- | :--- | :--- |
| `empty spiral` | `0` | `{}` (empty outer vector; 0 rows) | A `0 x 0` matrix contains `0^2 = 0` cells, so there are no rows to populate—not `{ {} }` (which would represent 1 empty row). |
| `trivial spiral` | `1` | `{{1}}` (1 row, 1 column) | A `1 x 1` matrix contains `1^2 = 1` cell; the clockwise spiral starts at `(0, 0)` with `1` and terminates immediately without needing to turn. |
| `spiral of size 2` | `2` | `{{1, 2}, {4, 3}}` | First full clockwise cycle: right across top row (`1, 2`), down right column (`3`), left across bottom row (`4`). Verifies clockwise direction and boundary turn logic. |
| General positive `N` (`N >= 3`) | `N` | `N x N` grid with `1..N^2` spiraling clockwise inward | Repeats right -> down -> left -> up while shrinking unvisited bounds until all `N^2` cells are filled. |

## Specified Behavior vs. Out-of-Contract Inputs

- **Specified behavior:** Non-negative integer sizes (`uint32_t` in the C++ signature) `0, 1, 2, ...` produce the exact `N x N` clockwise spiral matrix described above.
- **Outside the exercise contract (unspecified):**
  - Negative integer inputs (not representable in an unsigned `uint32_t` parameter; if a caller passes a negative literal, C++ implicit conversion behavior is outside the exercise contract).
  - Extremely large sizes where `N^2` overflows `uint32_t` or exceeds available memory.
- **No extra rules added:** This guidance imposes **no** additional exception requirement, custom error type, coercion rule, or alternative ordering beyond what the `spiral-matrix` specification and test suite require.

## Reproducing Command

```bash
python3 work/R20-T030/check.py
```
