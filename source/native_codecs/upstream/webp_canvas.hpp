#pragma once
#include "webp_animation.hpp"
namespace cpv {
// Viewer compatibility policy: transparent-black canvas and disposal.
// ANIM background remains available as metadata, not baked into alpha.
class WebpCanvas {
public:
    WebpCanvas(unsigned width,unsigned height);
    const Image& image() const noexcept{return canvas_;}
    const Image& show(const WebpAnimationFrame& frame);
    void reset() noexcept;
private:
    Image canvas_;
    unsigned x_{},y_{},w_{},h_{};
    bool first_=true,pending_=false,independent_=false;
};
}
