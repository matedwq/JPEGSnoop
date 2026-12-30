// GPL-2.0-or-later. Immutable input, one rectangle and one displayed canvas at a time.
#pragma once
#include "Validation.h"
#include "upstream/webp_container.hpp"

namespace jpegsnoop::codecs {

struct WebpSink {
    // Views expire on return. Discard provisional output unless evidence.complete().
    virtual void frame(const cpv::WebpContainer& info, std::size_t index,
                       std::span<const std::uint8_t> straight_bgra,
                       std::span<const std::uint8_t> canvas_bgra) = 0;
    virtual ~WebpSink() = default;
};
struct Webp {
    Result evidence;
    // Only present on complete decode. Byte ranges refer to the original input.
    cpv::WebpContainer info;
};

Webp decode_webp(std::span<const std::uint8_t> bytes, const Options& options = {},
                 WebpSink* sink = nullptr) noexcept;

} // namespace jpegsnoop::codecs
