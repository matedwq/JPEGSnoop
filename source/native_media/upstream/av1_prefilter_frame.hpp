#pragma once
#include "av1_reconstruct.hpp"
#include "av1_tile_group.hpp"
#include "av1_deblock_map.hpp"
#include "av1_cdef_map.hpp"
#include "av1_restoration.hpp"
namespace cpv {
// Full coded frame before Deblock/CDEF/Restoration, super-resolution and
// grain. Width/height are visible; stride/padded_height are the MI raster.
struct Av1PrefilterPlane {
    unsigned width{},height{},stride{},padded_height{};
    std::vector<std::uint16_t> pixels;
};
struct Av1PrefilterFrame {
    Av1Sequence sequence;
    Av1FramePrefix frame;
    std::array<Av1PrefilterPlane,3> planes;
    unsigned plane_count{};
    bool upscaled{}; // planes have display width; frame retains coded geometry
};
class Av1PrefilterAssembler {
    Av1PrefilterFrame result_;
    Av1TileLayout layout_;
    unsigned next_{},count_{};
    bool finished_{};
public:
    Av1PrefilterAssembler(const Av1Sequence&,const Av1FramePrefix&,const Av1TileLayout&);
    Av1PrefilterAssembler(const Av1PrefilterAssembler&)=delete;
    Av1PrefilterAssembler& operator=(const Av1PrefilterAssembler&)=delete;
    void add(const Av1TileExtent&,const Av1TileReconstruction&);
    Av1PrefilterFrame finish();
};
// Native coded keyframe item decode. Every tile must complete entropy
// termination before being copied. No container or GUI dispatch here.
Av1PrefilterFrame decode_av1_prefilter_frame(std::span<const std::uint8_t> item);
// In-place Deblock of a complete coded raster, unique active edges.
// Schedule per SB row: vertical before horizontal.
void av1_deblock_frame(Av1PrefilterFrame&,std::vector<Av1DeblockBoundary>,unsigned sharpness);
// Decode once, collect map during reconstruction, then Deblock.
// CDEF, superres, restoration and grain application remain deferred.
Av1PrefilterFrame decode_av1_deblocked_frame(std::span<const std::uint8_t> item);
struct Av1CdefInput {
    Av1PrefilterFrame raster;
    std::vector<Av1CdefBlock> blocks;
};
// Same native entropy pass for pixels, Deblock and CDEF metadata.
// Pixel raster is fully deblocked, not yet CDEF-filtered.
Av1CdefInput decode_av1_cdef_input(std::span<const std::uint8_t> item);
// Immutable deblocked source, separate output raster. Only active blocks
// are filtered; missing picture-edge halo uses the CDEF sentinel.
Av1PrefilterFrame av1_cdef_frame(const Av1CdefInput&);
// Native single-pass decode, Deblock and CDEF. Restoration/superres/grain deferred.
Av1PrefilterFrame decode_av1_cdef_frame(std::span<const std::uint8_t> item);
struct Av1RestorationInput {
    Av1PrefilterFrame deblocked,cdef;
    std::vector<Av1WienerStripe> wiener;
    std::vector<Av1SgrStripe> sgr;
};
// Single entropy pass; retain the two distinct immutable filter sources.
// Superres: CDEF and needed pre-CDEF planes are upscaled.
// No restoration is applied by this function.
Av1RestorationInput decode_av1_restoration_input(std::span<const std::uint8_t> item);
// Explicit three-sample halo, with picture-edge replication and saved
// two-row pre-CDEF stripe boundaries. Coordinates are plane pixels.
std::vector<std::uint16_t> av1_wiener_halo(const Av1RestorationInput&,const Av1WienerStripe&);
std::vector<std::uint16_t> av1_sgr_halo(const Av1RestorationInput&,const Av1SgrStripe&);
// Apply only Wiener stripes to a separate destination, retaining CDEF
// in NONE and SGR regions. This is NOT a fully restored AV1 frame.
Av1PrefilterFrame av1_wiener_frame(const Av1RestorationInput&);
Av1PrefilterFrame decode_av1_wiener_frame(std::span<const std::uint8_t> item);
// Apply only SGR stripes; preserve CDEF in NONE and Wiener regions.
// Diagnostic partial restoration, not the final mixed raster.
Av1PrefilterFrame av1_sgr_frame(const Av1RestorationInput&);
Av1PrefilterFrame decode_av1_sgr_frame(std::span<const std::uint8_t> item);
// Both restoration types read the original immutable sources and write
// disjoint regions of one destination. NONE and padding remain unchanged.
// Super-resolution is already applied to input planes when active.
// Film grain is not applied here.
Av1PrefilterFrame av1_restored_frame(const Av1RestorationInput&);
Av1PrefilterFrame decode_av1_restored_frame(std::span<const std::uint8_t> item);
// Public planar still-keyframe contract: no MI padding, no RGB conversion.
// Display applies active film grain after all in-loop filters. Reference-only
// callers opt in to ungrained samples and can inspect grain_pending.
// Superres and restoration operate on the assembled frame across tile boundaries.
enum class Av1RasterMode { display, ungrained_reference };
struct Av1NativePlane {
    unsigned width{},height{};
    std::vector<std::uint16_t> samples;
};
struct Av1NativeRaster {
    Av1Sequence sequence;
    Av1FramePrefix frame;
    unsigned plane_count{};
    bool grain_pending{};
    std::array<Av1NativePlane,3> planes;
};
// Upscale an immutable coded CDEF raster into tight visible planes.
Av1PrefilterFrame av1_upscale_cdef_frame(const Av1PrefilterFrame& frame);
Av1NativeRaster av1_compact_raster(Av1PrefilterFrame frame,bool grain_pending);
Av1NativeRaster decode_av1_native_raster(std::span<const std::uint8_t> item,
    Av1RasterMode mode=Av1RasterMode::display,bool* incomplete=nullptr);
}
