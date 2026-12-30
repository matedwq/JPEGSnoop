#pragma once
#include "bmp.hpp"
#include "heif_typed.hpp"
namespace cpv {
struct HeifGrid {
    unsigned rows{},columns{},width{},height{};
};
// Version 0 grid payload, 16/32-bit output size; no trailing data.
HeifGrid parse_heif_grid(std::span<const std::uint8_t> payload,bool overview=false);
// Equal-sized tiles in row-major dimg order; crop right/bottom edge tiles.
// All images use straight top-down BGRA, including alpha.
Image compose_heif_grid(const HeifGrid& grid,std::span<const Image> tiles);
// Integral clean aperture with integral top/left origin only. Fractional
// sampling is explicitly outside this first supported subset.
struct HeifWindow {unsigned x{},y{},width{},height{};};
HeifWindow heif_window(unsigned width,unsigned height,const HeifAperture&);
Image heif_crop_window(Image image,HeifWindow box);
Image heif_crop(Image image,const HeifAperture& aperture);
Image heif_rotate(Image image,HeifRotation rotation);
Image heif_mirror(Image image,HeifMirror mirror);
// Apply raw full-range auxiliary opacity, independently of colour VUI range.
// Premultiplied inputs are not accepted by this straight-alpha operation.
void heif_apply_alpha(Image& image,std::span<const std::uint16_t> alpha,
    unsigned width,unsigned height,unsigned depth);
} // namespace cpv
