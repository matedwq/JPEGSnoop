#pragma once
#include "hevc_cu.hpp"
namespace cpv {
struct HevcTransformContexts {
    std::array<HevcCabacContext,3> split;
    std::array<HevcCabacContext,2> luma,qp;
    std::array<HevcCabacContext,5> chroma;
};
HevcTransformContexts init_hevc_transform_contexts(int slice_qp);
struct HevcTransformConfig {
    unsigned min_log2{},max_log2{},intra_depth{},chroma{},bit_depth{};
    bool qp_delta_enabled{};
    bool inter{},partitioned{};
};
struct HevcQpDeltaState {
    // Caller resets at quantization-group boundaries. No QP prediction here.
    bool coded{};
    int delta{};
};
struct HevcTu {
    unsigned x{},y{},log2_size{},depth{},chroma_x{},chroma_y{},chroma_log2{};
    bool y_cbf{},cb_cbf{},cr_cbf{},qp_read{};
    int qp_delta{};
    bool cb_lower{},cr_lower{}; // second square chroma block in 4:2:2
};
int read_hevc_qp_delta(HevcCabac& a,HevcTransformContexts& c,unsigned bit_depth);
using HevcTuConsumer=std::function<bool(const HevcTu&,HevcCabac&)>;
bool read_hevc_transform_tree(HevcCabac& a,HevcTransformContexts& c,const HevcTransformConfig& cfg,
    const HevcIntraCu& cu,HevcQpDeltaState& qp,const HevcTuConsumer& consume);
// Stop before coefficients of first TU (even if all CBF zero).
HevcTu inspect_hevc_first_tu(const HevcPicture& picture,std::size_t& bits);
}
