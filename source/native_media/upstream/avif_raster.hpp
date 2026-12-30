#pragma once
#include "avif_direct.hpp"
#include "heif_raster.hpp"
namespace cpv {
// Header/property inspection only: no entropy decoding or file checksums.
// Source dimensions precede transforms; output dimensions follow them.
// grid_rows/columns are zero for a direct coded primary.
struct AvifImageInfo {
    std::uint32_t primary_id{},width{},height{},output_width{},output_height{},alpha_id{};
    unsigned depth{},mono{},sx{},sy{},chroma_position{},profile{};
    unsigned grid_rows{},grid_columns{},color_tiles{},alpha_tiles{};
    // Luma-pixel admission counts, including every repeated coded grid tile
    // and each composed grid canvas; these are not entropy-operation counts.
    std::uint64_t decode_work_pixels{},max_decoded_item_pixels{};
    bool alpha{},base_preview{},associated{};
    AvifDisplayColor color;
    std::vector<HeifValue> transforms;
};
void remove_avif_depth_references(std::span<const std::uint8_t>,HeifProperties&);
// Viewer policy accepts a sequence poster, nclx overrides and legacy muxers.
AvifImageInfo inspect_avif_for_display(std::span<const std::uint8_t>);
Image decode_avif_base(std::span<const std::uint8_t>,unsigned workers,bool* incomplete=nullptr);
Image decode_avif_for_display(std::span<const std::uint8_t>,bool* base_preview=nullptr,unsigned workers=3,FlatRaster* backing=nullptr,bool* incomplete=nullptr);
Image decode_avif_grid_reduced(std::span<const std::uint8_t>,unsigned edge,unsigned workers);
AvifImageInfo inspect_avif_image(std::span<const std::uint8_t> bytes);
// Native still AVIF: direct av01 or flat grid, optionally with an independent
// direct/flat-grid alpha layer. Compose native planes before global color
// conversion; combine straight alpha before primary clap/irot/imir.
// Premultiplication, nested grids, local transforms, alternate presentation,
// unknown selected dependencies, unsupported layers and image sequences are
// explicitly rejected. No external codec or fallback image is used.
Image decode_avif_image_primary(std::span<const std::uint8_t> bytes);
// The actual primary, or a direct av01 thumbnail with exactly one outgoing
// thmb edge to that primary. The original graph is never rewritten. Thumbnail
// properties, alpha and transforms use the same admission and pixel pipeline;
// hidden thumbnail items are allowed, while the real primary must be visible.
AvifImageInfo inspect_avif_image_item(std::span<const std::uint8_t> bytes,std::uint32_t item_id);
Image decode_avif_image_item(std::span<const std::uint8_t> bytes,std::uint32_t item_id);

// Streaming row-major plane composition, used by the graph decoder. Each
// complete tile is validated before its visible samples are copied. Interior
// boundaries must align to chroma subsampling; right/bottom cropping is exact.
// Repeated tiles count toward the same bounded work budget as distinct tiles.
class AvifGridAssembler {
    HeifGrid grid_;
    unsigned tile_width_{},tile_height_{};
    std::size_t next_{};
    bool finished_{};
    Av1NativeRaster raster_;
public:
    AvifGridAssembler(const HeifGrid&,unsigned tile_width,unsigned tile_height,const Av1Sequence&);
    AvifGridAssembler(const AvifGridAssembler&)=delete;
    AvifGridAssembler& operator=(const AvifGridAssembler&)=delete;
    void add(const Av1NativeRaster& tile);
    Av1NativeRaster finish();
};
// Alpha uses raw full-range samples, independent of colr and color transfer.
// Supports 8/10/12-bit straight alpha with nearest integer 8-bit quantization.
// Validate every input sample before changing any destination channel.
void apply_avif_alpha(Image& image,std::span<const std::uint16_t> samples,
    unsigned width,unsigned height,unsigned depth,bool associated=false);
} // namespace cpv
