// Selected-IFD entry point for the unchanged upstream TIFF raster algorithm.
// See PROVENANCE.json and selected-ifd.patch; original MIT notice retained.
#pragma once
#include "../upstream/tiff.hpp"

namespace cpv {
Image decode_tiff_selected(std::span<const std::uint8_t> bytes,
                           std::uint64_t selected_ifd);
}
