// Compile and run with MSVC as well as a portable C++14 compiler.
// The unsigned-long reference intentionally matches CjfifDecode::m_nPos;
// equal integer widths on Windows must never hide distinct binding types.
#include "LegacyThumbnailBounds.h"

#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <type_traits>

static_assert(!std::is_same<unsigned, unsigned long>::value,
    "The regression must exercise distinct C++ integer types");

namespace {
template<class Position>
struct ExactOffsetReader {
    Position base, end;
    const unsigned char* bytes;
    unsigned& reads;

    unsigned char operator()(Position at) const {
        assert(at >= base && at < end);
        ++reads;
        return bytes[static_cast<std::size_t>(at - base)];
    }
    // Check the helper passes the original position type to the callback,
    // including its one-byte lookahead. No narrowing callback conversion.
    template<class Other>
    unsigned char operator()(Other) const = delete;
};

template<class Position, class End>
void CheckOffsetTypes()
{
    const Position limit = static_cast<Position>(UINT32_MAX);
    const Position base = static_cast<Position>(limit - 9);
    const End end = static_cast<End>(limit);
    const std::array<unsigned char, 9> bytes = {{1, 0xff, 0, 2, 0xff, 0xd0, 3, 0xff, 0xd9}};
    unsigned reads = 0;
    Position position = base;
    const ExactOffsetReader<Position> reader = {base, limit, bytes.data(), reads};
    assert(modernjpeg::SkipLegacyThumbnailEntropy(position, end, reader));
    assert(position == base + 7 && reads > 0 && reads <= 12);
    assert(position <= static_cast<Position>(UINT32_MAX));

    // The parser keeps its position on the terminating marker, ready for
    // the outer marker parser to consume that exact prefix next.
    const unsigned before = reads;
    assert(modernjpeg::SkipLegacyThumbnailEntropy(position, end, reader));
    assert(position == base + 7 && reads == before + 2);

    reads = 0;
    position = limit;
    assert(!modernjpeg::SkipLegacyThumbnailEntropy(position, end, reader));
    assert(position == limit && reads == 0);

    // A final FF with no following marker code must never read at EOF.
    const std::array<unsigned char, 2> truncated = {{1, 0xff}};
    const Position shortBase = static_cast<Position>(limit - truncated.size());
    const ExactOffsetReader<Position> shortReader = {shortBase, limit, truncated.data(), reads};
    position = shortBase;
    assert(!modernjpeg::SkipLegacyThumbnailEntropy(position, end, shortReader));
    assert(position == limit - 1 && reads == 1);

    reads = 0;
    position = static_cast<Position>(limit - 1);
    assert(!modernjpeg::SkipLegacyThumbnailEntropy(position,
        static_cast<End>(limit - 2), reader));
    assert(position == limit - 1 && reads == 0);
}
} // namespace

int main()
{
    CheckOffsetTypes<unsigned, unsigned>();
    CheckOffsetTypes<unsigned long, unsigned>();
    CheckOffsetTypes<unsigned, unsigned long>();
    CheckOffsetTypes<unsigned long, unsigned long>();

    // Reject an end that cannot be represented by the referenced offset
    // type, rather than narrowing it and wrapping the scanner's boundary.
    unsigned position = 1, reads = 0;
    const std::uint64_t tooWide = static_cast<std::uint64_t>(
        (std::numeric_limits<unsigned>::max)()) + 1;
    assert(!modernjpeg::SkipLegacyThumbnailEntropy(position, tooWide,
        [&](unsigned) { ++reads; return 0xffu; }));
    assert(position == 1 && reads == 0);
    std::printf("Legacy thumbnail offset types: unsigned=%u bits, unsigned long=%u bits; exact callbacks and UINT32_MAX bounds PASS\n",
        static_cast<unsigned>(std::numeric_limits<unsigned>::digits),
        static_cast<unsigned>(std::numeric_limits<unsigned long>::digits));
}
