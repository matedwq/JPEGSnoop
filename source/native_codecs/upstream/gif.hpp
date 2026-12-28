#pragma once
#include "bmp.hpp"
#include <array>
#include <optional>
#include <stdexcept>
namespace cpv {
enum class GifDispose : std::uint8_t {unspecified=0,keep=1,background=2,previous=3};
struct GifFrame {
    Image image; // Straight BGRA8 rectangle, not composited.
    std::uint32_t x{},y{};
    std::uint16_t delay_cs{};
    GifDispose dispose{};
    bool user_input{};
    std::optional<std::uint8_t> transparent_index;
};
struct Gif {
    std::uint32_t width{},height{};
    std::optional<std::array<std::uint8_t,4>> background;
    // Raw NETSCAPE/ANIMEXTS loop field: absent, zero, and nonzero distinct.
    // Nonzero counts denote additional repeats after the initial play.
    std::optional<std::uint16_t> loop_count;
    std::vector<GifFrame> frames;
};
std::vector<std::uint8_t> decode_gif_lzw(std::span<const std::uint8_t> bytes,unsigned minimum_code_size,std::size_t expected);
Gif decode_gif(std::span<const std::uint8_t> bytes);

// Synchronous, in file order. The borrowed screen contains just the current
// rectangle. A later error invalidates the stream, even after earlier calls.
struct GifFrameSink {
    virtual ~GifFrameSink() = default;
    virtual void on_frame(const Gif& screen) = 0;
};
void visit_gif(std::span<const std::uint8_t> bytes,GifFrameSink& sink);
struct GifDataAfterEnd : std::runtime_error {
    GifDataAfterEnd() : std::runtime_error("GIF image data after LZW end code") {}
};
}
