#pragma once
#include "av1_tile_layout.hpp"
#include "av1_obu.hpp"
namespace cpv {
struct Av1TileExtent {
    unsigned id{},row{},col{},mi_x0{},mi_x1{},mi_y0{},mi_y1{};
    std::size_t offset{},size{};
};
struct Av1TileGroup {
    unsigned start{},end{},explicit_range{};
    std::size_t offset{},size{},header_bytes{};
    std::vector<Av1TileExtent> tiles;
};
// Offsets are absolute within the supplied immutable item OBU byte stream.
// No entropy or trailing-symbol validation; tile bytes are opaque at this stage.
Av1TileGroup parse_av1_tile_group(std::span<const std::uint8_t> item,const Av1TileLayout& layout,std::size_t offset,std::size_t size,bool embedded);
std::vector<Av1TileGroup> collect_av1_tile_groups(std::span<const std::uint8_t> item,const Av1TileLayout& layout,std::size_t frame_header_bytes);
}
