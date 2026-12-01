#include "roman_numerals.h"

namespace {

struct digit_values {
    char numeral;
    int value;
};

const digit_values roman_numerals[] = {{'M', 1000}, {'D', 500}, {'C', 100},
                                       {'L', 50},   {'X', 10},  {'V', 5},
                                       {'I', 1}};

class converter {
   public:
    converter(int n) : remaining_(n) {}

    std::string convert();

   private:
    void thousands();
    void hundreds();
    void tens();
    void ones();
    void append_decimal_place(int unit_index);
    void append_repeated(int numeral_index);
    void append_subtractive_pair(int numeral_index, int subtrahend_index);

    int remaining_;
    std::string result_;
};

std::string converter::convert() {
    thousands();
    hundreds();
    tens();
    ones();
    return result_;
}

void converter::thousands() { append_decimal_place(0); }

void converter::hundreds() { append_decimal_place(2); }

void converter::tens() { append_decimal_place(4); }

void converter::ones() { result_ += std::string(remaining_, 'I'); }

// Invariant: roman_numerals[] lists descending (10x, 5x, 1x) symbols per
// decimal place starting at unit_index. Emitting 10x, 9x, 5x, then 4x in
// greedy order guarantees remaining_ < roman_numerals[subtrahend_index].value,
// so tens() leaves 0 <= remaining_ <= 3 for ones().
void converter::append_decimal_place(int unit_index) {
    const int half_index = unit_index + 1;
    const int subtrahend_index = unit_index + 2;
    append_repeated(unit_index);
    append_subtractive_pair(unit_index, subtrahend_index);
    append_repeated(half_index);
    append_subtractive_pair(half_index, subtrahend_index);
}

void converter::append_repeated(int numeral_index) {
    while (remaining_ >= roman_numerals[numeral_index].value) {
        result_ += roman_numerals[numeral_index].numeral;
        remaining_ -= roman_numerals[numeral_index].value;
    }
}

void converter::append_subtractive_pair(int numeral_index,
                                        int subtrahend_index) {
    const int subtractive_value =
        roman_numerals[numeral_index].value -
        roman_numerals[subtrahend_index].value;
    if (remaining_ >= subtractive_value) {
        result_ += roman_numerals[subtrahend_index].numeral;
        result_ += roman_numerals[numeral_index].numeral;
        remaining_ -= subtractive_value;
    }
}

}  // namespace

std::string roman_numerals::convert(int n) { return converter(n).convert(); }
