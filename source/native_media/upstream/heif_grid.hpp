#pragma once
#include "heif_direct.hpp"
namespace cpv {
// First derived scope: a flat grid of direct hvc1 tiles. No auxiliary
// compositing yet; graph dependencies outside this scope are rejected.
struct HeifGridPlan {
    HeifGrid grid;
    HeifDirectProperties properties;
    std::vector<std::uint32_t> tiles;
    bool overview{};
};
HeifGridPlan select_heif_grid(std::span<const std::uint8_t> bytes,const HeifTyped& typed,std::uint32_t id,bool overview=false);
struct HeifGridSamples {HevcVisiblePicture picture;HevcColorConfig color;};
// plan must come from select_heif_grid for the same immutable typed graph.
HeifGridSamples decode_heif_grid_samples(std::span<const std::uint8_t> bytes,const HeifTyped& typed,
    const HeifGridPlan& plan,bool opacity=false,unsigned workers=1);
Image decode_heif_grid(std::span<const std::uint8_t> bytes,const HeifTyped& typed,std::uint32_t id,unsigned workers=1,bool overview=false);
Image decode_heif_grid_primary(std::span<const std::uint8_t> bytes);
} // namespace cpv
