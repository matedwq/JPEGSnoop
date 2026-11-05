// Exhaustive and randomized byte-exact comparison for the legacy JPEG
// two-byte cache helper; build with MSVC or a portable C++17 compiler.
#include "LegacyScanFast.h"
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <random>
#include <vector>

int main()
{
    std::mt19937 rng(0x1859A);
    std::size_t checked = 0;
    for (unsigned scenario = 0; scenario < 12000; ++scenario) {
        const std::size_t fileSize = scenario < 256 ? scenario : (rng() % 200);
        std::vector<unsigned char> input(fileSize);
        for (auto& byte : input) byte = static_cast<unsigned char>(rng());
        if (fileSize >= 2 && scenario % 7 == 0) {
            const std::size_t pos = rng() % (fileSize - 1);
            input[pos] = 0xFF;
            input[pos + 1] = scenario % 2 ? 0xD8 : 0xFF;
        }
        const std::size_t start = fileSize ? rng() % (fileSize + 1) : 0;
        const std::size_t length = fileSize > start ?
            std::min<std::size_t>(fileSize - start, rng() % 80) : 0;
        const unsigned char* cache = input.empty() ? nullptr : input.data() + start;
        for (std::size_t pos = 0; pos <= fileSize + 2; ++pos) {
            unsigned fast = 0xABCD;
            const bool available = modernjpeg::ReadCachedBE16(
                cache, start, length, pos, fast);
            const bool expected = pos >= start && length >= 2 &&
                pos - start <= length - 2;
            if (available != expected) return 1;
            if (available) {
                const unsigned original =
                    (static_cast<unsigned>(input[pos]) << 8) | input[pos + 1];
                if (fast != original) return 2;
                // Marker prefix decision and code must match the two Buf() reads.
                if (((fast >> 8) == 0xFF) != (input[pos] == 0xFF)) return 3;
                if ((fast & 0xFF) != input[pos + 1]) return 4;
            } else if (fast != 0xABCD) return 5;
            ++checked;
        }
    }
    unsigned value = 9;
    const unsigned char bytes[] = {0xFF, 0xD8, 0xFF};
    if (modernjpeg::ReadCachedBE16(bytes, 3, 3, 5, value) || value != 9)
        return 6; // Cross-window must use the original refilling Buf() path.
    if (!modernjpeg::ReadCachedBE16(bytes, 3, 3, 3, value) || value != 0xFFD8)
        return 7;
    std::cout << "Legacy cached marker parity: " << checked << " cases PASS\n";
    return 0;
}
