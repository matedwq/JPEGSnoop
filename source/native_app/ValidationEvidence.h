// Common product-side proof of complete native pixel coverage.
// GPL-2.0-or-later. No format-specific parser, allocation or I/O.
#pragma once
#include "../native_codecs/Validation.h"

namespace jpegsnoop::app {

// This is an additional consistency gate, not a decoder or integrity oracle.
// Existing family/format identity and expected-dimension checks remain
// mandatory before accepting the result. TIFF may have unknown container
// extent and PSD/PSB identity is represented by ValidationFamily.
[[nodiscard]] constexpr bool HasCompletePixelEvidence(const codecs::Result& r) noexcept {
    const auto& c = r.coverage;
    return r.status == codecs::Status::FULL_DECODE &&
        r.reason == codecs::Reason::NONE &&
        r.decode_attempted && r.width != 0 && r.height != 0 &&
        c.supplied_bytes != 0 && c.frame_count_known && c.expected_frames != 0 &&
        c.decoded_frames == c.expected_frames &&
        c.composited_frames == c.expected_frames &&
        c.poster_present == c.poster_decoded &&
        !c.unexamined_trailing_bytes && !c.untraversed_image_graph &&
        (!c.container_extent_known || c.container_bytes == c.supplied_bytes) &&
        r.decoded_pixel_bytes != 0 && r.composited_pixel_bytes != 0;
}

} // namespace jpegsnoop::app
