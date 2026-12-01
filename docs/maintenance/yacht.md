# Yacht Reference Complexity Study (`simple_scores`)

## Target Function & Domain Bound

- **Target:** `yacht::simple_scores(const std::array<int, 5>& dice, int target)` in `exercises/practice/yacht/.meta/example.cpp`
- **Supported input sizes:** Fixed domain of **5 dice** (`std::array<int, 5>`), with each die in `[1, 6]` and `target` in `[1, 6]` (dispatched for categories `"ones"` through `"sixes"` in `yacht::score`).
- **Algorithm:** `std::accumulate` makes a single sequential pass over `dice.begin()` to `dice.end()`, adding `i` when `i == target`.

Because `N = 5` is fixed at compile time by both the Yacht rules and `std::array<int, 5>`, there is no variable-length scaling inside the domain: time complexity is $O(N)$ in the die count $N = 5$, which is **constant-bounded ($O(1)$)** with **0 heap allocations** ($O(1)$ auxiliary space).

## Operation Count & Median Timing Table

Instead of inventing an out-of-domain large-$N$ benchmark, `work/R20-T035/check.py` verifies correctness first and then instruments and measures three valid 5-dice domain inputs spanning `0`, `3`, and `5` matching dice (5 repetitions per input, `-O2`, 10,000 inner-loop calls per repetition):

| Case (5 dice, `N = 5`) | `target` | Expected / Actual | Iterations | `i == target` Comparisons | Additions (`acc + i`) | Non-match Branches | Heap Allocations | Median (`ns/call`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `{4, 3, 6, 5, 5}` (`0_matches`) | `1` | `0` / `0` | 5 | 5 | 0 | 5 | 0 | `3.812` |
| `{1, 1, 1, 3, 5}` (`3_matches`) | `1` | `3` / `3` | 5 | 5 | 3 | 2 | 0 | `2.604` |
| `{3, 3, 3, 3, 3}` (`5_matches`) | `3` | `15` / `15` | 5 | 5 | 5 | 0 | 0 | `2.596` |

*Note on measurement scope:* The timings above measure only the in-process `simple_scores` call loop (`std::chrono::steady_clock`), excluding CMake configuration, C++ compilation, and OS process-startup time.

## Limit of the Conclusion

- **Fixed-size domain:** Because `std::array<int, 5>` enforces `N = 5`, these measurements do not characterize asymptotic growth for `N > 5`. If the function were generalized to a dynamic container (such as `std::vector<int>`), `std::accumulate` would scale linearly as $O(N)$ time and $O(1)$ auxiliary space.
- **No speedup claim:** The ~1.2 ns difference between `0_matches` and `3_matches`/`5_matches` reflects microarchitectural branch/loop effects on a ~2.6–3.8 ns call rather than an algorithmic improvement; all inputs execute the same fixed 5-element pass.
- **Reproducibility:** Run `python3 work/R20-T035/check.py` from the repository root (`results.json` records all 29 Catch2 cases, operation counts, repetitions, and tool versions).
