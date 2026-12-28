// Uncompressed BMP palette expansion for JPEGsnoop.
// Adapted from matedwq/Classic-Photo-Viewer-UI src/bmp.cpp (MIT, see LICENSE)
// d9b94a5743e81dd2880972b34c77945a0919f4ddc10cf23a8c25751b2654c06a.
// The validator supplies only the declared palette and complete padded rows.
#pragma once

#include <cstddef>
#include <cstdint>
#include <span>

namespace jpegsnoop::codecs::detail {

struct IndexedBmp {
    std::span<const std::uint8_t> palette, rows;
    unsigned depth{}, entryBytes{};
    bool topDown{};

    // Output is straight BGRA in top-down order. The reserved palette
    // byte, unused low bits of the last byte and row padding are not pixels.
    template<unsigned Bits, bool DwordAligned = true>
    bool unpack(std::uint32_t width, std::uint32_t height, std::span<std::uint8_t> output) const noexcept {
        static_assert(Bits == 1 || Bits == 4 || Bits == 8);
        if (!width || !height || (entryBytes != 3 && entryBytes != 4)) return false;
        const auto colors = palette.size() / entryBytes;
        if (!colors || colors > (1u << Bits) || palette.size() % entryBytes) return false;
        // The CCITT reader returns tightly packed 1-bit scanlines.
        static_assert(DwordAligned || Bits == 1);
        const auto bytes = (std::uint64_t(width) * Bits + 7) / 8;
        const auto stride = DwordAligned ? ((bytes + 3) / 4) * 4 : bytes;
        if (stride > rows.size() / height || width > output.size() / height / 4) return false;
        for (std::uint32_t y = 0; y < height; ++y) {
            const auto line = topDown ? y : height - 1 - y;
            const auto* src = rows.data() + static_cast<std::size_t>(stride * line);
            auto* dst = output.data() + std::size_t(y) * width * 4;
            constexpr unsigned perByte = 8 / Bits;
            for (std::uint32_t x = 0; x < width; ++x, dst += 4) {
                const unsigned shift = (perByte - 1 - x % perByte) * Bits;
                const unsigned index = (src[x / perByte] >> shift) & ((1u << Bits) - 1);
                if (index >= colors) return false;
                const auto* color = palette.data() + index * entryBytes;
                dst[0] = color[0]; dst[1] = color[1]; dst[2] = color[2]; dst[3] = 255;
            }
        }
        return true;
    }

    bool decode(std::uint32_t width, std::uint32_t height, std::span<std::uint8_t> output) const noexcept {
        switch (depth) {
        case 1: return unpack<1>(width, height, output);
        case 4: return unpack<4>(width, height, output);
        case 8: return unpack<8>(width, height, output);
        default: return false;
        }
    }
};

} // namespace jpegsnoop::codecs::detail
