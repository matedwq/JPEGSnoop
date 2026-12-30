// GPL-2.0-or-later. ARM64 Advanced SIMD implementation of VP8 4:2:0 color.
#include "upstream/webp_vp8.hpp"
#if defined(_MSC_VER) && !defined(__clang__)
#include <arm64_neon.h>
#else
#include <arm_neon.h>
#endif

namespace cpv::detail {
namespace {
using Byte = std::uint8_t;
uint16x8_t vertical(const Byte* a,const Byte* b) noexcept {
    return vmlaq_n_u16(vmovl_u8(vld1_u8(b)),vmovl_u8(vld1_u8(a)),3);
}
uint8x16_t interpolate(const Byte* a,const Byte* b) noexcept {
    const auto left = vertical(a,b);
    const auto right = vertical(a+1,b+1);
    const auto odd = vrshrn_n_u16(vmlaq_n_u16(right,left,3),4);
    const auto even = vrshrn_n_u16(vmlaq_n_u16(left,right,3),4);
    const auto pair = vzip_u8(odd,even);
    return vcombine_u8(pair.val[0],pair.val[1]);
}
uint16x8_t scaled(uint16x8_t v,std::uint16_t coefficient) noexcept {
    const auto lo = vshrn_n_u32(vmull_n_u16(vget_low_u16(v),coefficient),8);
    const auto hi = vshrn_n_u32(vmull_n_u16(vget_high_u16(v),coefficient),8);
    return vcombine_u16(lo,hi);
}
void store(Byte* out,uint8x8_t y,uint8x8_t u,uint8x8_t v) noexcept {
    const auto luma = scaled(vmovl_u8(y),19077);
    const auto cb = vmovl_u8(u);
    const auto cr = vmovl_u8(v);
    // All three unsigned sums fit uint16. Floor negative results at zero.
    const auto blue = vqsubq_u16(vaddq_u16(luma,scaled(cb,33050)),vdupq_n_u16(17685));
    const auto green = vqsubq_u16(vaddq_u16(luma,vdupq_n_u16(8708)),
                                  vaddq_u16(scaled(cb,6419),scaled(cr,13320)));
    const auto red = vqsubq_u16(vaddq_u16(luma,scaled(cr,26149)),vdupq_n_u16(14234));
    uint8x8x4_t bgra{};
    bgra.val[0] = vqshrn_n_u16(blue,6);
    bgra.val[1] = vqshrn_n_u16(green,6);
    bgra.val[2] = vqshrn_n_u16(red,6);
    bgra.val[3] = vdup_n_u8(255);
    vst4_u8(out,bgra);
}
}
void vp8_blocks(unsigned n,const Byte* y,const Byte* u,const Byte* u2,
                const Byte* v,const Byte* v2,Byte* out) noexcept {
    for (unsigned i=0;i<n;++i) {
        const auto cb = interpolate(u+8*i,u2+8*i);
        const auto cr = interpolate(v+8*i,v2+8*i);
        store(out+64*i,vld1_u8(y+16*i),vget_low_u8(cb),vget_low_u8(cr));
        store(out+64*i+32,vld1_u8(y+16*i+8),vget_high_u8(cb),vget_high_u8(cr));
    }
}
} // namespace cpv::detail
