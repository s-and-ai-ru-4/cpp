# Hints

## Walkthrough: from seconds to years

Every test builds a `space_age::space_age` object from a whole number of seconds and then asks it one or two questions. The specification fixes how those questions are answered:

- One Earth year is 31,557,600 seconds.
- Another planet's year is the Earth year multiplied by its orbital period, so Mercury's year is 0.2408467 Earth years long.

The table follows the tests `age_in_seconds`, `age_in_earth_years` and `age_in_mercury_years` from the input to the required result. The tests accept a result that is within 0.005 of the expected value.

| Test | Input (seconds) | Call | Working | Required result |
|---|---|---|---|---|
| `age_in_seconds` | 1,000,000 | `seconds()` | returned unchanged | 1,000,000 |
| `age_in_earth_years` | 1,000,000,000 | `on_earth()` | 1,000,000,000 / 31,557,600 = 31.688 | 31.69 |
| `age_in_mercury_years` | 2,134,835,688 | `on_earth()` | 2,134,835,688 / 31,557,600 = 67.649 | 67.65 |
| `age_in_mercury_years` | 2,134,835,688 | `on_mercury()` | 67.649 / 0.2408467 = 280.879 | 280.88 |

The `age_in_mercury_years` test asks about the same age twice, once in Earth years and once in Mercury years, so both answers come from the same stored seconds.

## The C++ representation

- **Seconds are a whole number, and a big one.** The three tests above fit in a typical 32-bit `int`, but `age_in_mercury_years` is only 12,647,959 short of that limit (2,147,483,647). Later tests use 3,000,000,000 and 8,210,123,456, which do not fit, so store the seconds in a 64-bit integer type such as `long long`.
- **Years are fractions.** The tests compare `on_earth()` and `on_mercury()` with values such as 31.69, so those functions return a floating-point value (`double`). Dividing two integers in C++ throws the fraction away: 1,000,000,000 / 31,557,600 is 31 with integer division, not 31.688, so at least one side of each division has to be floating point.
- **The test objects are `const`.** Every test declares `const space_age::space_age age(...)`, so `seconds()`, `on_earth()` and `on_mercury()` have to be `const` member functions.

## What the exercise leaves unspecified

The instructions and the tests say nothing about the following, so the exercise requires nothing for them:

- **Unusual ages.** Negative, fractional or extremely large numbers of seconds. Every test uses a positive whole number of seconds.
- **Rounding.** The 31.69 in the instructions is an illustration. The tests allow a difference of 0.005, and nothing requires the result to be rounded.
- **Errors.** No input has to raise an exception or return an error value, and no test checks for one.
- **Order of calls.** The Mercury test happens to ask for `on_earth()` before `on_mercury()`, but each answer depends only on the stored seconds, so no order is required.