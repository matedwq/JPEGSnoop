// Bounded legacy EXIF thumbnail entropy traversal. GPL-2.0-or-later.
#pragma once

#include <limits>
#include <type_traits>

namespace modernjpeg {
// Leaves position at the marker prefix, just as the original thumbnail loop.
// Preserve the actual offset type: Windows unsigned and unsigned long remain
// distinct C++ types even though both have 32 bits. End may be another
// unsigned integer type, provided its value fits the position type.
template<class Position, class End, class ReadByte>
bool SkipLegacyThumbnailEntropy(Position& position, End end, ReadByte read)
{
    static_assert(std::is_integral<Position>::value && std::is_unsigned<Position>::value,
        "Thumbnail position must be an unsigned integer");
    static_assert(std::is_integral<End>::value && std::is_unsigned<End>::value,
        "Thumbnail end must be an unsigned integer");
    if (end > (std::numeric_limits<Position>::max)()) return false;
    const Position limit = static_cast<Position>(end);
    while (position < limit) {
        if (limit - position < 2) return false;
        if (read(position) == 0xff) {
            const unsigned next = read(static_cast<Position>(position + 1));
            if (next != 0 && (next < 0xd0 || next > 0xd7)) return true;
            position += 2;
        } else {
            ++position;
        }
    }
    return false;
}
} // namespace modernjpeg
