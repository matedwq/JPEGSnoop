// Windows BMP RLE4 and RLE8 expansion for JPEGsnoop.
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
        if (!width || !height || (depth != 4 && depth != 8) ||
            width > output.size() / height / 4) return {};
        const auto colors = palette.size() / 4;
        if (!colors || colors > (std::size_t{1} << depth) || palette.size() % 4) return {};

        // The compressed cursor advances from the bottom left. Emit straight,
        // top-down BGRA. Short rows and DELTA gaps use the actual first color.
        const auto pixel = [&](std::uint32_t x, std::uint32_t y, unsigned index) {
            auto* dst = output.data() + (std::size_t(height - 1 - y) * width + x) * 4;
            const auto* color = palette.data() + index * 4;
            dst[0] = color[0]; dst[1] = color[1]; dst[2] = color[2]; dst[3] = 255;
        };
        std::uint32_t x = 0, y = 0;
        const auto advance = [&](std::uint32_t nextX, std::uint32_t nextY) {
            while (y < nextY) {
                while (x < width) pixel(x++, y, 0);
                x = 0;
                ++y;
            }
            while (x < nextX) pixel(x++, y, 0);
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
            // Absolute packets count pixels, then pad the packed data to a WORD.
            const unsigned bytes = depth == 8 ? length : (length + 1) / 2;
            const unsigned padded = count ? 0u : bytes + (bytes & 1u);
            if (padded > stream.size() - pos) return {};
            for (unsigned i = 0; i < length; ++i) {
                const unsigned packed = count ? value : stream[pos + (depth == 8 ? i : i / 2)];
                const unsigned index = depth == 8 ? packed : ((i & 1) ? packed & 15u : packed >> 4);
                if (index >= colors) return {};
                pixel(x++, y, index);
            }
            wrotePixel = wroteRow = true;
            pos += padded;
        }
        return {};
    }
};

} // namespace jpegsnoop::codecs::detail
