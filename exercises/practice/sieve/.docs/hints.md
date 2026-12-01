# Hints

## General

- Implement `std::vector<int> primes(int n)` in `namespace sieve`.
- For `n < 2`, there are no primes, so return an empty `std::vector<int>{}` immediately.

## Language-Specific Guidance: Integer Ranges (`[2, n]`)

Among `const` references, integer ranges, and manual ownership, the reference `sieve::primes(int n)` uses **integer ranges** (paired with standard container value semantics—taking `int n` by value and returning `std::vector<int>` by value, with no `const` reference parameters or raw ownership). Specifically, it generates the inclusive candidate range `[2, n]` via [`std::iota`][iota] starting at `2` over `n - 1` elements.

### Standalone Micro-Example: Building `[2, limit]`

```cpp
#include <cstddef>
#include <iostream>
#include <numeric>
#include <vector>

int main() {
    const int limit = 10;
    std::vector<int> range(limit >= 2 ? static_cast<std::size_t>(limit - 1) : 0);
    std::iota(range.begin(), range.end(), 2);
    for (std::size_t i = 0; i < range.size(); ++i) {
        std::cout << (i ? " " : "") << range[i];
    }
    std::cout << '\n';
}
```

Expected output:

```text
2 3 4 5 6 7 8 9 10
```

### Contrasting Pitfall: Sizing the Range by `limit` Instead of `limit - 1`

Because the range starts at `2` (not `1`) and is **inclusive** of `limit`, `[2, limit]` contains `limit - 1` integers. Allocating `limit` elements before calling `std::iota(..., 2)` shifts the upper bound to `limit + 1` (and passing `limit - 1` without a `limit >= 2` guard underflows `std::size_t` when `limit <= 0`):

```cpp
#include <cstddef>
#include <iostream>
#include <numeric>
#include <vector>

int main() {
    const int limit = 10;
    std::vector<int> range(static_cast<std::size_t>(limit));  // Pitfall: 10 items from 2 reaches 11
    std::iota(range.begin(), range.end(), 2);
    for (std::size_t i = 0; i < range.size(); ++i) {
        std::cout << (i ? " " : "") << range[i];
    }
    std::cout << '\n';
}
```

Expected output:

```text
2 3 4 5 6 7 8 9 10 11
```

For `find_primes_up_to_10` (`sieve::primes(10)`), that off-by-one range lets `11` enter the candidate pool and be emitted as a prime even though `11 > 10`. Conversely, stopping at `< limit` drops `13` in `limit_is_prime` (`sieve::primes(13)`).

- Reference: [`std::iota`][iota] and [`std::vector`][vector].

[iota]: https://en.cppreference.com/w/cpp/algorithm/iota
[vector]: https://en.cppreference.com/w/cpp/container/vector
