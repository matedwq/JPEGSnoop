#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>
#include <vector>
#include <stdexcept>

namespace cpv {
struct WebpDataError final : std::runtime_error { using std::runtime_error::runtime_error; };
struct WebpProfileError final : std::runtime_error { using std::runtime_error::runtime_error; };
struct WebpLimitError final : std::runtime_error { using std::runtime_error::runtime_error; };
enum class WebpCodec : std::uint8_t { vp8, vp8l };
// Offsets are relative to the original immutable input. No owned bitstream copies.
struct WebpRange { std::size_t offset{},size{}; };
struct WebpFrame {
    std::uint32_t x{},y{},width{},height{},duration_ms{};
    bool dispose_background{},no_blend{},alpha_hint{};
    WebpCodec codec{};
    WebpRange image;
    std::optional<WebpRange> alpha;
};
struct WebpContainer {
    std::uint32_t width{},height{};
    bool extended{},animated{},alpha_flag{};
    std::array<std::uint8_t,4> background_bgra{};
    std::uint16_t loop_count{}; // WebP total plays; 0 infinite.
    std::optional<WebpRange> icc,exif,xmp;
    std::vector<WebpFrame> frames;
};
bool has_webp_signature(std::span<const std::uint8_t> bytes) noexcept;
// Structural qualification only; compressed entropy/pixels are not validated.
WebpContainer parse_webp(std::span<const std::uint8_t> bytes);
}
