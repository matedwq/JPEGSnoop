#include "webp_vp8.hpp"
#include <algorithm>
#include <iostream>
#include <stdexcept>
namespace {
void require(bool v){if(!v)throw std::runtime_error("VP8 color assertion");}
cpv::Vp8Plane plane(unsigned w,unsigned h,unsigned stride,std::uint8_t v){
    return {w,h,stride,h,std::vector<std::uint8_t>(std::size_t(stride)*h,v)};
}
}
int main(){try{
    for(const auto& t:std::array<std::array<int,6>,7>{{
        {16,128,128,0,0,0},{235,128,128,255,255,255},
        {81,90,240,0,0,254},{145,54,34,1,255,0},{41,240,110,255,0,0},
        {128,0,255,0,77,255},{128,255,0,255,185,0}}}){
        cpv::Vp8Yuv p{plane(1,1,16,t[0]),plane(1,1,8,t[1]),plane(1,1,8,t[2])};
        auto im=cpv::vp8_to_bgra(p);
        require(im.width==1&&im.height==1&&im.pixels==std::vector<std::uint8_t>({
            static_cast<std::uint8_t>(t[3]),static_cast<std::uint8_t>(t[4]),static_cast<std::uint8_t>(t[5]),255}));
    }
    // Visible U samples 16,80 / 144,208. Poison padding; it must never
    // influence chroma. Exact 3x3 output chroma: 16,32,64 / 48,64,96 / 112,128,160.
    cpv::Vp8Yuv p{plane(3,3,8,128),plane(2,2,8,255),plane(2,2,8,128)};
    p.u.pixels[0]=16;p.u.pixels[1]=80;p.u.pixels[8]=144;p.u.pixels[9]=208;
    auto im=cpv::vp8_to_bgra(p);
    const std::array<unsigned,9> expected{16,32,64,48,64,96,112,128,160};
    for(unsigned i=0;i<9;++i){
        cpv::Vp8Yuv q{plane(1,1,1,128),plane(1,1,1,static_cast<std::uint8_t>(expected[i])),plane(1,1,1,128)};
        auto px=cpv::vp8_to_bgra(q);
        require(std::equal(px.pixels.begin(),px.pixels.end(),im.pixels.begin()+4*i));
    }
    p.u.pixels.pop_back();bool rejected=false;
    try{(void)cpv::vp8_to_bgra(p);}catch(const std::runtime_error&){rejected=true;}
    require(rejected);p.y.width=0;rejected=false;
    try{(void)cpv::vp8_to_bgra(p);}catch(const std::runtime_error&){rejected=true;}
    require(rejected);
    std::cout<<"VP8 color: 7 exact colors, 9 centered chroma samples, invalid geometry rejected\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
