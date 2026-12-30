#include "av1_intra_prediction.hpp"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <stdexcept>

namespace cpv {
namespace {
// Normative AV1 Smooth_Weights indexed by dimension + coordinate.
constexpr std::array<unsigned,128> weights{
    0,0,255,128,
    255,149,85,64,
    255,197,146,105,73,50,37,32,
    255,225,196,170,145,123,102,84,68,54,43,33,26,20,17,16,
    255,240,225,210,196,182,169,157,145,133,122,111,101,92,83,74,
    66,59,52,45,39,34,29,25,21,17,14,12,10,9,8,8,
    255,248,240,233,225,218,210,203,196,189,182,176,169,163,156,150,
    144,138,133,127,121,116,111,106,101,96,91,86,82,77,73,69,
    65,61,57,54,50,47,44,41,38,35,32,29,27,25,22,20,
    18,16,15,13,12,10,9,8,7,6,6,5,5,4,4,4
};
constexpr bool dimension(unsigned n){return n==4||n==8||n==16||n==32||n==64;}
unsigned paeth(unsigned a,unsigned b,unsigned c){
    const int p=int(a)+int(b)-int(c);
    const int da=std::abs(p-int(a)),db=std::abs(p-int(b)),dc=std::abs(p-int(c));
    if(da<=db&&da<=dc)return a;
    return db<=dc?b:c;
}
}
void av1_predict_basic(unsigned depth,unsigned w,unsigned h,Av1BasicPred mode,
                       std::span<const std::uint16_t> top,
                       std::span<const std::uint16_t> left,std::uint16_t corner,
                       std::span<std::uint16_t> dst){
    if(depth!=8&&depth!=10&&depth!=12)throw std::runtime_error("AV1 prediction depth");
    if(!dimension(w)||!dimension(h)||std::max(w,h)>4*std::min(w,h))
        throw std::runtime_error("AV1 prediction dimensions");
    if(static_cast<unsigned>(mode)>9)throw std::runtime_error("AV1 prediction mode");
    if(top.size()!=w||left.size()!=h||dst.size()!=w*h)
        throw std::runtime_error("AV1 prediction extent");
    const unsigned max=(1u<<depth)-1;
    if(corner>max||std::any_of(top.begin(),top.end(),[=](auto v){return v>max;})||
       std::any_of(left.begin(),left.end(),[=](auto v){return v>max;}))
        throw std::runtime_error("AV1 prediction sample range");
    using M=Av1BasicPred;
    if(mode<=M::dc_mid){
        unsigned sum=0,n=0;
        if(mode==M::dc||mode==M::dc_top){for(auto v:top)sum+=v;n+=w;}
        if(mode==M::dc||mode==M::dc_left){for(auto v:left)sum+=v;n+=h;}
        const auto dc=static_cast<std::uint16_t>(n?(sum+n/2)/n:(1u<<(depth-1)));
        std::fill(dst.begin(),dst.end(),dc);
        return;
    }
    const unsigned right=top.back(),bottom=left.back();
    for(unsigned y=0;y<h;++y){
        for(unsigned x=0;x<w;++x){
            const unsigned t=top[x],l=left[y],wx=weights[w+x],wy=weights[h+y];
            unsigned value=0;
            switch(mode){
                case M::vertical:value=t;break;
                case M::horizontal:value=l;break;
                case M::paeth:value=paeth(l,t,corner);break;
                case M::smooth:value=(wy*t+(256-wy)*bottom+wx*l+(256-wx)*right+256)>>9;break;
                case M::smooth_vertical:value=(wy*t+(256-wy)*bottom+128)>>8;break;
                case M::smooth_horizontal:value=(wx*l+(256-wx)*right+128)>>8;break;
                default:throw std::runtime_error("AV1 prediction mode");
            }
            dst[y*w+x]=static_cast<std::uint16_t>(value);
        }
    }
}
}
