#include "bmp.hpp"
#include <stdexcept>
#include <limits>
namespace cpv {
Image decode_bmp(std::span<const std::uint8_t> b) {
    auto fail = [] { throw std::runtime_error("Unsupported or malformed BMP"); };
    auto u16 = [&](std::size_t p) -> std::uint32_t {
        return std::uint32_t(b[p]) | (std::uint32_t(b[p+1]) << 8);
    };
    auto u32 = [&](std::size_t p) -> std::uint32_t {
        return u16(p) | (u16(p+2) << 16);
    };
    if (b.size() < 54 || b[0] != 'B' || b[1] != 'M') fail();
    const auto offset = u32(10), dib = u32(14), w = u32(18), rawh = u32(22);
    const auto depth = u16(28);
    if (dib < 40 || std::uint64_t(dib)+14 > offset || offset > b.size()
        || !w || w > 0x7fffffffu || !rawh || rawh == 0x80000000u
        || u16(26) != 1 || (depth != 24 && depth != 32) || u32(30) != 0) fail();
    const bool top = (rawh & 0x80000000u) != 0;
    const auto h = top ? 0u - rawh : rawh;
    const std::uint64_t stride = ((std::uint64_t(w)*depth + 31)/32)*4;
    // Initial safety budget: 256 MiB decoded image. Larger/tiled images later.
    const std::uint64_t pixels = std::uint64_t(w)*h;
    if (pixels > (256ull*1024*1024)/4 || stride > (b.size()-offset)/h) fail();
    Image out{w,h, std::vector<std::uint8_t>(static_cast<std::size_t>(pixels*4))};
    for (std::uint32_t y=0; y<h; ++y) {
        const auto* src = b.data()+offset+static_cast<std::size_t>(stride*(top?y:h-1-y));
        auto* dst = out.pixels.data()+std::size_t(y)*w*4;
        for (std::uint32_t x=0; x<w; ++x, src+=depth/8, dst+=4) {
            dst[0]=src[0]; dst[1]=src[1]; dst[2]=src[2]; dst[3]=255;
        }
    }
    return out;
}
}
