// Portable byte-level regression of the production legacy JPEG cache copier.
#include "LegacyExportSpan.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

int main()
{
    std::mt19937_64 random(0x4A504547534E4F4FULL);
    const std::size_t windowCapacity = 128 * 1024;
    std::vector<unsigned char> original(windowCapacity + 4096);
    std::vector<unsigned char> output(windowCapacity + 4096);
    for (auto& byte : original)
        byte = static_cast<unsigned char>(random());

    // Exhaustively exercise cache-start, cache-end, clipped requests,
    // empty reads and offsets outside the current file window.
    for (unsigned test = 0; test < 150000; ++test) {
        const std::size_t begin = static_cast<std::size_t>(random() % 4096);
        const std::size_t length = static_cast<std::size_t>(random() % (windowCapacity + 1));
        const std::size_t position = static_cast<std::size_t>(random() % (windowCapacity + 8192));
        const std::size_t request = static_cast<std::size_t>(random() % 2048);
        std::fill(output.begin(), output.end(), 0xA5);

        const std::size_t expected = request == 0 || position < begin ||
            position - begin >= length ? 0 :
            std::min(request, length - (position - begin));
        const std::size_t got = modernjpeg::CopyLegacyCacheSpan(
            original.data(), begin, length, position, output.data(), request);
        if (got != expected) {
            std::fprintf(stderr, "Span length differs on case %u: got %zu, expected %zu\n",
                test, got, expected);
            return 1;
        }
        for (std::size_t i = 0; i < got; ++i) {
            if (output[i] != original[position - begin + i]) {
                std::fprintf(stderr, "Copied byte differs on case %u, offset %zu\n", test, i);
                return 2;
            }
        }
        if (output[got] != 0xA5) {
            std::fprintf(stderr, "Overwrote bytes after span on case %u\n", test);
            return 3;
        }
    }
    // A missing/empty window must leave caller output untouched.
    if (modernjpeg::CopyLegacyCacheSpan(nullptr, 0, 0, 0,
        output.data(), 128) != 0 ||
        modernjpeg::CopyLegacyCacheSpan(original.data(), 0, 0, 0,
            output.data(), 128) != 0 ||
        modernjpeg::CopyLegacyCacheSpan(original.data(), 0, 1, 0,
            output.data(), 0) != 0) {
        return 4;
    }
    std::puts("PASS: 150000 legacy JPEG cache-copy boundary and byte parity cases.");
    return 0;
}
