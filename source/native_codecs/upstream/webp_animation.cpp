#include "webp_animation.hpp"
#include <stdexcept>
#include <utility>
namespace cpv {
WebpAnimation decode_webp_animation(std::span<const std::uint8_t> bytes){
    const auto parsed=parse_webp(bytes);
    if(!parsed.animated||parsed.frames.empty())throw std::runtime_error("WebP animation required");
    constexpr std::uint64_t budget=128u*1024u*1024u;
    std::uint64_t retained=0;
    // Reject oversized aggregate decoded data before decoding any frame.
    for(const auto& f:parsed.frames){
        const auto n=std::uint64_t(f.width)*f.height*4;
        if(n>budget-retained)throw std::runtime_error("WebP animation rectangle budget");
        retained+=n;
    }
    WebpAnimation out{parsed.width,parsed.height,parsed.background_bgra,parsed.loop_count,{}};
    out.frames.reserve(parsed.frames.size());
    for(const auto& f:parsed.frames){
        auto im=decode_webp_frame(bytes,f);
        out.frames.push_back({std::move(im),f.x,f.y,f.duration_ms,
                              f.dispose_background,f.no_blend,f.codec,f.alpha_hint});
    }
    return out;
}
}
