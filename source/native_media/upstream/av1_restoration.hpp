#pragma once
#include "av1_filter_header.hpp"
#include "av1_range.hpp"
namespace cpv {
struct Av1RestorationUnit {
    unsigned plane{},row{},col{},type{},sgr_set{}; // type: 0 none, 1 Wiener, 2 SGR
    std::array<int,6> wiener{};
    std::array<int,2> sgr{};
};
// Physical plane coordinates, active Wiener stripes only. The 8-luma-row
// offset applies to restoration-unit ownership as well as stripe boundaries.
struct Av1WienerStripe {
    unsigned plane{},x{},y{},width{},height{},edges{};
    std::array<int,6> coefficients{};
};
std::vector<Av1WienerStripe> av1_wiener_stripes(const Av1Sequence&,const Av1FramePrefix&,
    const Av1FilterHeader&,std::span<const Av1RestorationUnit>);
struct Av1SgrStripe {
    unsigned plane{},x{},y{},width{},height{},edges{},set{};
    std::array<int,2> weights{}; // decoded xqd
};
struct Av1RestorationStripes {
    std::vector<Av1WienerStripe> wiener;
    std::vector<Av1SgrStripe> sgr;
};
// Shared ownership and stripe geometry for all restoration types.
// Validate the entire map, even when only one filter is requested.
Av1RestorationStripes av1_restoration_stripes(const Av1Sequence&,const Av1FramePrefix&,
    const Av1FilterHeader&,std::span<const Av1RestorationUnit>);
class Av1RestorationState {
    friend struct Av1SavedCdfs;
    std::array<std::uint16_t,3> wiener_{11570,32768,0},sgr_{16855,32768,0};
    std::array<std::uint16_t,4> switchable_{9413,22581,32768,0};
    std::array<std::array<int,6>,3> ref_wiener_{};
    std::array<std::array<int,2>,3> ref_sgr_{};
public:
    Av1RestorationState();
    Av1RestorationUnit read_unit(Av1RangeDecoder&,unsigned wire_type,unsigned plane,unsigned row,unsigned col);
    std::array<unsigned,3> counts()const noexcept{return {wiener_.back(),sgr_.back(),switchable_.back()};}
};
// Invoke before partition for each superblock, retaining state for the tile.
std::vector<Av1RestorationUnit> read_av1_restoration(Av1RangeDecoder&,Av1RestorationState&,const Av1Sequence&,const Av1FramePrefix&,const Av1FilterHeader&,unsigned mi_row,unsigned mi_col);
}
