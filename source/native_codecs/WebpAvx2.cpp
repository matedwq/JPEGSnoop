// GPL-2.0-or-later. Full VP8 4:2:0 row groups after the scalar left edge.
#include "upstream/webp_vp8.hpp"
#include <immintrin.h>

namespace cpv::detail {
namespace {
using Byte = std::uint8_t;
__m128i vertical(const Byte* a,const Byte* b) noexcept {
    const auto x = _mm_cvtepu8_epi16(_mm_loadl_epi64(reinterpret_cast<const __m128i*>(a)));
    const auto y = _mm_cvtepu8_epi16(_mm_loadl_epi64(reinterpret_cast<const __m128i*>(b)));
    return _mm_add_epi16(_mm_add_epi16(x,y),_mm_slli_epi16(x,1));
}
__m256i interpolate(const Byte* a,const Byte* b) noexcept {
    const auto left = vertical(a,b);
    const auto right = vertical(a+1,b+1);
    const auto sum = _mm_add_epi16(_mm_add_epi16(left,right),_mm_set1_epi16(8));
    const auto odd = _mm_srli_epi16(_mm_add_epi16(sum,_mm_slli_epi16(left,1)),4);
    const auto even = _mm_srli_epi16(_mm_add_epi16(sum,_mm_slli_epi16(right,1)),4);
    return _mm256_set_m128i(_mm_unpackhi_epi16(odd,even),_mm_unpacklo_epi16(odd,even));
}
__m256i scaled(__m256i v,short coefficient) noexcept {
    // Upper unsigned half of ((v << 8) * k) implements floor(v*k/256).
    return _mm256_mulhi_epu16(_mm256_slli_epi16(v,8),_mm256_set1_epi16(coefficient));
}
__m128i clipped(__m256i value) noexcept {
    const auto fixed = _mm256_srai_epi16(value,6);
    return _mm_packus_epi16(_mm256_castsi256_si128(fixed),_mm256_extracti128_si256(fixed,1));
}
void write(Byte* out,__m128i a,__m128i b) noexcept {
    _mm_storeu_si128(reinterpret_cast<__m128i*>(out),_mm_unpacklo_epi16(a,b));
    _mm_storeu_si128(reinterpret_cast<__m128i*>(out+16),_mm_unpackhi_epi16(a,b));
}
}
#if defined(_MSC_VER)
__declspec(noinline)
#else
__attribute__((noinline))
#endif
void vp8_blocks(unsigned n,const Byte* y,const Byte* u,const Byte* u2,
                const Byte* v,const Byte* v2,Byte* out) noexcept {
    const auto alpha = _mm_set1_epi8(-1);
    for (unsigned i=0;i<n;++i) {
        const auto luma = scaled(_mm256_cvtepu8_epi16(
            _mm_loadu_si128(reinterpret_cast<const __m128i*>(y+16*i))),19077);
        const auto cb = interpolate(u+8*i,u2+8*i);
        const auto cr = interpolate(v+8*i,v2+8*i);
        // 33050 has the bit pattern of signed -32486. Subtract the bias
        // before adding luma. Saturation at 32767 already implies clipped 255.
        const auto blue = clipped(_mm256_adds_epi16(luma,
            _mm256_sub_epi16(scaled(cb,-32486),_mm256_set1_epi16(17685))));
        const auto red = clipped(_mm256_add_epi16(luma,
            _mm256_sub_epi16(scaled(cr,26149),_mm256_set1_epi16(14234))));
        const auto green = clipped(_mm256_sub_epi16(_mm256_add_epi16(luma,_mm256_set1_epi16(8708)),
            _mm256_add_epi16(scaled(cb,6419),scaled(cr,13320))));
        write(out+64*i,_mm_unpacklo_epi8(blue,green),_mm_unpacklo_epi8(red,alpha));
        write(out+64*i+32,_mm_unpackhi_epi8(blue,green),_mm_unpackhi_epi8(red,alpha));
    }
}
} // namespace cpv::detail
