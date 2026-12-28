// Short DIB and OS/2 2.x BMP expansion for JPEGsnoop.
// BGR traversal adapted from matedwq/Classic-Photo-Viewer-UI src/bmp.cpp
// d9b94a5743e81dd2880972b34c77945a0919f4ddc10cf23a8c25751b2654c06a (MIT, see LICENSE).
#pragma once

#include "IndexedBmp.h"
#include "upstream/tiff_fax.hpp"
#include <stdexcept>

namespace jpegsnoop::codecs::detail {

struct Os2Bmp {
    std::span<const std::uint8_t> palette, data;
    unsigned depth{};

    // Group 3 allows the number of rows to delimit a TIFF strip. For a
    // standalone OS/2 Huffman stream also require the six-EOL RTC marker.
    // Only zero bits up to the next byte boundary may follow it.
    bool hasRtc() const noexcept {
        if (data.size() < 9 || !data.back()) return false;
        std::size_t end = data.size() * 8;
        const auto bit = [&](std::size_t i) { return (data[i / 8] >> (7 - i % 8)) & 1u; };
        while (!bit(end - 1)) --end;
        if (end < 72) return false;
        for (unsigned i = 0; i < 72; ++i)
            if (bit(--end) != unsigned(i % 12 == 0)) return false;
        return true;
    }

    bool decode(std::uint32_t width, std::uint32_t height, std::span<std::uint8_t> out) const {
        if (!width || !height || width > out.size() / height / 4) return false;
        if (depth == 1) {
            if (palette.size() != 8 || !hasRtc()) return false;
            try {
                // MSB first, 1-D runs, no row alignment. Preserve the actual
                // two palette entries even when they are not white and black.
                const auto rows = cpv::decode_tiff_fax(data, width, height, 3, 0, 1);
                return IndexedBmp{palette, rows, 1, 4, false}.unpack<1, false>(width, height, out);
            } catch (const std::runtime_error&) {
                return false;
            }
        }
        if ((depth != 24 && depth != 32) || !palette.empty()) return false;
        const auto step = depth / 8;
        const auto stride = ((std::uint64_t(width) * step + 3) / 4) * 4;
        if (stride > data.size() / height) return false;
        auto* dst = out.data();
        for (auto y = height; y != 0; --y) {
            const auto* src = data.data() + static_cast<std::size_t>(stride * (y - 1));
            for (std::uint32_t x = 0; x < width; ++x, src += step, dst += 4) {
                dst[0] = src[0]; dst[1] = src[1]; dst[2] = src[2]; dst[3] = 255;
            }
        }
        return true;
    }
};

} // namespace jpegsnoop::codecs::detail
