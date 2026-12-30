#pragma once
#include "bmff.hpp"
#include "bmp.hpp"
#include <memory>
namespace cpv {
bool heif_timed(const BmffFile& file);
bool heif_timed(std::span<const std::uint8_t> bytes);
Image heif_poster(std::span<const std::uint8_t> bytes,std::uint64_t limit,unsigned workers);
class HeifPlayback {
    struct Stream;
    std::unique_ptr<Stream> stream_;
    Image current_;
    std::size_t index_{};
    std::uint64_t plays_{};
    bool ended_{};
    void prepare();
public:
    explicit HeifPlayback(std::span<const std::uint8_t> bytes);
    explicit HeifPlayback(std::vector<std::uint8_t>&& bytes);
    ~HeifPlayback();
    HeifPlayback(HeifPlayback&&) noexcept;
    const Image& image() const noexcept{return current_;}
    std::size_t index() const noexcept{return index_;}
    std::uint64_t completed_plays() const noexcept{return plays_;}
    bool finished() const noexcept{return ended_;}
    std::uint32_t delay_ms() const noexcept;
    bool advance();
};
}
