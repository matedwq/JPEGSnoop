#pragma once
#include "hevc_dequant.hpp"
namespace cpv {
// HEVC Main/Main10 intra residual: DCT 4..32, DST only 4x4 luma.
std::vector<int> hevc_inverse_transform(std::span<const int> coefficients,unsigned log2_size,unsigned bit_depth,bool dst);
}
