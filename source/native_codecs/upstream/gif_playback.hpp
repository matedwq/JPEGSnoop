#pragma once
#include "gif.hpp"
namespace cpv {
class GifCanvas {
public:
    explicit GifCanvas(const Gif& gif);
    const Image& image() const noexcept{return canvas_;}
    const Image& show(const GifFrame& frame);
    void reset() noexcept;
private:
    using Pixel=std::array<std::uint8_t,4>;
    Image canvas_;
    Pixel initial_{},background_{},clear_{};
    std::uint32_t x_{},y_{},w_{},h_{};
    GifDispose pending_=GifDispose::unspecified;
    std::vector<std::uint8_t> previous_;
    void dispose() noexcept;
};
class GifPlayback {
public:
    explicit GifPlayback(Gif gif);
    const Image& image() const noexcept{return canvas_.image();}
    std::size_t index() const noexcept{return index_;}
    std::uint64_t completed_plays() const noexcept{return completed_;}
    bool finished() const noexcept{return finished_;}
    std::uint32_t delay_ms() const noexcept;
    bool advance();
private:
    Gif gif_;
    GifCanvas canvas_;
    std::size_t index_{};
    std::uint64_t completed_{};
    bool finished_{};
};
}
