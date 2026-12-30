#pragma once
#include "heif_grid.hpp"
namespace cpv {
// Only the display path may use an independently decodable reference as a poster.
bool select_heif_prediction_poster(HeifTyped&,std::span<const std::uint8_t>);
// Project verified HDR enhancement, depth and camera matte links for SDR.
// A gain grid requires the original bytes for its descriptor.
void project_heif_sdr(HeifTyped& typed,std::uint32_t master,std::span<const std::uint8_t> bytes={});
// Validates exactly one recognized straight-alpha dependency, if present.
// No image decoding; returns zero for an opaque master.
std::uint32_t select_heif_alpha(const HeifTyped& typed,std::uint32_t master,std::span<const std::uint8_t> bytes={});
// Direct hvc1 or flat grid with optional opacity, or a flat overlay of direct items.
// Read-only. Called by the production signature dispatcher for supported still HEIF.
Image decode_heif_image(std::span<const std::uint8_t> bytes,const HeifTyped& typed,std::uint32_t id,unsigned workers=1);
bool heif_gain(std::span<const std::uint8_t>,Image*,unsigned*,std::span<const std::uint8_t>&,std::span<const std::uint8_t>&);
Image decode_heif_image_primary(std::span<const std::uint8_t> bytes,bool* base=nullptr);
}
