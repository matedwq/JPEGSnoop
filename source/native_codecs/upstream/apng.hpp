#pragma once
#include "bmp.hpp"
#include <cstdint>
#include <vector>
namespace cpv {
enum class ApngDispose : std::uint8_t {none=0,background=1,previous=2};
enum class ApngBlend : std::uint8_t {source=0,over=1};
struct ApngFrame {
    Image image; // Straight BGRA8 rectangle; not a composited canvas.
    std::uint32_t x{},y{};
    std::uint16_t delay_num{},delay_den{}; // Zero denominator normalized to 100.
    ApngDispose dispose{};
    ApngBlend blend{};
};
struct Apng {
    std::uint32_t width{},height{},plays{}; // plays=0 means infinite.
    bool default_is_frame{};
    Image poster; // Default image only if separate from animation.
    std::vector<ApngFrame> frames;
};
// Strict structure and rectangle decode. No playback or compositing.
// Maximum 4096 frames and 128 MiB retained decoded rectangle/poster bytes.
// Signature/chunk sniff only; full validation is performed by decode_apng.
bool has_apng_control(std::span<const std::uint8_t> bytes) noexcept;
Apng decode_apng(std::span<const std::uint8_t> bytes);

// Synchronous in file order. The metadata contains no retained rasters.
// Borrowed pixels expire on return. A later error still fails the stream.
struct ApngFrameSink {
    virtual ~ApngFrameSink() = default;
    virtual void on_poster(const Apng& info,const Image& poster) = 0;
    virtual void on_frame(const Apng& info,const ApngFrame& frame) = 0;
};
void visit_apng(std::span<const std::uint8_t> bytes,ApngFrameSink& sink);
}
