#pragma once
#include "av1_tile_residual.hpp"
namespace cpv {
// Predict a rectangle in the nominal padded palette map. Validate all
// referenced indices before writing; tightly packed caller-owned output.
void av1_predict_palette(unsigned depth,std::span<const unsigned> colors,
    const Av1PaletteMap& map,unsigned x,unsigned y,unsigned w,unsigned h,
    std::span<std::uint16_t> dst);
// Resolve Y/U/V palette and TX origin from native decoded syntax.
void av1_predict_decoded_palette(const Av1Sequence&,const Av1LeafPrefix&,
    const Av1ResidualTx&,std::span<std::uint16_t> dst);
}
