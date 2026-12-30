#pragma once
#include "hevc_levels.hpp"
namespace cpv {
struct HevcIntegratedConfig {
    HevcFirstCtuConfig ctu;
    HevcTransformConfig transform;
    unsigned qp_delta_depth{};
    bool sign_hiding{},expect_end{},transform_skip{};
};
struct HevcIntegratedTu {
    HevcTu syntax;
    std::array<bool,3> skip{};
    unsigned qg_x{},qg_y{},luma_mode{},chroma_mode{};
    std::array<std::optional<HevcResidual>,3> residual;
};
struct HevcIntegratedCu {
    HevcIntraCu syntax;
    std::vector<HevcIntegratedTu> tus;
};
struct HevcIntegratedCtu {
    HevcCuBoundary boundary;
    HevcFirstCtu prefix;
    std::vector<HevcIntegratedCu> cus;
    unsigned qg_count{},qp_reads{},coded_blocks{},nonzero{};
    std::size_t bits{};
    bool end_slice{};
    unsigned unavailable{}; // Prediction neighbours in other tiles or slices.
    bool reset_qp{};
    int slice_qp{};
};
std::array<unsigned,2> hevc_qg_origin(unsigned x,unsigned y,unsigned ctb_log2,unsigned qp_delta_depth,unsigned min_cb_log2);
HevcIntegratedCtu read_hevc_integrated_first_ctu(HevcCabac& a,int qp,const HevcIntegratedConfig& cfg);
HevcIntegratedCtu inspect_hevc_integrated_first_ctu(const HevcPicture& picture);
struct HevcSliceSummary {
    unsigned ctus{},end_flags{},sao_left{},sao_up{};
    std::uint64_t cus{},tus{},qgs{},qp_reads{},coded_blocks{},nonzero{};
    std::size_t bits{};
};
using HevcCtuConsumer=std::function<void(unsigned,unsigned,const HevcIntegratedCtu&)>;
HevcSliceSummary read_hevc_integrated_slice(HevcCabac& a,int qp,const HevcIntegratedConfig& cfg,
    const HevcCtuConsumer& consume={});
HevcSliceSummary inspect_hevc_integrated_slice(const HevcPicture& picture,const HevcCtuConsumer& consume={});
}
