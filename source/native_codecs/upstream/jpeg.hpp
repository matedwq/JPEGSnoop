#pragma once
#include "bmp.hpp"
namespace cpv {
// Native 8-bit Huffman JPEG: SOF0/SOF1 (8-bit samples) sequential single/multiple scans and SOF2 progressive scans.
// Grayscale, RGB/YCbCr, Adobe CMYK/YCCK and named non-Adobe CMYK.
// Returns top-down opaque BGRA; unsupported or malformed input throws.
Image decode_jpeg(std::span<const std::uint8_t> bytes);
// TIFF baseline segment: explicit container color/sampling and independent global tables.
Image decode_jpeg_tiff(std::span<const std::uint8_t> bytes,std::span<const std::uint8_t> tables,
                       unsigned width,unsigned height,unsigned photo,unsigned hsub,unsigned vsub);
}
