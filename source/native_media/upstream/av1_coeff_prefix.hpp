#pragma once
#include "av1_coeff_scan.hpp"
namespace cpv {
struct Av1CoeffNeighbor {
    unsigned level{},dc{}; // cumulative absolute level, DC category 0..2
};
struct Av1CoeffContext {
    unsigned tx_size{},plane{},block_width{},block_height{}; // plane pixels
    std::span<const Av1CoeffNeighbor> above,left; // visible edge only, in 4x4 units
};
unsigned av1_all_zero_context(const Av1CoeffContext&);
unsigned av1_intra_tx_set(unsigned tx_size,bool reduced);
unsigned av1_chroma_tx_type(unsigned tx_size,bool reduced,bool lossless,unsigned uv_mode);
unsigned av1_inter_tx_set(unsigned tx_size,bool reduced);
unsigned av1_inter_chroma_tx_type(unsigned tx_size,bool reduced,bool lossless,unsigned luma_type);
class Av1CoeffPrefixCdfs {
    std::array<std::array<std::array<std::uint16_t,3>,13>,5> zero_{};
    std::array<std::array<std::array<std::uint16_t,8>,13>,2> set1_{};
    std::array<std::array<std::array<std::uint16_t,6>,13>,3> set2_{};
    std::array<std::array<std::uint16_t,17>,2> inter1_{};
    std::array<std::uint16_t,13> inter2_{};
    std::array<std::array<std::uint16_t,3>,4> inter3_{};
    Av1EobCdfs eob_;
public:
    explicit Av1CoeffPrefixCdfs(unsigned base_q);
    bool all_zero(Av1RangeDecoder&,const Av1CoeffContext&);
    // effective syntax Q supplied by caller (base Q or segmented get_qindex).
    // filter_mode -1 means absent. No transform type symbol when Q=0.
    unsigned luma_type(Av1RangeDecoder&,unsigned tx_size,bool reduced,unsigned syntax_q,unsigned y_mode,int filter_mode);
    unsigned inter_luma_type(Av1RangeDecoder&,unsigned tx_size,bool reduced,unsigned syntax_q);
    const auto& inter1_rows()const noexcept{return inter1_;}
    const auto& inter2_row()const noexcept{return inter2_;}
    const auto& inter3_rows()const noexcept{return inter3_;}
    unsigned eob(Av1RangeDecoder& d,unsigned sz,unsigned type,unsigned plane){return eob_.read(d,sz,type,plane);}
    const auto& zero_rows()const noexcept{return zero_;}
    const auto& set1_rows()const noexcept{return set1_;}
    const auto& set2_rows()const noexcept{return set2_;}
};
struct Av1CoeffPrefix {bool all_zero{};unsigned tx_type{},eob{};};
// Only intra transforms in independently displayed keyframes; caller handles
// block skip, neighbor state and syntax Q, then remaining coefficient syntax.
Av1CoeffPrefix read_av1_coeff_prefix(Av1RangeDecoder&,Av1CoeffPrefixCdfs&,const Av1CoeffContext&,bool reduced,bool lossless,unsigned syntax_q,unsigned y_mode,int filter_mode,unsigned uv_mode);
}
