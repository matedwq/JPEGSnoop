#pragma once
#include "webp_alpha.hpp"
namespace cpv {
struct WebpAnimationFrame {
    Image image; // straight BGRA rectangle, not composited
    std::uint32_t x{},y{},duration_ms{};
    bool dispose_background{},no_blend{};
    WebpCodec codec{};
    bool alpha_hint{}; // bitstream feature used for independent full-frame optimization
};
struct WebpAnimation {
    std::uint32_t width{},height{};
    std::array<std::uint8_t,4> background_bgra{};
    std::uint16_t loop_count{}; // total plays; zero infinite
    std::vector<WebpAnimationFrame> frames;
};
// Decode all rectangles with a 128 MiB retained raster budget.
// Raw timing is preserved; presentation policy and canvas are separate.
WebpAnimation decode_webp_animation(std::span<const std::uint8_t> bytes);
}
