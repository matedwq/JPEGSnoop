#pragma once
#include "bmp.hpp"
#include <stdexcept>
namespace cpv {
// Preserve the runtime_error interface while distinguishing a proven data
// error from abbreviated streams, unsupported profiles and resource limits.
struct JpegDataError final : std::runtime_error { using std::runtime_error::runtime_error; };
struct JpegProfileError final : std::runtime_error { using std::runtime_error::runtime_error; };
struct JpegLimitError final : std::runtime_error { using std::runtime_error::runtime_error; };
// Native 8-bit Huffman JPEG: SOF0/SOF1 (8-bit samples) sequential single/multiple scans and SOF2 progressive scans.
// Grayscale, RGB/YCbCr, Adobe CMYK/YCCK and named non-Adobe CMYK.
// Returns top-down opaque BGRA; unsupported or malformed input throws.
Image decode_jpeg(std::span<const std::uint8_t> bytes);
// Strict application profile. A nonzero DNL height from the bounded
// marker walk must be confirmed immediately after the first scan.
Image decode_checked_jpeg(std::span<const std::uint8_t> bytes,unsigned lines);
// TIFF baseline segment: explicit container color/sampling and independent global tables.
Image decode_jpeg_tiff(std::span<const std::uint8_t> bytes,std::span<const std::uint8_t> tables,
                       unsigned width,unsigned height,unsigned photo,unsigned hsub,unsigned vsub);
}
