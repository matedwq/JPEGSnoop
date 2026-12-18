#pragma once
#include "bmp.hpp"
namespace cpv {
// First IFD of classic TIFF/BigTIFF, II/MM, uncompressed/PackBits/LZW/DEFLATE strips/tiles, chunky/planar
// grayscale 1/2/4/8/16-bit, indexed 1/2/4/8-bit, RGB/CMYK 8/16-bit (CMYK unprofiled),
// orientation 1–8. Unsigned samples, straight BGRA8; explicit associated/
// unassociated alpha for 8/16-bit RGB or grayscale (WhiteIsZero straight only).
// Predictor 2 for LZW/DEFLATE 8/16-bit; DEFLATE block output <=64 MiB.
// BigTIFF uses checked 64-bit offsets/counts; input still <=256 MiB.
// Compression7 baseline JPEG (gray/RGB/CMYK chunky/planar; chunky YCbCr), shared JPEGTables.
// CCITT 2/3/4 bilevel, Group3 1D/mixed2D and Group4 2D, both FillOrder values.
// FillOrder1/2 normalized at raw block boundary; fax handles bits, JPEG unchanged.
// Unsupported layouts are explicitly rejected; signature dispatch via decode_image.
Image decode_tiff(std::span<const std::uint8_t> bytes);
}
