#pragma once
#include "av1_tile_residual.hpp"
namespace cpv {
// Normative AV1 reconstruction input. Index clips to [0,255].
unsigned av1_quant_step(unsigned depth,bool dc,int index);
// Matrix level 15 is the neutral weight 32. Position is in the capped
// coefficient raster (not the nominal transform stride).
unsigned av1_qmatrix_weight(unsigned level,unsigned plane,unsigned tx_size,unsigned position);
struct Av1DequantParams {
    unsigned qindex{},dc{},ac{},matrix_level{15},denom{};
};
Av1DequantParams av1_dequant_params(const Av1Sequence&,const Av1Quantization&,
                                   const Av1FirstBlock&,unsigned plane,unsigned tx_size,unsigned tx_type);
// Internal reconstruction shortcut after checking the TX extent and zero AC.
std::int32_t av1_dequant_dc(const Av1Sequence&,const Av1Quantization&,const Av1FirstBlock&,
                             unsigned plane,const Av1SignedCoefficients&);
// Returns signed dequantized coefficients, in the same capped raster as
// Av1SignedCoefficients; expansion to the nominal TX belongs to inverse TX.
std::vector<std::int32_t> av1_dequantize(const Av1Sequence&,const Av1Quantization&,
                                        const Av1FirstBlock&,unsigned plane,const Av1SignedCoefficients&);
} // namespace cpv
