#pragma once
#include "av1_palette_map.hpp"
#include "av1_filter_header.hpp"
namespace cpv {
struct Av1FirstTxSize {
    bool deferred_intrabc{};
    unsigned size{},width{},height{},depth{},coded_depth{};
};
// AV1 default transform depth CDFs, one mutable bank per tile.
struct Av1IntraTxCdfs {
    std::array<std::array<std::uint16_t,3>,3> tx8{{{19968,32768,0},{19968,32768,0},{24320,32768,0}}};
    std::array<std::array<std::array<std::uint16_t,4>,3>,3> tx_large{{
        {{{12272,30172,32768,0},{12272,30172,32768,0},{18677,30848,32768,0}}},
        {{{12986,15180,32768,0},{12986,15180,32768,0},{24302,25602,32768,0}}},
        {{{5782,11475,32768,0},{5782,11475,32768,0},{16803,22759,32768,0}}}
    }};
};
// Effective neighboring dimensions in pixels, 0 if unavailable. For inter
// (including IntraBC) neighbors the caller supplies nominal block dimensions.
// IntraBC for the current block remains deferred to the variable TX reader.
Av1FirstTxSize read_av1_intra_tx_size(Av1RangeDecoder&,Av1IntraTxCdfs&,const Av1FirstBlock&,const Av1FilterHeader&,const Av1PaletteMaps&,unsigned above_width,unsigned left_height);
// First tile leaf wrapper, no above/left neighbors. IntraBC stops without reading.
Av1FirstTxSize read_av1_first_tx_size(Av1RangeDecoder&,const Av1FirstBlock&,const Av1FilterHeader&,const Av1PaletteMaps&);
}
