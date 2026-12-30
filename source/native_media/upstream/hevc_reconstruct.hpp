#pragma once
#include "hevc_inverse_transform.hpp"
#include "hevc_intra_references.hpp"
namespace cpv {
struct HevcSamplePlane {
    unsigned width{},height{};
    std::vector<std::uint16_t> samples;
};
struct HevcReconstruction {
    unsigned bit_depth{},chroma{};
    std::array<HevcSamplePlane,3> planes;
    HevcSliceSummary syntax;
    std::uint64_t blocks{},samples{},coded_blocks{};
};
// The block origin is on the luma grid for all components; samples are dense
// component-plane raster order. Both reference edges use adjacent-first order.
struct HevcReconstructedBlock {
    unsigned component{},x{},y{},log2_size{},mode{};
    bool coded{};
    HevcIntraReferences references;
    std::vector<int> prediction,pixels;
};
using HevcReconstructedConsumer=std::function<void(const HevcReconstructedBlock&)>;
std::vector<int> hevc_add_residual(std::span<const int> prediction,std::span<const int> residual,unsigned depth);
class HevcDeblockMap;
HevcReconstruction reconstruct_hevc_picture(const HevcPicture& picture,
    const HevcReconstructedConsumer& consume={},HevcDeblockMap* deblock=nullptr,const HevcCtuConsumer& consume_ctu={});
} // namespace cpv
