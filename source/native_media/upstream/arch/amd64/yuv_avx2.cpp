#include "../../yuv_pairs.hpp"
#include <immintrin.h>

namespace cpv::yuv {
namespace {
// 8-bit BT.601/709 only. Keep the 16x chroma interpolation weights.
// The coefficient error is <= 0.5 per term in Q21, hence the error is
// at most (255 + 2048 + 2048) / 2 units. Recompute every ambiguous
// rounding boundary with the original rational formula. Even at the
// extremes, abs(channel) < 600 and the Q21 sum fits a signed dword.
template<bool Full,bool HD>
void convert(const Row& row){
    constexpr int k=10000,kr=HD?2126:2990,kb=HD?722:1140,kg=k-kr-kb;
    constexpr int yr=Full?255:219,cr=Full?255:224;
    constexpr int q=1<<21;
    constexpr auto coeff=[](std::int64_t a,std::int64_t b){return int((255*a*q+b/2)/b);};
    constexpr int cy=coeff(1,yr);
    constexpr int cb=coeff(2*(k-kb),16*k*cr),cv=coeff(2*(k-kr),16*k*cr);
    constexpr int gu=coeff(2*kb*(k-kb),16LL*cr*k*kg),gv=coeff(2*kr*(k-kr),16LL*cr*k*kg);
    const auto w=_mm256_set1_epi32(int(4-row.vertical+(row.vertical<<16)));
    const auto center=_mm256_setr_epi32(1,1,2,2,3,3,4,4);
    const auto adjacent=row.horizontal?_mm256_setr_epi32(0,2,1,3,2,4,3,5):_mm256_setr_epi32(1,2,2,3,3,4,4,5);
    const auto half=_mm256_set1_epi32(q/2);
    const auto mask=_mm256_set1_epi32(q-1);
    const auto maxval=_mm256_set1_epi32(255);
    row.convert<8,Full,HD>(0,2);
    unsigned x=2;
    for(;x+14<=row.width;x+=8){
        // Load exactly eight chroma samples starting one before this pair.
        auto interpolate=[&](const std::uint16_t* top,const std::uint16_t* bottom){
            auto i=x/2-1;
            auto a=_mm_loadu_si128(reinterpret_cast<const __m128i*>(top+i));
            auto b=_mm_loadu_si128(reinterpret_cast<const __m128i*>(bottom+i));
            auto z=_mm256_set_m128i(_mm_unpackhi_epi16(a,b),_mm_unpacklo_epi16(a,b));
            auto t=_mm256_sub_epi32(_mm256_madd_epi16(z,w),_mm256_set1_epi32(512));
            auto c=_mm256_permutevar8x32_epi32(t,center);
            auto sum=_mm256_add_epi32(c,_mm256_permutevar8x32_epi32(t,adjacent));
            return _mm256_add_epi32(sum,row.horizontal?_mm256_add_epi32(c,c):sum);
        };
        auto u=interpolate(row.u0,row.u1),v=interpolate(row.v0,row.v1);
        auto luma=_mm256_cvtepu16_epi32(_mm_loadu_si128(reinterpret_cast<const __m128i*>(row.y+x)));
        auto mul=[](__m256i a,int b){return _mm256_mullo_epi32(a,_mm256_set1_epi32(b));};
        if constexpr(!Full)luma=_mm256_sub_epi32(luma,_mm256_set1_epi32(16));
        auto base=_mm256_add_epi32(mul(luma,cy),half);
        auto uncertain=_mm256_setzero_si256();
        auto channel=[&](__m256i value){
            auto fraction=_mm256_and_si256(_mm256_add_epi32(value,_mm256_set1_epi32(2176)),mask);
            uncertain=_mm256_or_si256(uncertain,_mm256_cmpgt_epi32(_mm256_set1_epi32(4353),fraction));
            return _mm256_min_epi32(maxval,_mm256_max_epi32(_mm256_setzero_si256(),_mm256_srai_epi32(value,21)));
        };
        auto blue=channel(_mm256_add_epi32(base,mul(u,cb)));
        auto green=channel(_mm256_sub_epi32(base,_mm256_add_epi32(mul(u,gu),mul(v,gv))));
        auto red=channel(_mm256_add_epi32(base,mul(v,cv)));
        auto bg=_mm256_or_si256(blue,_mm256_slli_epi32(green,8));
        auto ra=_mm256_or_si256(_mm256_slli_epi32(red,16),_mm256_set1_epi32(-16777216));
        _mm256_storeu_si256(reinterpret_cast<__m256i*>(row.out+x*4),_mm256_or_si256(bg,ra));
        if(!_mm256_testz_si256(uncertain,uncertain))row.convert<8,Full,HD>(x,x+8);
    }
    row.convert<8,Full,HD>(x);
}
}
void avx2_8bit(const Row& row,bool full,bool hd){
    if(full){
        if(hd)convert<true,true>(row);else convert<true,false>(row);
    }else{
        if(hd)convert<false,true>(row);else convert<false,false>(row);
    }
}
}
