#pragma once
#include "av1_coeff_scan.hpp"
namespace cpv {
// Unsigned, pre-Golomb coefficients in coded raster order. Level 15 is
// a sentinel for Golomb expansion during the subsequent forward sign pass.
struct Av1CoeffLevels {
    unsigned tx_size{},tx_type{},eob{};
    std::vector<std::uint8_t> levels;
};
unsigned av1_coeff_base_context(unsigned tx_size,unsigned tx_type,std::span<const std::uint8_t> levels,unsigned pos);
unsigned av1_coeff_br_context(unsigned tx_size,unsigned tx_type,std::span<const std::uint8_t> levels,unsigned pos);
unsigned av1_coeff_eob_context(unsigned tx_size,unsigned scan_index);
class Av1CoeffLevelCdfs {
    std::array<std::array<std::array<std::array<std::uint16_t,4>,4>,2>,5> eob_{};
    std::array<std::array<std::array<std::array<std::uint16_t,5>,42>,2>,5> base_{};
    std::array<std::array<std::array<std::array<std::uint16_t,5>,21>,2>,5> br_{};
public:
    explicit Av1CoeffLevelCdfs(unsigned base_q);
    Av1CoeffLevels read(Av1RangeDecoder&,unsigned tx_size,unsigned tx_type,unsigned plane,unsigned eob);
    const auto& eob_rows()const noexcept{return eob_;}
    const auto& base_rows()const noexcept{return base_;}
    const auto& br_rows()const noexcept{return br_;}
};
}
