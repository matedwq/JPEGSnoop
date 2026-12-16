#pragma once
#include "build_architecture.hpp"
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
struct Image {
    std::uint32_t width{}, height{};
    // Top-down straight BGRA. BMP alpha is opaque; PNG preserves source alpha.
    std::vector<std::uint8_t> pixels;
};
Image decode_bmp(std::span<const std::uint8_t> bytes);
}
