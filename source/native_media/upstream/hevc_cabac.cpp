#include "hevc_cabac_tables.hpp"
#include "hevc_cabac.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
namespace cpv {
using namespace hevc_tables;
HevcCabacContext init_hevc_cabac(unsigned v,int qp){
    if(v>255)throw std::runtime_error("HEVC CABAC init value");
    qp=std::clamp(qp,0,51);
    const int product=(int(v>>4)*5-45)*qp;
    const int slope=product>=0?product/16:-((-product+15)/16);
    const int pre=std::clamp(slope+int(v&15)*8-16,1,126);
    return {unsigned(pre>=64?pre-64:63-pre),pre>=64};
}
HevcCabac::HevcCabac(std::span<const std::uint8_t> data):data_(data){
    if(data.size()>std::numeric_limits<std::size_t>::max()/8)
        throw std::runtime_error("HEVC CABAC size");
    for(unsigned i=0;i<9;++i)offset_=offset_*2+bit();
    if(offset_>=range_)throw std::runtime_error("HEVC CABAC initial offset");
}
unsigned HevcCabac::bit(){
    if(bits_/8>=data_.size()){failed_=true;throw std::runtime_error("HEVC CABAC truncated");}
    const auto b=(data_[bits_/8]>>(7-bits_%8))&1u;++bits_;return b;
}
void HevcCabac::ready()const{
    if(finished_||failed_)throw std::runtime_error("HEVC CABAC inactive");
}
void HevcCabac::normalize(){
    while(range_<256){range_*=2;offset_=offset_*2+bit();}
}
bool HevcCabac::regular(HevcCabacContext& ctx){
    ready();
    if(ctx.state>63)throw std::runtime_error("HEVC CABAC state");
    const auto l=lps[ctx.state][(range_>>6)&3];
    range_-=l;auto next=ctx;bool bin=ctx.mps;
    if(offset_>=range_){
        offset_-=range_;range_=l;bin=!bin;
        if(!ctx.state)next.mps=!ctx.mps;
        next.state=next_lps[ctx.state];
    }else if(ctx.state<62)++next.state;
    normalize();ctx=next;return bin;
}
bool HevcCabac::bypass(){
    ready();offset_=offset_*2+bit();
    if(offset_>=range_){offset_-=range_;return true;}
    return false;
}
bool HevcCabac::terminate(){
    ready();range_-=2;
    if(offset_>=range_){finished_=true;return true;}
    normalize();return false;
}
}
