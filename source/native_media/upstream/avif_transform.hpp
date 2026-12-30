#pragma once
#include "bmp.hpp"
#include "heif_typed.hpp"
namespace cpv {
// Pure raster geometry, in the supplied property-association order. The
// container/graph layer remains responsible for AVIF/MIAF conformance,
// including property order and the secondary-item exception for clap.
// Duplicate kinds and values other than clap/irot/imir/pasp are rejected.
// Every crop extent and origin must be integral and inside the current raster;
// there is no rounding, resampling or implicit property reordering.
// Returns the final dimensions without allocating a raster. Fractional sample
// geometry, nonsquare pasp and resource limits throw AvifUnsupported; malformed
// values and out-of-bounds geometry throw std::runtime_error.
HeifSpatial validate_avif_transforms(std::uint32_t width,std::uint32_t height,
    std::span<const HeifValue> transforms);
// All channels, including straight alpha, follow the same pixel permutation.
// The input is checked even for an empty/identity chain, and the entire chain
// is validated before modifying pixels. Existing first-party HEIF kernels are
// reused for geometric operations: those operations are limited to 30000 per
// axis and 256 MiB per raster. Empty chains, irot=0 and square pasp retain the
// AV1 65536-per-axis bound. A quarter-turn uses one additional equal-size
// raster; crop, half-turn and mirrors operate within the owned input buffer.
Image apply_avif_transforms(Image image,std::span<const HeifValue> transforms);
} // namespace cpv
