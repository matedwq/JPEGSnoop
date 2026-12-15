#pragma once
#include "bmp.hpp"
namespace cpv {
// P3.1b.3: spatial entropy groups and all four inverse transforms; qualification pending.
// Input is a VP8L chunk payload, including its 5-byte image header.
// Unsupported valid profiles throw; not yet exposed via decode_image.
Image decode_webp_lossless(std::span<const std::uint8_t> payload);
// Headerless image stream with dimensions supplied by ALPH container.
Image decode_webp_lossless_stream(std::span<const std::uint8_t> payload,unsigned width,unsigned height);
}
