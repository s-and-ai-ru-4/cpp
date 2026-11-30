# R20-T029 Isolated Runner Note — `exercises/practice/resistor-color`

## How the Runner Works

`work/R20-T029/check.py` resolves `solution`, `test`, and `example` files from `exercises/practice/resistor-color/.meta/config.json`, copies the entire exercise (including dotfiles) into a `tempfile.TemporaryDirectory`, substitutes the reference only inside that temporary copy, builds with `cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON` and `cmake --build build`, and executes the compiled test binary.

## Verified Scenarios

1. **Real reference:** Exits `0`, executes all enabled test cases (including `Black`, `White`, and `Orange`), and cleans up temporary files.
2. **Deliberately failing reference:** Compiles cleanly and returns a non-zero exit code when assertions fail.
3. **Empty test selection:** Detects `0` executed test cases and fails with a non-zero exit status.
4. **Learner file integrity:** SHA-256 hashes of the learner stub and test files are recorded before and after every run and verified identical.

## Reproducing Command

```bash
python3 work/R20-T029/check.py
```
