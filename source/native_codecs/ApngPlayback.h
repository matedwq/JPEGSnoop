// Ordered APNG playback shared by the streaming validator and frame replay.
// GPL-2.0-or-later.
#pragma once
#include "upstream/apng_canvas.hpp"
#include <stdexcept>

namespace jpegsnoop::codecs::detail {

// The caller supplies one decoded rectangle at a time. A separate default
// image is never supplied here. Zero means unlimited plays, not zero frames.
class ApngPlayback {
    cpv::ApngCanvas canvas_;
    std::uint32_t frames_, plays_, next_ = 0;
    std::uint64_t completed_ = 0;
public:
    ApngPlayback(std::uint32_t width, std::uint32_t height,
                 std::uint32_t frames, std::uint32_t plays)
        : canvas_(width, height), frames_(frames), plays_(plays) {
        if (!frames || plays > 0x7fffffffu) throw std::invalid_argument("APNG play count");
    }
    bool finished() const noexcept { return plays_ && completed_ >= plays_; }
    std::uint64_t completed_plays() const noexcept { return completed_; }
    const cpv::Image& image() const noexcept { return canvas_.image(); }

    // Clear on entry to a new play, never on exit from the last frame.
    // Leave the displayed frame intact even if its disposal was PREVIOUS.
    const cpv::Image& show(std::uint32_t index, const cpv::ApngFrame& frame) {
        if (finished() || index != next_) throw std::logic_error("APNG playback order");
        if (!next_ && completed_) canvas_.reset();
        const auto& displayed = canvas_.show(frame);
        if (++next_ == frames_) {
            next_ = 0;
            ++completed_;
        }
        return displayed;
    }
};

} // namespace jpegsnoop::codecs::detail
