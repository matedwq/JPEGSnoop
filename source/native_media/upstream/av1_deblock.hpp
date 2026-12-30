#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
namespace cpv {
enum class Av1DeblockEdge { vertical, horizontal };
struct Av1DeblockThresholds { unsigned edge{},interior{},hev{}; };
// Unscaled thresholds; the kernel scales by depth-8.
Av1DeblockThresholds av1_deblock_thresholds(unsigned level,unsigned sharpness);
// Filter four consecutive samples along an edge, (x,y) is the first q0.
// Width 4/6/8/16 is the normative filter class; 16 reads 7 samples per side.
// Level zero is a no-op. All required input is validated before modification.
// No edge-map generation or frame scheduling in this layer.
void av1_deblock_edge(std::span<std::uint16_t> pixels,unsigned width,unsigned height,
    std::size_t stride,unsigned x,unsigned y,Av1DeblockEdge edge,
    unsigned depth,unsigned filter_width,unsigned level,unsigned sharpness);
}
