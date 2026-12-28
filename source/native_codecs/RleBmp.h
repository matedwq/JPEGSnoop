// Windows and OS/2 BMP RLE4, RLE8 and OS/2 RLE24 expansion for JPEGsnoop.
// Adapted from matedwq/Classic-Photo-Viewer-UI src/bmp.cpp (MIT, see LICENSE)
// d9b94a5743e81dd2880972b34c77945a0919f4ddc10cf23a8c25751b2654c06a.
#pragma once

#include <cstddef>
#include <cstdint>
#include <span>

namespace jpegsnoop::codecs::detail {

struct RleBmp {
    std::span<const std::uint8_t> palette, stream;
    unsigned depth{};

    struct End {
        std::size_t consumed{}; // Zero means an invalid stream or a missing end marker.
        bool covered{};
    };

    End decode(std::uint32_t width, std::uint32_t height,
               std::span<std::uint8_t> output) const noexcept {
        if (!width || !height || (depth != 4 && depth != 8 && depth != 24) ||
            width > output.size() / height / 4) return {};
        const auto colors = palette.size() / 4;
        if (depth == 24) {
            if (!palette.empty()) return {};
        } else if (!colors || colors > (std::size_t{1} << depth) || palette.size() % 4) return {};

        // The compressed cursor advances from the bottom left. Emit straight,
        // top-down BGRA. Gaps use index zero, or opaque black for RLE24.
        constexpr std::uint8_t black[3]{};
        const auto* background = depth == 24 ? black : palette.data();
        const auto pixel = [&](std::uint32_t x, std::uint32_t y, const std::uint8_t* color) {
            auto* dst = output.data() + (std::size_t(height - 1 - y) * width + x) * 4;
            dst[0] = color[0]; dst[1] = color[1]; dst[2] = color[2]; dst[3] = 255;
        };
        std::uint32_t x = 0, y = 0;
        const auto advance = [&](std::uint32_t nextX, std::uint32_t nextY) {
            while (y < nextY) {
                while (x < width) pixel(x++, y, background);
                x = 0;
                ++y;
            }
            while (x < nextX) pixel(x++, y, background);
        };

        std::size_t pos = 0;
        bool wrotePixel = false, wroteRow = false;
        while (stream.size() - pos >= 2) {
            const unsigned count = stream[pos++], value = stream[pos++];
            if (!count && value == 1) {
                // EOB may replace the last EOL. Never invent missing whole rows.
                const bool covered = wrotePixel && (y == height || (y == height - 1 && wroteRow));
                if (covered) advance(0, height);
                return {pos, covered};
            }
            if (y >= height) return {};
            if (!count && !value) {
                advance(0, y + 1);
                wroteRow = false;
                continue;
            }
            if (!count && value == 2) {
                if (stream.size() - pos < 2) return {};
                const unsigned dx = stream[pos++], dy = stream[pos++];
                if (dx >= width - x || dy >= height - y) return {};
                if (dy) wroteRow = false;
                advance(x + dx, y + dy);
                continue;
            }

            const unsigned length = count ? count : value;
            if (length > width - x) return {};
            if (depth == 24) {
                // In an encoded run the second byte was already the blue
                // component. Absolute runs start after the length byte.
                const unsigned bytes = count ? 2u : 3u * length;
                const unsigned padded = bytes + (bytes & 1u);
                if (padded > stream.size() - pos) return {};
                const auto* triple = stream.data() + (count ? pos - 1 : pos);
                for (unsigned i = 0; i < length; ++i)
                    pixel(x++, y, triple + (count ? 0u : 3u * i));
                pos += padded;
                wrotePixel = wroteRow = true;
                continue;
            }
            // Absolute packets count pixels, then pad the packed data to a WORD.
            const unsigned bytes = depth == 8 ? length : (length + 1) / 2;
            const unsigned padded = count ? 0u : bytes + (bytes & 1u);
            if (padded > stream.size() - pos) return {};
            for (unsigned i = 0; i < length; ++i) {
                const unsigned packed = count ? value : stream[pos + (depth == 8 ? i : i / 2)];
                const unsigned index = depth == 8 ? packed : ((i & 1) ? packed & 15u : packed >> 4);
                if (index >= colors) return {};
                pixel(x++, y, palette.data() + index * 4);
            }
            wrotePixel = wroteRow = true;
            pos += padded;
        }
        return {};
    }
};

} // namespace jpegsnoop::codecs::detail
