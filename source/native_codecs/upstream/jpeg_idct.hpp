#pragma once
#include "build_architecture.hpp"
#include <array>
#include <cstdint>
namespace cpv::jpeg_idct {
using Block=std::array<int,64>;
using Samples=std::array<std::uint8_t,64>;
using Basis=std::array<std::array<double,8>,8>;
const Basis& basis();
bool avx2_available() noexcept;
Samples scalar(const Block& c);
Samples transform(const Block& c);
// Internal kernel, called only after CPUID/XGETBV verification.
// Input basis is transposed: [frequency][sample].
Samples avx2_kernel(const Block& c,const Basis& transposed);
}
