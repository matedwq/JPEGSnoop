// Shared, overflow-safe binary size units and export-size boundaries.
// Zero maximum = unlimited; zero minimum = no lower limit.
#pragma once

#include <cstdint>

namespace modernexport {

enum SizeUnit { Bytes = 0, KiB = 1, MiB = 2, GiB = 3 };

inline bool ValidUnit(unsigned unit) { return unit <= GiB; }

inline std::uint64_t ToBytes(unsigned amount, unsigned unit)
{
    return ValidUnit(unit) ? static_cast<std::uint64_t>(amount) << (10 * unit) : 0;
}

inline bool BelowMinimum(std::uint64_t size, std::uint64_t minimum)
{
    return minimum != 0 && size < minimum;
}

inline bool AboveMaximum(std::uint64_t size, std::uint64_t maximum)
{
    return maximum != 0 && size > maximum;
}

inline bool OutsideRange(std::uint64_t size, std::uint64_t minimum,
    std::uint64_t maximum)
{
    return BelowMinimum(size, minimum) || AboveMaximum(size, maximum);
}

inline bool BelowMinimumAfterAppend(std::uint64_t original,
    std::uint64_t added, std::uint64_t minimum)
{
    return minimum != 0 && original < minimum && added < minimum - original;
}

} // namespace modernexport
