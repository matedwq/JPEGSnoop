#pragma once
#include "avif_container.hpp"
#include "bmp.hpp"
#include "av1_prefilter_frame.hpp"
namespace cpv {
// Nonlinear SDR code values, not color-managed sRGB. No ICC/gamut/transfer
// mapping. Unspecified CICP fields inherit the other declaration; conflicting
// specified fields or range are explicitly unsupported in this initial subset.
struct AvifDisplayColor {
    unsigned primaries{2},transfer{2},matrix{2},full_range{};
};
AvifDisplayColor resolve_avif_direct_color(const AvifPrimary&,const Av1Sequence&);
// Graph-facing coded-item admission and native plane decode. No container
// display-color overrides, transforms or alpha composition occur here.
AvifDirectHeaders inspect_avif_item(const AvifPrimary&);
Av1NativeRaster decode_avif_item_raster(const AvifPrimary&,bool* incomplete=nullptr);
// Complete native direct av01 still-primary decode to owned opaque BGRA.
// No colr uses sequence CICP/range (explicit compatibility policy), with the
// av1_to_bgra unspecified matrix/chroma defaults. Dependencies, ICC/HDR,
// transforms, unknown color types and metadata OBUs are deferred, never
// silently discarded. Other unknown nonessential properties remain ignored.
// New direct admission uses AvifUnsupported for deferred features and
// runtime_error for malformed input. Shared HEIF parsing retains its existing
// exceptions for unsupported structural scope (external/protected items, etc.).
// This is a core API, not the production format-dispatch entry point.
struct FlatRaster;
FlatRaster avif_tiled_mono(std::span<const std::uint8_t>,std::uint64_t& work,
    std::uint64_t limit,std::uint64_t tileLimit,void (*poll)(const void*)=nullptr,const void* context=nullptr);
Image decode_avif_direct_primary(std::span<const std::uint8_t> bytes);
}
