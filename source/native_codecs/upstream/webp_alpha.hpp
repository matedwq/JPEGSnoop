#pragma once
#include "bmp.hpp"
#include "webp_container.hpp"
namespace cpv {
// RFC 9649 ALPH payload (one flags byte followed by raw/headerless VP8L).
std::vector<std::uint8_t> decode_webp_alpha(std::span<const std::uint8_t> payload,unsigned width,unsigned height);
// Decode a single parsed WebP frame, with straight BGRA and optional ALPH.
// No canvas composition, file I/O, ICC processing or production dispatch.
Image decode_webp_frame(std::span<const std::uint8_t> bytes,const WebpFrame& frame);
}
