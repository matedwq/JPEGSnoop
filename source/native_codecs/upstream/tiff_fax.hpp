#pragma once
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
// TIFF CCITT 2/3/4, packed output in MSB-first order irrespective of
// the compressed bit order. Zero/one samples are photometric-independent.
std::vector<std::uint8_t> decode_tiff_fax(std::span<const std::uint8_t> data,
    unsigned width,unsigned rows,unsigned compression,unsigned options,unsigned fill);
}
