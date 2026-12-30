#pragma once
#include "av1_partition.hpp"
#include <functional>
#include <vector>
namespace cpv {
// Six-bit availability mask in plane-layout order (444,422,420).
constexpr unsigned av1_edge_all_tr=7, av1_edge_all_bl=56;
struct Av1PartitionLeaf {
    unsigned row{},col{},width{},height{},visible_width{},visible_height{}; // MI units
    unsigned intra_edges{}; // nominal partition extension permissions, before tile clipping
};
struct Av1PartitionStats {
    std::array<unsigned,10> types{};
    std::array<unsigned,4> contexts{};
    unsigned superblocks{},leaves{};
};
// One tile, raster-ordered superblocks, bounded O(tile width + height) edge state.
// The caller must consume restoration in before_sb and ALL block syntax in leaf
// using the same decoder before traversal resumes. Synthetic callbacks are test only.
// An exception invalidates the walker; a failed entropy stream cannot be resumed.
class Av1PartitionWalker {
    friend struct Av1SavedCdfs;
    struct Edge {unsigned end{},size{};};
    Av1PartitionCdfs bank_;
    unsigned r0_,r1_,c0_,c1_,sb_,r_,c_;
    std::vector<Edge> above_,left_;
    Av1PartitionStats stats_;
    bool busy_{},failed_{};
    void walk(Av1RangeDecoder&,unsigned,unsigned,unsigned,unsigned,const std::function<void(const Av1PartitionLeaf&)>&);
    void emit(unsigned,unsigned,unsigned,unsigned,unsigned,const std::function<void(const Av1PartitionLeaf&)>&);
public:
    Av1PartitionWalker(unsigned row_start,unsigned row_end,unsigned col_start,unsigned col_end,bool sb128);
    bool next(Av1RangeDecoder&,const std::function<void(unsigned,unsigned)>& before_sb,
        const std::function<void(const Av1PartitionLeaf&)>& leaf);
    [[nodiscard]] const Av1PartitionStats& stats()const noexcept{return stats_;}
};
}
