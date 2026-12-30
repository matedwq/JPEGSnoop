#pragma once
#include "hevc_coeff.hpp"
namespace cpv {
struct HevcSignificanceContexts {
    std::array<HevcCabacContext,4> group;
    std::array<HevcCabacContext,42> coeff;
};
HevcSignificanceContexts init_hevc_significance_contexts(int qp);
unsigned hevc_significance_context(unsigned log,unsigned component,HevcScan scan,
    unsigned gx,unsigned gy,unsigned x,unsigned y,bool right,bool below);
struct HevcSignificantGroup {
    unsigned index{},x{},y{};
    bool present{},flag_coded{},inferred_dc{};
    std::vector<unsigned> ranks; // descending global coefficient scan ranks
};
// Groups and coefficient levels are interleaved in the actual bitstream.
// Consumer must read levels/signs before returning true. False stops immediately.
using HevcSignificantConsumer=std::function<bool(const HevcSignificantGroup&,HevcCabac&)>;
bool read_hevc_significance(HevcCabac& a,HevcSignificanceContexts& c,
    const HevcLastCoeff& last,const HevcSignificantConsumer& consume);
struct HevcFirstSignificance {HevcLastCoeff last;HevcSignificantGroup group;};
std::optional<HevcFirstSignificance> inspect_hevc_first_significance(const HevcPicture& p,std::size_t& bits);
}
