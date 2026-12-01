# Binary Search Tree cost analysis

## Input sizes

All input sequences are taken directly from enabled exercise test cases.

| Case | Input sequence | Nodes | Expected in-order output |
|---|---|---:|---|
| one_node | 4 | 1 | 4 |
| two_nodes | 4, 2 | 2 | 2, 4 |
| six_nodes | 2, 1, 3, 6, 7, 5 | 6 | 1, 2, 3, 5, 6, 7 |

## Algorithm operation counts

The reference insertion compares each new value with a node's value.
Smaller or equal values descend left; greater values descend right.
The comparison counts are measured using a counted value type.

| Nodes | Comparisons |
|---:|---:|
| 1 | 0 |
| 2 | 1 |
| 6 | 7 |

Insertion follows one path from the root to an empty child. Its work
depends on tree height h: O(h) per insertion. A balanced tree has
height O(log n), while a skewed tree can have height O(n).
Building a tree by repeated insertion is O(n log n) when balanced
and O(n^2) in the worst case.

## Timing method

Five repetitions were measured for each unchanged input. Correctness
was asserted before timing. The reported median covers tree construction
and insertion only. Compilation and process startup are outside the
timed region. Timing values are machine-dependent; comparison counts
describe algorithm work more directly.
