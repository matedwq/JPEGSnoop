#pragma once
#include <cstdint>
#include <span>

namespace cpv {
// Prepared-edge, non-angular AV1 intra prediction. DC availability
// variants are explicit; edge substitution and angular filtering belong
// to the caller's later reconstruction layer. Exact row-major output.
enum class Av1BasicPred : unsigned {
    dc, dc_top, dc_left, dc_mid, vertical, horizontal, paeth,
    smooth, smooth_vertical, smooth_horizontal
};
void av1_predict_basic(unsigned depth, unsigned width, unsigned height,
                       Av1BasicPred mode, std::span<const std::uint16_t> top,
                       std::span<const std::uint16_t> left, std::uint16_t corner,
                       std::span<std::uint16_t> dst);
}
