#pragma once
#include "apng.hpp"
namespace cpv {
// Stateful, straight BGRA8 animation canvas. Call show in frame order.
// The displayed frame remains intact until the next show/reset.
class ApngCanvas {
public:
    ApngCanvas(std::uint32_t width,std::uint32_t height);
    const Image& show(const ApngFrame& frame);
    const Image& image() const noexcept{return canvas_;}
    void reset() noexcept;
private:
    Image canvas_;
    std::uint32_t x_{},y_{},w_{},h_{};
    ApngDispose pending_=ApngDispose::none;
    std::vector<std::uint8_t> previous_;
    void dispose() noexcept;
};
}
