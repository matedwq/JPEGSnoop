#pragma once
#include "hevc_reconstruct.hpp"
namespace cpv {
// Edges crossing a closed slice or tile boundary are masked separately.
// Store one QP per 8x8 luma cell and one byte of edge bits per 4x4 cell.
class HevcDeblockMap {
public:
    HevcDeblockMap()=default;
    HevcDeblockMap(unsigned width,unsigned height,unsigned depth);
    void set_cu_qp(unsigned x,unsigned y,unsigned log2_size,int qp);
    void restrict_ctu(unsigned x,unsigned y,unsigned side,unsigned mask);
    void set_prediction_edge(unsigned x,unsigned y,bool vertical,unsigned strength);
    void mark_tu(unsigned x,unsigned y,unsigned log2_size);
    void mark_lossless(unsigned x,unsigned y,unsigned log2_size);
    bool lossless(unsigned x,unsigned y) const;
    unsigned strength(unsigned x,unsigned y,bool vertical) const;
    int qp(unsigned x,unsigned y) const;
    void validate() const;
    unsigned width() const noexcept{return w_;}
    unsigned height() const noexcept{return h_;}
    unsigned depth() const noexcept{return depth_;}
private:
    unsigned w_{},h_{},depth_{},qw_{},ew_{};
    std::vector<std::int8_t> qp_;
    std::vector<std::uint8_t> edges_;
};
struct HevcPictureDeblockConfig {
    bool disabled{};
    int beta_div2{},tc_div2{},cb_offset{},cr_offset{};
};
struct HevcPictureDeblockStats {
    std::array<std::uint64_t,3> vertical{},horizontal{},changed_writes{};
};
HevcPictureDeblockStats hevc_deblock_planes(HevcReconstruction& image,const HevcDeblockMap& map,
    const HevcPictureDeblockConfig& cfg);
HevcReconstruction reconstruct_hevc_deblocked(const HevcPicture& picture,
    HevcPictureDeblockStats* stats=nullptr,const HevcCtuConsumer& consume_ctu={});
} // namespace cpv
