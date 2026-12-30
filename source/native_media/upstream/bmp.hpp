#pragma once
#include "build_architecture.hpp"
#include <cstdint>
#include <span>
#include <vector>
#if defined(CPV_ARM64)
#include "arch/arm64/neon.hpp"
#else
#include <emmintrin.h>
#endif
namespace cpv {
struct Image {
    std::uint32_t width{}, height{};
    // Top-down straight BGRA. BI_RGB is opaque. Explicit bitfield alpha is preserved.
    std::vector<std::uint8_t> pixels;
};
// Read only complete vectors and
// reduce the four alpha bytes without making assumptions about RGB.
inline bool has_transparency(const Image& image) noexcept{
    auto p=image.pixels.data();
    std::size_t n=image.pixels.size();
#if defined(CPV_ARM64)
#include "arch/arm64/alpha.inc"
#elif !defined(CPV_ICON_HOST)
#include "arch/amd64/alpha.inc"
#endif
    for(std::size_t i=3;i<n;i+=4)if(p[i]!=255)return true;
    return false;
}
// Recovery is restricted to display and shell paths. Embedded assets stay strict.
Image decode_bmp_for_display(std::span<const std::uint8_t> bytes,bool& partial);
Image decode_bmp(std::span<const std::uint8_t> bytes);
}
