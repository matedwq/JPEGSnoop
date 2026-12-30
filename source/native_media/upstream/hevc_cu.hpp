#pragma once
#include "hevc_ctu.hpp"
#include <functional>
namespace cpv {
struct HevcIntraCu {
    unsigned x{},y{},log2_size{},depth{},chroma_mode{};
    bool nxn{};
    std::array<unsigned,4> luma{};
    bool bypass{};
    std::array<unsigned,4> chroma_modes{};
    unsigned pu_count() const noexcept {return nxn?4:1;}
};
std::array<unsigned,3> hevc_intra_candidates(unsigned left,unsigned above);
unsigned hevc_intra_remaining(std::array<unsigned,3> candidates,unsigned index);
unsigned hevc_intra_chroma(unsigned luma,unsigned code);
// Consumer must read transform/residual syntax before returning true.
// Returning false stops at this leaf's prediction syntax. Synthetic tests
// omit residual by design; they are NOT complete HEVC CTUs.
using HevcCuConsumer=std::function<bool(const HevcIntraCu&,HevcCabac&,HevcIntraContexts&)>;
struct HevcCuBoundary {
    std::array<unsigned char,16> right_depth,bottom_depth,right_mode;
    HevcCuBoundary(){right_depth.fill(255);bottom_depth.fill(255);right_mode.fill(255);}
};
bool read_hevc_cu_tree(HevcCabac& a,HevcIntraContexts& c,const HevcFirstCtuConfig& cfg,
    const HevcFirstCtu& prefix,const HevcCuBoundary* left,const HevcCuBoundary* above,
    HevcCuBoundary& output,const HevcCuConsumer& consume);
bool read_hevc_first_cu_tree(HevcCabac& a,HevcIntraContexts& c,const HevcFirstCtuConfig& cfg,
                             const HevcFirstCtu& prefix,const HevcCuConsumer& consume);
HevcIntraCu inspect_hevc_first_cu(const HevcPicture& p,std::size_t& bits_read);
}
