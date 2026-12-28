// Bounded RGB555 and 16/32-bit BMP mask expansion for JPEGsnoop.
// Adapted from matedwq/Classic-Photo-Viewer-UI src/bmp.cpp (MIT, see LICENSE)
// d9b94a5743e81dd2880972b34c77945a0919f4ddc10cf23a8c25751b2654c06a.
#pragma once

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <span>

namespace jpegsnoop::codecs::detail {

class BitfieldBmp {
    struct Channel {
        int shift{};
        std::uint32_t range{};

        std::uint8_t expand(std::uint32_t pixel) const noexcept {
            if (!range) return 255; // Only alpha may be absent.
            const std::uint64_t sample = (pixel >> shift) & range;
            return static_cast<std::uint8_t>((sample * 255 + range / 2) / range);
        }
    };

    std::array<Channel, 4> bgra_{};
    std::span<const std::uint8_t> rows_{};
    unsigned depth_{};
    bool topDown_{};

    template<unsigned Bytes>
    bool expand(std::uint32_t width, std::uint32_t height, std::span<std::uint8_t> dst) const noexcept {
        static_assert(Bytes == 2 || Bytes == 4);
        const auto stride = ((std::uint64_t(width) * Bytes + 3) / 4) * 4;
        if (!width || !height || stride > rows_.size() / height || width > dst.size() / height / 4)
            return false;
        for (std::uint32_t y = 0; y < height; ++y) {
            const auto line = topDown_ ? y : height - 1 - y;
            const auto* src = rows_.data() + static_cast<std::size_t>(stride * line);
            auto* out = dst.data() + std::size_t(y) * width * 4;
            for (std::uint32_t x = 0; x < width; ++x, src += Bytes, out += 4) {
                std::uint32_t pixel = src[0] | (std::uint32_t(src[1]) << 8);
                if constexpr (Bytes == 4)
                    pixel |= (std::uint32_t(src[2]) << 16) | (std::uint32_t(src[3]) << 24);
                for (unsigned i = 0; i < 4; ++i) out[i] = bgra_[i].expand(pixel);
            }
        }
        return true;
    }

public:
    // Masks are supplied in file order R, G, B, A. Reject the entire layout
    // before decoding, even when the bad bits are zero in every sample.
    bool prepare(unsigned depth, const std::array<std::uint32_t, 4>& masks, bool requireAlpha,
                 std::span<const std::uint8_t> rows, bool topDown) noexcept {
        depth_ = 0;
        if (depth != 16 && depth != 32) return false;
        std::uint32_t used = 0;
        bgra_ = {};
        for (unsigned i = 0; i < 4; ++i) {
            const auto mask = masks[i];
            if (!mask && i == 3 && !requireAlpha) continue;
            if (!mask || (mask & used) || (depth == 16 && mask > 0xffffu)) return false;
            const auto shift = std::countr_zero(mask);
            const auto range = mask >> shift;
            if (range & (range + 1u)) return false;
            bgra_[i == 3 ? 3 : 2 - i] = {shift, range};
            used |= mask;
        }
        depth_ = depth;
        rows_ = rows;
        topDown_ = topDown;
        return true;
    }

    bool ready() const noexcept { return depth_ != 0; }

    bool decode(std::uint32_t width, std::uint32_t height, std::span<std::uint8_t> dst) const noexcept {
        if (depth_ == 16) return expand<2>(width, height, dst);
        if (depth_ == 32) return expand<4>(width, height, dst);
        return false;
    }
};

} // namespace jpegsnoop::codecs::detail
