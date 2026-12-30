#pragma once
#include "hevc_significance.hpp"
namespace cpv {
struct HevcLevelContexts {
    std::array<HevcCabacContext,24> greater1;
    std::array<HevcCabacContext,6> greater2;
};
HevcLevelContexts init_hevc_level_contexts(int qp);
struct HevcLevelState {unsigned greater1_state{1};};
struct HevcGroupLevels {
    std::vector<int> levels; // same descending rank order as input
    bool hidden_sign{};
    unsigned final_rice{};
};
unsigned read_hevc_level_remaining(HevcCabac& a,unsigned rice);
HevcGroupLevels read_hevc_group_levels(HevcCabac& a,HevcLevelContexts& c,HevcLevelState& state,
    const HevcSignificantGroup& group,unsigned component,bool sign_hiding);
struct HevcResidual {
    HevcLastCoeff last;
    std::vector<int> coefficients; // raster order, quantized signed values
    unsigned groups{},nonzero{},hidden_signs{};
};
HevcResidual read_hevc_residual(HevcCabac& a,HevcLastContexts& last,HevcSignificanceContexts& sig,
    HevcLevelContexts& levels,unsigned log,unsigned component,HevcScan scan,bool sign_hiding);
// First TU, first coded component only; no inverse quantization or pixel output.
std::optional<HevcResidual> inspect_hevc_first_residual(const HevcPicture& p,std::size_t& bits);
}
