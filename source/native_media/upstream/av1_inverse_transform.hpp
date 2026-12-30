#pragma once
#include <array>
#include <cstdint>
#include <span>
namespace cpv {
// Non-lossless DCT_DCT, with validated nominal TX dimensions and precision.
std::int32_t av1_inverse_dc(unsigned depth,unsigned w,unsigned h,std::int32_t value);
// First reconstruction kernel: 4x4 only. Input is dequantized row-major
// coefficients; output is signed residual in final spatial orientation.
// Type numbering follows AV1; lossless selects WHT with type 0.
// Invalid size/type/depth/extent/range throws, no silent fallback.
std::array<std::int32_t,16> av1_inverse_transform4(
    unsigned depth,unsigned tx_size,unsigned tx_type,bool lossless,
    std::span<const std::int32_t> coefficients);
// 8x8 (1), 4x8 (5), 8x4 (6), all 16 lossy types. Exact row-major
// extents for input/output. No allocation; lossless remains 4x4 only.
void av1_inverse_transform8(unsigned depth,unsigned tx_size,unsigned tx_type,
                            std::span<const std::int32_t> coefficients,
                            std::span<std::int32_t> residual);
// 16x16 (2), 8x16 (7), 16x8 (8), 4x16 (13), 16x4 (14).
// 16x16 permits types 0..11; rectangles permit all 16 types.
void av1_inverse_transform16(unsigned depth,unsigned tx_size,unsigned tx_type,
                             std::span<const std::int32_t> coefficients,
                             std::span<std::int32_t> residual);
// 32x32 (3), 16x32 (9), 32x16 (10), 8x32 (15), 32x8 (16).
// DCT_DCT (0) and IDTX (9) only, full row-major coefficient raster.
void av1_inverse_transform32(unsigned depth,unsigned tx_size,unsigned tx_type,
                             std::span<const std::int32_t> coefficients,
                             std::span<std::int32_t> residual);
// 64x64 (4), 32x64 (11), 64x32 (12), 16x64 (17), 64x16 (18).
// DCT_DCT only. Input is min(w,32)*min(h,32); output is w*h.
void av1_inverse_transform64(unsigned depth,unsigned tx_size,unsigned tx_type,
                             std::span<const std::int32_t> coefficients,
                             std::span<std::int32_t> residual);
}
