#include "webp_alpha.hpp"
#include <iostream>
#include <stdexcept>
namespace {
void check(bool ok){if(!ok)throw std::runtime_error("WebP alpha test");}
}
int main(){try{
    const std::vector<std::uint8_t> expected{250,10,240,20,255,0};
    const std::array<std::array<std::uint8_t,7>,4> raw{{
        {0,250,10,240,20,255,0},
        {4,250,16,230,26,235,1},
        {8,250,16,230,26,245,16},
        {12,250,16,230,26,235,1}
    }};
    // Gradient: at (1,1) predictor=clip(20+10-250)=0;
    // at (2,1) predictor=clip(255+240-10)=255.
    auto gradient=raw[3];gradient[5]=255;
    for(unsigned f=0;f<4;++f){
        const auto& p=f==3?gradient:raw[f];
        check(cpv::decode_webp_alpha(p,3,2)==expected);
        auto level=p;level[0]|=16;
        check(cpv::decode_webp_alpha(level,3,2)==expected);
    }
    for(unsigned f=1;f<4;++f){
        const std::array<std::uint8_t,4> p{static_cast<std::uint8_t>(4*f),250,16,230};
        check(cpv::decode_webp_alpha(p,3,1)==std::vector<std::uint8_t>({250,10,240}));
        check(cpv::decode_webp_alpha(p,1,3)==std::vector<std::uint8_t>({250,10,240}));
    }
    unsigned rejected=0;
    for(const auto& p:std::vector<std::vector<std::uint8_t>>{{},{0},{0,1},{2,1},{3,1},{32,1},{64,1},{1,0}}){
        try{(void)cpv::decode_webp_alpha(p,3,2);}catch(const std::runtime_error&){++rejected;}
    }
    check(rejected==8);
    std::cout<<"WebP alpha: 8 raw/filter and 6 degenerate edge cases exact, 8 invalid rejected\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
