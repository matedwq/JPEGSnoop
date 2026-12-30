#pragma once
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
// Horizontal AV1 normative 8-tap resize of a visible row with replicated
// edges. Source and output widths are plane dimensions, not luma dimensions.
// Kernel qualification only: frame orchestration and restoration are separate.
std::vector<std::uint16_t> av1_superres_row(std::span<const std::uint16_t> src,
    unsigned output_width,unsigned depth);
// Coded width determines phase; reconstructed MI padding determines the
// actual right-edge filter support. All samples in src must be initialized.
std::vector<std::uint16_t> av1_superres_padded_row(std::span<const std::uint16_t> src,
    unsigned coded_width,unsigned output_width,unsigned depth);
}
