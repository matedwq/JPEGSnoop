#pragma once
#include "av1_intra_tools.hpp"
namespace cpv {
struct Av1PaletteMap {
    unsigned width{},height{},visible_width{},visible_height{};
    std::vector<unsigned> indices;
};
struct Av1PaletteMaps { bool deferred_intrabc{}; Av1PaletteMap y,uv; };
// Tile-owned palette index CDFs, separated by plane, palette size and context.
struct Av1PaletteMapCdfs {
    std::array<std::array<std::array<std::array<std::uint16_t,9>,5>,7>,2> rows{};
    Av1PaletteMapCdfs();
};
Av1PaletteMaps read_av1_palette_maps(Av1RangeDecoder&,Av1PaletteMapCdfs&,const Av1Sequence&,const Av1FramePrefix&,const Av1FirstBlock&,const Av1IntraTools&,unsigned mi_row,unsigned mi_col);
// First leaf wrapper, fresh default palette index CDFs.
// Stops at read_block_tx_size; no IntraBC vector or transform syntax consumed.
Av1PaletteMaps read_av1_palette_maps(Av1RangeDecoder&,const Av1Sequence&,const Av1FramePrefix&,const Av1FirstBlock&,const Av1IntraTools&,unsigned mi_row,unsigned mi_col);
}
