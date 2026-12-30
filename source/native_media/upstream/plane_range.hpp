#pragma once
#include "build_architecture.hpp"
#include "decode_policy.hpp"
#include <algorithm>
#include <cstdint>
#include <span>
#if defined(CPV_ARM64)
#include "arch/arm64/neon.hpp"
#elif defined(CPV_AMD64)
#include <emmintrin.h>
#endif

namespace cpv {
// Keep validation at every codec boundary, including disabled filters.
// Accumulate two independent vectors so only the tail needs scalar checks.
inline bool plane_exceeds(std::span<const std::uint16_t> samples,unsigned maximum){
    if(maximum>=65535)return false;
    if(!decode_policy.scalar&&samples.size()>=32){
#if defined(CPV_ARM64)
        auto a=vdupq_n_u16(0),b=a;
        while(samples.size()>=16){
            a=vmaxq_u16(a,vld1q_u16(samples.data()));
            b=vmaxq_u16(b,vld1q_u16(samples.data()+8));
            samples=samples.subspan(16);
        }
        std::uint16_t peaks[8];
        vst1q_u16(peaks,vmaxq_u16(a,b));
        for(auto v:peaks)if(v>maximum)return true;
#elif defined(CPV_AMD64)
        const auto limit=_mm_set1_epi16(static_cast<short>(maximum));
        auto a=_mm_setzero_si128(),b=a;
        while(samples.size()>=16){
            auto p=reinterpret_cast<const __m128i*>(samples.data());
            a=_mm_or_si128(a,_mm_subs_epu16(_mm_loadu_si128(p),limit));
            b=_mm_or_si128(b,_mm_subs_epu16(_mm_loadu_si128(p+1),limit));
            samples=samples.subspan(16);
        }
        const auto zeros=_mm_cmpeq_epi8(_mm_or_si128(a,b),_mm_setzero_si128());
        if(_mm_movemask_epi8(zeros)!=0xffff)return true;
#endif
    }
    return std::any_of(samples.begin(),samples.end(),[&](auto v){return v>maximum;});
}
}
