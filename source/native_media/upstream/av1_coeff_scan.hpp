#pragma once
#include "av1_range.hpp"
#include <array>
#include <vector>
namespace cpv {
// AV1 transform type numbers (DCT_DCT=0, IDTX=9, V_DCT=10 etc.).
enum class Av1TxClass : unsigned { two_d,vertical,horizontal };
struct Av1CoeffGeometry {
    unsigned width{},height{},coded_width{},coded_height{},count{},size_context{},eob_group{};
};
Av1CoeffGeometry av1_coeff_geometry(unsigned tx_size);
Av1TxClass av1_tx_class(unsigned tx_type);
// Returns raster offsets in the capped coefficient rectangle, not pixel stride.
// Transform-set legality is a separate syntax step; directional scans require <=16.
std::vector<std::uint16_t> av1_coeff_scan(unsigned tx_size,unsigned tx_type);
// Persistent EOB probability state, selected once by frame base_q_idx.
class Av1EobCdfs {
    std::array<std::array<std::uint16_t,12>,24> point_{};
    std::array<std::array<std::uint16_t,3>,90> extra_{};
public:
    explicit Av1EobCdfs(unsigned base_q);
    unsigned read(Av1RangeDecoder&,unsigned tx_size,unsigned tx_type,unsigned plane);
    const auto& points()const noexcept{return point_;}
    const auto& extras()const noexcept{return extra_;}
};
}
