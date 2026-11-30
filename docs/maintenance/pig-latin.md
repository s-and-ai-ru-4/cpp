# Maintenance Guide: `pig-latin`

## Test Generation and Source-of-Truth Route

The `exercism/cpp` track does **not** use a per-exercise Jinja template or code generator to produce C++ test files. Instead, the route from canonical problem specifications to the C++ test suite is split between a synced metadata file and a hand-maintained test file:

| File | Maintenance Model | Role |
| :--- | :--- | :--- |
| `exercises/practice/pig-latin/.meta/tests.toml` | Auto-generated / synced via `configlet sync` | Canonical test UUIDs and descriptions from `exercism/problem-specifications`. |
| `exercises/practice/pig-latin/.meta/config.json` | Maintained by hand (validated by `configlet lint`) | Maps `solution`, `test`, and `example` file paths. |
| `exercises/practice/pig-latin/pig_latin_test.cpp` | Maintained by hand | Catch2 `TEST_CASE` definitions tagged with `[<uuid>]` matching `.meta/tests.toml`. |
| `exercises/practice/pig-latin/.meta/example.h`, `.meta/example.cpp` | Maintained by hand | Reference solution used by CI and isolated verification checks. |
| `exercises/practice/pig-latin/pig_latin.h`, `pig_latin.cpp` | Maintained by hand (unsolved learner stub) | Starter files for learners; must remain unsolved in the repository. |

## Reproducing the Test Suite and Metadata Sync

### 1. Syncing `.meta/tests.toml` (when updating canonical specs)

```sh
./bin/fetch-configlet
./bin/configlet sync --exercise pig-latin --yes
```

### 2. Building and Running the Tests in an Isolated Copy

Copy `exercises/practice/pig-latin` (including dotfiles) to a temporary directory, substitute `.meta/example.h` and `.meta/example.cpp` into `pig_latin.h` and `pig_latin.cpp`, and run:

```sh
cmake -S . -B build -DEXERCISM_RUN_ALL_TESTS=ON
cmake --build build
./build/pig-latin
```

To run only the three anchor cases:

```sh
./build/pig-latin "word beginning with a" "word beginning with e" "word beginning with i"
```

### 3. Automated Course Check

```sh
python3 tools/course_checks/r20-t042.py
python3 work/R20-T042/check.py
```

## Case-to-Output Mapping

All 23 UUIDs in `exercises/practice/pig-latin/.meta/tests.toml` are enabled (none have `include = false`) and map 1-to-1 to `TEST_CASE` blocks in `exercises/practice/pig-latin/pig_latin_test.cpp`.

### Anchor Cases

| Case Name (`pig_latin_test.cpp`) | UUID (`.meta/tests.toml`) | Input (`pig_latin::translate(...)`) | Expected Output |
| :--- | :--- | :--- | :--- |
| `word beginning with a` | `11567f84-e8c6-4918-aedb-435f0b73db57` | `"apple"` | `"appleay"` |
| `word beginning with e` | `f623f581-bc59-4f45-9032-90c3ca9d2d90` | `"ear"` | `"earay"` |
| `word beginning with i` | `7dcb08b3-23a6-4e8a-b9aa-d4e859450d58` | `"igloo"` | `"iglooay"` |

### Additional Enabled Cases (20 more, 23 total)

- `word beginning with o` (`0e5c3bff-266d-41c8-909f-364e4d16e09c`): `"object"` -> `"objectay"`
- `word beginning with u` (`614ba363-ca3c-4e96-ab09-c7320799723c`): `"under"` -> `"underay"`
- `word beginning with a vowel and followed by a qu` (`bf2538c6-69eb-4fa7-a494-5a3fec911326`): `"equal"` -> `"equalay"`
- `word beginning with p` (`e5be8a01-2d8a-45eb-abb4-3fcc9582a303`): `"pig"` -> `"igpay"`
- `word beginning with k` (`d36d1e13-a7ed-464d-a282-8820cb2261ce`): `"koala"` -> `"oalakay"`
- `word beginning with x` (`d838b56f-0a89-4c90-b326-f16ff4e1dddc`): `"xenon"` -> `"enonxay"`
- `word beginning with q without a following u` (`bce94a7a-a94e-4e2b-80f4-b2bb02e40f71`): `"qat"` -> `"atqay"`
- `word beginning with ch` (`c01e049a-e3e2-451c-bf8e-e2abb7e438b8`): `"chair"` -> `"airchay"`
- `word beginning with qu` (`9ba1669e-c43f-4b93-837a-cfc731fd1425`): `"queen"` -> `"eenquay"`
- `word beginning with qu and a preceding consonant` (`92e82277-d5e4-43d7-8dd3-3a3b316c41f7`): `"square"` -> `"aresquay"`
- `word beginning with th` (`79ae4248-3499-4d5b-af46-5cb05fa073ac`): `"therapy"` -> `"erapythay"`
- `word beginning with thr` (`e0b3ae65-f508-4de3-8999-19c2f8e243e1`): `"thrush"` -> `"ushthray"`
- `word beginning with sch` (`20bc19f9-5a35-4341-9d69-1627d6ee6b43`): `"school"` -> `"oolschay"`
- `word beginning with yt` (`54b796cb-613d-4509-8c82-8fbf8fc0af9e`): `"yttria"` -> `"yttriaay"`
- `word beginning with xr` (`8c37c5e1-872e-4630-ba6e-d20a959b67f6`): `"xray"` -> `"xrayay"`
- `y is treated like a consonant at the beginning of a word` (`a4a36d33-96f3-422c-a233-d4021460ff00`): `"yellow"` -> `"ellowyay"`
- `y is treated like a vowel at the end of a consonant cluster` (`adc90017-1a12-4100-b595-e346105042c7`): `"rhythm"` -> `"ythmrhay"`
- `first_letter_and_ay_are_moved_to_the_end_of_words_that_start_with_consonants_->_word_beginning_with_consonant_and_vowel_containing_qu` (`e59dbbe8-ccee-4619-a8e9-ce017489bfc0`): `"liquid"` -> `"iquidlay"`
- `y as second letter in two letter word` (`29b4ca3d-efe5-4a95-9a54-8467f2e5e59a`): `"my"` -> `"ymay"`
- `a whole phrase` (`44616581-5ce3-4a81-82d0-40c7ab13d2cf`): `"quick fast run"` -> `"ickquay astfay unray"`
