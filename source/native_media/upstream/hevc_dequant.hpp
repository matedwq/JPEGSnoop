#pragma once
#include "hevc_integrated.hpp"
namespace cpv {
// Unbiased luma QP in [-6*(bit_depth-8),51]; effective QP includes depth offset.
int hevc_qp_delta(int predicted,int delta,unsigned bit_depth);
int hevc_effective_qp(int luma,unsigned bit_depth,unsigned component,int chroma_offset);
int hevc_inverse_quant(int level,unsigned effective_qp,unsigned log2_size,unsigned bit_depth);
struct HevcWeights {
    std::array<std::array<std::uint8_t,64>,12> values{};
    std::array<unsigned,12> dc{};
    unsigned weight(unsigned component,unsigned log,unsigned index) const;
};
HevcWeights hevc_intra_weights(const HevcPicture& picture);
struct HevcQpConfig {int slice_qp{},cb_offset{},cr_offset{};unsigned bit_depth{},ctb_log2{},min_cb_log2{},qp_delta_depth{};bool delta_enabled{};bool wpp{};const HevcWeights* weights{};bool full_chroma{},vertical_full{};};
struct HevcDequantBlock {
    unsigned component{},x{},y{},log2_size{},effective_qp{};
    int luma_qp{};
    std::vector<int> coefficients;
    // Reconstruction alone can consume a single DC level directly.
    std::optional<int> dc{};
};
using HevcDequantConsumer=std::function<void(HevcDequantBlock&&)>;
using HevcCuQpConsumer=std::function<void(unsigned,unsigned,unsigned,int)>;
class HevcQpState {
public:
    explicit HevcQpState(HevcQpConfig cfg);
    // Raster CTUs, local CU/TU geometry. Carry final QG QP across CTU boundaries.
    void consume(unsigned ox,unsigned oy,const HevcIntegratedCtu& ctu,const HevcDequantConsumer& callback,const HevcCuQpConsumer& cu_qp={},bool compact_dc=false);
private:
    HevcQpConfig cfg_;
    int previous_{};
};
HevcSliceSummary inspect_hevc_dequant_slice(const HevcPicture& picture,const HevcDequantConsumer& consumer);
}
