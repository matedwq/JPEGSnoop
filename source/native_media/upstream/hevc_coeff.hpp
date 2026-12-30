#pragma once
#include "hevc_tu.hpp"
#include <optional>
#include <span>
namespace cpv {
enum class HevcScan:unsigned {diagonal,horizontal,vertical};
struct HevcCoeffPos {unsigned x{},y{};bool operator==(const HevcCoeffPos&)const=default;};
struct HevcLastContexts {
    std::array<HevcCabacContext,18> x,y;
};
HevcLastContexts init_hevc_last_contexts(int qp);
HevcScan hevc_intra_scan(unsigned log2_size,unsigned mode);
// Component-aware scan selection for the supported monochrome / 4:2:0 subset.
HevcScan hevc_intra_scan_420(unsigned log2_size,unsigned mode,unsigned component);
unsigned hevc_last_context_index(unsigned log2_size,unsigned component,unsigned prefix_bin);
// Ascending grouped scan, each 4x4 group contiguous.
std::span<const HevcCoeffPos> hevc_coefficient_scan(unsigned log2_size,HevcScan scan);
struct HevcLastCoeff {
    unsigned component{},log2_size{};
    HevcScan scan{};
    unsigned x_prefix{},y_prefix{},x_suffix{},y_suffix{};
    HevcCoeffPos pos;
    unsigned scan_index{},group_index{};
};
HevcLastCoeff read_hevc_last_coeff(HevcCabac& a,HevcLastContexts& c,unsigned log2_size,unsigned component,HevcScan scan);
// First TU only, first coded component in Y/Cb/Cr order. Nullopt for zero CBF.
// Does not consume significance, levels or signs.
std::optional<HevcLastCoeff> inspect_hevc_first_last_coeff(const HevcPicture& picture,std::size_t& bits);
}
