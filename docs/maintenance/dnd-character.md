# Maintenance Guide: `dnd-character`

## Mutation-Driven Regression Analysis (R20-T043)

### Target Function

`dnd_character::modifier(int score)` in `exercises/practice/dnd-character/.meta/example.cpp`:

```cpp
int modifier(int score) {
    return std::floor((static_cast<double>(score) - 10) / 2);
}
```

### Documented Mutant

Replacing floating-point division + `std::floor` with C++ integer division:

```cpp
int modifier(int score) {
    return (score - 10) / 2;
}
```

This models the common C++ mistake of assuming integer `/` rounds toward $-\infty$ rather than truncating toward `0`.

### Rejecting Test Case & Smallest Input

- **Smallest rejecting input**: `score = 3` (minimum valid ability score from rolling four 6-sided dice and summing the largest three: `1 + 1 + 1 = 3`).
- **Rejecting test case**: `ability modifier for score 3 is -4`
- **Test UUID**: `1e9ae1dc-35bd-43ba-aa08-e4b94c20fa37`
- **Expected behavior**: `dnd_character::modifier(3) == -4`
- **Mutant actual behavior**: `dnd_character::modifier(3) == -3` (`-7 / 2` truncates toward zero)

Comparison across the three named cases:

| Case Name | UUID | Input (`score`) | Expected (`std::floor`) | Mutant (`(score - 10) / 2`) | Result |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `ability modifier for score 3 is -4` | `1e9ae1dc-35bd-43ba-aa08-e4b94c20fa37` | `3` | `-4` | `-3` | **FAIL (rejects mutant)** |
| `ability modifier for score 4 is -3` | `cc9bb24e-56b8-4e9e-989d-a0d1a29ebb9c` | `4` | `-3` | `-3` | PASS |
| `ability modifier for score 5 is -3` | `5b519fcd-6946-41ee-91fe-34b4f9808326` | `5` | `-3` | `-2` | **FAIL (rejects mutant)** |

## Automated Verification

```sh
python3 work/R20-T043/check.py
```
