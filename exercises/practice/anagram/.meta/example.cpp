#include <algorithm>
#include <cctype>

#include "anagram.h"

using namespace std;

namespace {

string to_lower_copy(string const& text) {
    string lowered(text);
    for (auto& ch : lowered) {
        ch = static_cast<char>(tolower(static_cast<unsigned char>(ch)));
    }
    return lowered;
}

string make_key(string const& text) {
    string key{to_lower_copy(text)};
    sort(key.begin(), key.end());
    return key;
}

// A candidate is an anagram iff it has the same case-folded letter multiset
// as the subject (sorted key match) and is not the same word case-insensitively.
bool is_anagram_candidate(string const& candidate,
                          string const& lowered_subject,
                          string const& subject_key) {
    if (candidate.length() != subject_key.length()) {
        return false;
    }
    string const lowered_candidate = to_lower_copy(candidate);
    if (lowered_candidate == lowered_subject) {
        return false;
    }
    string candidate_key = lowered_candidate;
    sort(candidate_key.begin(), candidate_key.end());
    return candidate_key == subject_key;
}

}  // namespace

namespace anagram {

anagram::anagram(string const& subject)
    : subject_(subject), key_(make_key(subject)) {}

vector<string> anagram::matches(vector<string> const& candidates) {
    vector<string> result;
    string const lowered_subject = to_lower_copy(subject_);
    for (string const& candidate : candidates) {
        if (is_anagram_candidate(candidate, lowered_subject, key_)) {
            result.push_back(candidate);
        }
    }
    return result;
}

}  // namespace anagram
