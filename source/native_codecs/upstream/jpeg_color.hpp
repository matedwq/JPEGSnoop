#pragma once
#include "build_architecture.hpp"
#include <cstddef>
#include <cstdint>
namespace cpv::jpeg_color {
// Equal-length, nonoverlapping planes; dst has 4*n bytes.
// Full-range JPEG YCbCr -> opaque BGRA, same rounding in both paths.
void scalar(const std::uint8_t* y,const std::uint8_t* cb,const std::uint8_t* cr,std::uint8_t* dst,std::size_t n);
void convert(const std::uint8_t* y,const std::uint8_t* cb,const std::uint8_t* cr,std::uint8_t* dst,std::size_t n);
// Internal kernel: caller must verify CPU/OS AVX2 support.
void avx2_kernel(const std::uint8_t* y,const std::uint8_t* cb,const std::uint8_t* cr,std::uint8_t* dst,std::size_t n);
}
