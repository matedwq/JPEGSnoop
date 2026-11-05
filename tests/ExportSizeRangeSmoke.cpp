#include "../source/ExportSizeRange.h"
#include <cassert>
#include <cstdint>
#include <limits>

int main()
{
    using namespace modernexport;
    assert(ValidUnit(Bytes) && ValidUnit(KiB) && ValidUnit(MiB) && ValidUnit(GiB));
    assert(!ValidUnit(4));
    assert(ToBytes(2048, Bytes) == 2048);
    assert(ToBytes(2, KiB) == 2048);
    assert(ToBytes(200, MiB) == 209715200ULL);
    assert(ToBytes(1, GiB) == 1073741824ULL);
    assert(ToBytes(std::numeric_limits<unsigned>::max(), GiB) ==
        (static_cast<std::uint64_t>(std::numeric_limits<unsigned>::max()) << 30));
    assert(!OutsideRange(2048, 2048, 209715200));
    assert(OutsideRange(2047, 2048, 209715200));
    assert(!OutsideRange(209715200, 2048, 209715200));
    assert(OutsideRange(209715201, 2048, 209715200));
    assert(!OutsideRange(123, 0, 0));
    assert(!BelowMinimumAfterAppend(2047, 1, 2048));
    assert(BelowMinimumAfterAppend(2046, 1, 2048));
    assert(!BelowMinimumAfterAppend(2048, 0, 2048));
    return 0;
}
