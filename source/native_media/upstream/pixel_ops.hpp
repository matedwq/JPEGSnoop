#pragma once
#include "build_architecture.hpp"
#include <cstddef>
#include <cstdint>

namespace cpv::pixel_ops {
// Feature bits can be masked independently by a hypervisor. XGETBV is
// legal only when XSAVE and OSXSAVE are both advertised.
struct Features {
    bool sse2, ssse3, sse41, avx2, fma3, bmi2, avx512;
    bool neon=false;
};
constexpr Features capabilities(unsigned d1,unsigned c1,unsigned b7,unsigned xcr0) noexcept {
    const bool sse2=(d1&(1u<<26))!=0;
    const bool xmm=sse2 && (c1&(1u<<9));
    const bool ymm=xmm && (c1&0x1c000000u)==0x1c000000u && (xcr0&6)==6;
    const bool avx2=ymm && (c1&(1u<<19)) && (b7&32u);
    return {sse2,xmm,xmm && (c1&(1u<<19)),avx2,ymm && (c1&(1u<<12)),
            (b7&256u)!=0,avx2 && (xcr0&0xe6)==0xe6 && (b7&0x40010000u)==0x40010000u};
}
const Features& features() noexcept;
void expand_mono(const std::uint8_t* src,std::uint8_t* dst,std::size_t pixels) noexcept;
void expand24(const std::uint8_t* src,std::uint8_t* dst,std::size_t pixels,bool rgb) noexcept;
#ifdef CPV_ARM64
void png_sub_bgra(const std::uint8_t* src,std::uint8_t* row,std::uint8_t* dst,std::size_t bytes,unsigned step) noexcept;
#endif
void sub_filter(const std::uint8_t* src,std::uint8_t* dst,std::size_t bytes,unsigned step) noexcept;
enum class Isa { scalar,ssse3,avx2,avx512,neon };
enum class Op { swap_rb,premultiply,white_canvas,black_canvas };
Isa best() noexcept;
// Straight BGRA input, except RGBA for swap_rb. In-place operation allowed.
// n counts pixels. Explicit dispatch is also used by the scalar parity test.
void convert(const std::uint8_t* src,std::uint8_t* dst,std::size_t n,Op op,Isa isa=best()) noexcept;
}
