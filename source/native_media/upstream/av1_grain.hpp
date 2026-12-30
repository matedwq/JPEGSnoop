#pragma once
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
// AV1 7.18.3 synthesis primitives. Signed templates are tightly packed.
// Application is a separate immutable-plane operation; no frame dispatch here.
unsigned av1_grain_random(std::uint16_t& state,unsigned bits);
std::vector<std::uint8_t> av1_grain_scaling(unsigned depth,
    std::span<const unsigned> values,std::span<const unsigned> scales);
struct Av1GrainTemplate { unsigned width{},height{}; std::vector<std::int16_t> samples; };
// plane 0=Y, 1=Cb, 2=Cr; a missing luma template means no Y points.
// Coefficients use signed bitstream order, including the final Y correlation.
Av1GrainTemplate av1_grain_template(unsigned depth,unsigned seed,unsigned scale_shift,
    unsigned lag,unsigned coeff_shift,unsigned plane,unsigned sx,unsigned sy,
    std::span<const int> coeff,const Av1GrainTemplate* luma=nullptr);
// Width and height describe the full-resolution luma raster. Chroma
// planes use ceil-divided dimensions; source and luma must be ungrained.
// Signed chroma coefficients are decoded wire values minus 128/256.
struct Av1GrainApply {
    unsigned depth{},seed{},width{},height{},plane{},sx{},sy{},scaling_shift{};
    bool overlap{},restricted{},identity{},from_luma{};
    int chroma_mult{},luma_mult{},offset{};
};
std::vector<std::uint16_t> av1_apply_grain_plane(const Av1GrainApply&,
    std::span<const std::uint16_t> source,std::span<const std::uint16_t> luma,
    const Av1GrainTemplate&,std::span<const std::uint8_t> scaling);
}
