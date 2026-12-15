#include "jpeg_color.hpp"
#include <immintrin.h>
#include <cstring>
namespace cpv::jpeg_color {
namespace {
__m256d load4(const std::uint8_t* p){
    // Exactly four bytes: no alignment assumption or read beyond row end.
    int v;std::memcpy(&v,p,4);
    return _mm256_cvtepi32_pd(_mm_cvtepu8_epi32(_mm_cvtsi32_si128(v)));
}
__m128i round_channel(__m256d x){
    const auto zero=_mm256_setzero_pd();
    x=_mm256_min_pd(_mm256_set1_pd(255.0),_mm256_max_pd(zero,x));
    const auto whole=_mm256_cvttpd_epi32(x);
    const auto frac=_mm256_sub_pd(x,_mm256_cvtepi32_pd(whole));
    const auto mask=_mm256_cmp_pd(frac,_mm256_set1_pd(0.5),_CMP_GE_OQ);
    const auto inc=_mm256_cvttpd_epi32(_mm256_and_pd(mask,_mm256_set1_pd(1.0)));
    return _mm_add_epi32(whole,inc);
}
}
void avx2_kernel(const std::uint8_t* y,const std::uint8_t* cb,const std::uint8_t* cr,std::uint8_t* dst,std::size_t n){
    const auto center=_mm256_set1_pd(128.0);
    const auto bc=_mm256_set1_pd(1.772),gc1=_mm256_set1_pd(0.344136),gc2=_mm256_set1_pd(0.714136),rc=_mm256_set1_pd(1.402);
    const auto alpha=_mm_set1_epi32(-16777216);
    std::size_t i=0;
    for(;n-i>=4;i+=4){
        const auto l=load4(y+i),b=_mm256_sub_pd(load4(cb+i),center),r=_mm256_sub_pd(load4(cr+i),center);
        const auto blue=round_channel(_mm256_add_pd(l,_mm256_mul_pd(bc,b)));
        const auto green=round_channel(_mm256_sub_pd(_mm256_sub_pd(l,_mm256_mul_pd(gc1,b)),_mm256_mul_pd(gc2,r)));
        const auto red=round_channel(_mm256_add_pd(l,_mm256_mul_pd(rc,r)));
        const auto bgra=_mm_or_si128(alpha,_mm_or_si128(blue,_mm_or_si128(_mm_slli_epi32(green,8),_mm_slli_epi32(red,16))));
        _mm_storeu_si128(reinterpret_cast<__m128i*>(dst+4*i),bgra);
    }
    _mm256_zeroupper();
    if(i<n)scalar(y+i,cb+i,cr+i,dst+4*i,n-i);
}
}
