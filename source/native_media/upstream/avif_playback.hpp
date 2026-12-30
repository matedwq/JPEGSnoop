#pragma once
#include "bmp.hpp"
#include <memory>
namespace cpv {
enum class AvifKind { none,still,sequence };
AvifKind avif_kind(std::span<const std::uint8_t>);
class AvifPlayback {
    struct Stream;
    std::unique_ptr<Stream> stream_;
    std::vector<Image> frames_;
    void prefetch();
    std::vector<unsigned> delays_;
    std::size_t current_{};
    std::uint64_t loops_{};
    std::uint64_t plays_{1};
    bool done_{};

    AvifPlayback(std::span<const std::uint8_t>,std::vector<std::uint8_t>*);
  public:
    explicit AvifPlayback(std::vector<std::uint8_t>&&);
    explicit AvifPlayback(std::span<const std::uint8_t>);
    AvifPlayback(AvifPlayback&&) noexcept;
    AvifPlayback& operator=(AvifPlayback&&) noexcept;
    ~AvifPlayback();
    const Image &image() const noexcept { return frames_[stream_?0:current_]; }
    auto index() const noexcept { return current_; }
    auto completed_plays() const noexcept { return loops_; }
    bool finished() const noexcept { return done_; }
    auto delay_ms() const noexcept { return delays_[current_]; }
    bool advance();
};
} // namespace cpv
