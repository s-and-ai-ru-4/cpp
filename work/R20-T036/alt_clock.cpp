#include <iomanip>
#include <sstream>

#include "clock.h"

namespace date_independent {
namespace {

constexpr int kMinutesPerHour = 60;
constexpr int kMinutesPerDay = 24 * kMinutesPerHour;

}  // namespace

int clock::normalize(int total_minutes) {
    const int wrapped = total_minutes % kMinutesPerDay;
    return wrapped < 0 ? wrapped + kMinutesPerDay : wrapped;
}

clock::clock(int total_minutes)
    : minutes_since_midnight_(normalize(total_minutes)) {}

clock clock::at(int hour, int minute) {
    const long long total =
        static_cast<long long>(hour) * kMinutesPerHour + minute;
    return clock(static_cast<int>(total % kMinutesPerDay));
}

clock& clock::plus(int minutes) {
    minutes_since_midnight_ = normalize(minutes_since_midnight_ + minutes);
    return *this;
}

clock& clock::minus(int minutes) {
    minutes_since_midnight_ = normalize(minutes_since_midnight_ - minutes);
    return *this;
}

clock::operator std::string() const {
    const int hour = minutes_since_midnight_ / kMinutesPerHour;
    const int minute = minutes_since_midnight_ % kMinutesPerHour;
    std::ostringstream out;
    out << std::setw(2) << std::setfill('0') << hour << ':' << std::setw(2)
        << std::setfill('0') << minute;
    return out.str();
}

bool clock::operator==(const clock& rhs) const {
    return minutes_since_midnight_ == rhs.minutes_since_midnight_;
}

}  // namespace date_independent
