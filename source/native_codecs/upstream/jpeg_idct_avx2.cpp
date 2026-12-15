#include "jpeg_idct.hpp"
#include <immintrin.h>
namespace cpv::jpeg_idct {
// Separate AVX2 translation unit. Each vector lane represents a distinct
// output x. Preserve the scalar accumulation order; no FMA contraction.
Samples avx2_kernel(const Block& c,const Basis& a){
    alignas(32) double tmp[8][8]{};
    for(unsigned v=0;v<8;++v){
        auto lo=_mm256_setzero_pd(),hi=_mm256_setzero_pd();
        for(unsigned u=0;u<8;++u){
            auto coeff=_mm256_set1_pd(static_cast<double>(c[v*8+u]));
            lo=_mm256_add_pd(lo,_mm256_mul_pd(_mm256_loadu_pd(a[u].data()),coeff));
            hi=_mm256_add_pd(hi,_mm256_mul_pd(_mm256_loadu_pd(a[u].data()+4),coeff));
        }
        _mm256_store_pd(tmp[v],lo);_mm256_store_pd(tmp[v]+4,hi);
    }
    Samples result{};
    const auto zero=_mm256_setzero_pd(),max=_mm256_set1_pd(255.0);
    const auto quarter=_mm256_set1_pd(0.25),bias=_mm256_set1_pd(128.0),half=_mm256_set1_pd(0.5);
    for(unsigned y=0;y<8;++y){
        auto lo=zero,hi=zero;
        for(unsigned v=0;v<8;++v){
            auto coeff=_mm256_set1_pd(a[v][y]);
            lo=_mm256_add_pd(lo,_mm256_mul_pd(coeff,_mm256_load_pd(tmp[v])));
            hi=_mm256_add_pd(hi,_mm256_mul_pd(coeff,_mm256_load_pd(tmp[v]+4)));
        }
        auto round=[&](__m256d x){
            x=_mm256_add_pd(bias,_mm256_mul_pd(x,quarter));
            x=_mm256_min_pd(max,_mm256_max_pd(zero,x));
            // Use integer truncation after adding half. For nonnegative
            // samples, handle a rounded-up half boundary by exact comparison.
            auto truncated=_mm256_cvttpd_epi32(x);
            auto frac=_mm256_sub_pd(x,_mm256_cvtepi32_pd(truncated));
            auto mask=_mm256_cmp_pd(frac,half,_CMP_GE_OQ);
            auto inc=_mm256_cvttpd_epi32(_mm256_and_pd(mask,_mm256_set1_pd(1.0)));
            return _mm_add_epi32(truncated,inc);
        };
        auto ints=_mm256_inserti128_si256(_mm256_castsi128_si256(round(lo)),round(hi),1);
        alignas(32) int row[8];_mm256_store_si256(reinterpret_cast<__m256i*>(row),ints);
        for(unsigned x=0;x<8;++x)result[y*8+x]=static_cast<std::uint8_t>(row[x]);
    }
    _mm256_zeroupper();return result;
}
}
