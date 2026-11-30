# R20-T033 Maintenance Note & Diagnostic Hint — `exercises/practice/isogram`

## Deliberate Mutant & Rejecting Case

- **Mutation applied (in temporary copy only):** In `is_isogram`, replaced the duplicate-letter rejection (`return false;`) with `return true;` so repeated alphabetic characters are no longer rejected.
- **Anchored cases checked:**
  - `empty_string` — still passes against the mutant (`""` has no repeated letters, expected `true`).
  - `isogram_with_only_lower_case_characters` — still passes against the mutant (no repeated letters, expected `true`).
  - `word_with_one_duplicated_character` — **rejects the mutant** (expected `false`, mutant returns `true`).
- **Smallest diagnostic input allowed by the specification:** `"aa"` (two identical alphabetic characters; expected `false`).

## Learner Hint (Contract Explanation)

An **isogram** is a word or phrase in which **no alphabetic letter appears more than once** (ignoring letter case), while **spaces (`' '`) and hyphens (`'-'`) are allowed to repeat**.

- Check each character after normalizing alphabetic letters to a single case (e.g., lowercase).
- Ignore spaces and hyphens when tracking previously seen letters.
- Return `false` as soon as you encounter a letter you have already seen.
- **Quick diagnostic check:** `is_isogram("aa")` must return `false`, whereas `is_isogram("a-a")` must also return `false` and `is_isogram("a- -b")` must return `true`.

## Reproducing Command

```bash
python3 work/R20-T033/check.py
```
