#pragma once
#include "av1_obu.hpp"
#include "av1_frame_prefix.hpp"
#include "heif_typed.hpp"
#include <stdexcept>
namespace cpv {
struct AvifUnsupported : std::runtime_error {using std::runtime_error::runtime_error;};
struct Av1Config {
    std::uint8_t profile{},level{},depth{},chroma_position{},delay_minus_one{};
    bool tier{},monochrome{},subsampling_x{},subsampling_y{},delay_present{};
    std::vector<Av1Obu> obus; // offsets relative to configOBUs, after 4-byte record
    std::vector<std::uint8_t> sequence_payload; // optional config sequence header, bounded
};
// Record syntax only; matching the sequence header is a later gate.
Av1Config parse_av1_config(std::span<const std::uint8_t> bytes);
struct AvifPrimary {
    std::uint32_t id{},width{},height{};
    Av1Config config;
    std::vector<HeifExtent> extents;
    std::vector<std::uint8_t> data;
    std::vector<Av1Obu> obus; // offsets into assembled data
    std::vector<std::uint8_t> pixel_depths;
    std::vector<HeifColor> colors; // ICC ranges borrow original input
    bool base_preview{};
    unsigned operatingPoint{};
    std::vector<std::uint8_t> enhancement;
    std::vector<HeifValue> transforms; // recorded, not executed
};
// Structural direct-primary AVIF subset. No sequence header semantics or pixels.
// Unsupported features throw AvifUnsupported; malformed syntax throws runtime_error.
// Shared HEIF graph parser retains its existing syntax/scope exceptions.
AvifPrimary parse_avif_large_primary(std::span<const std::uint8_t> bytes);
AvifPrimary parse_avif_primary(std::span<const std::uint8_t> bytes);
// A coded av01 item from the already bounded graph for the same immutable
// input. Hidden tiles/auxiliaries are admitted; the caller owns dependency,
// auxC-role and presentation validation. Opacity ignores colr semantics as
// required by AVIF, while retaining bounded syntax parsing.
AvifPrimary parse_avif_item(std::span<const std::uint8_t> bytes,
    const HeifProperties& graph,std::uint32_t id,bool opacity=false,bool preview=false);
// Direct header admission only: no item graph, container colour or pixel decoding.
// Compare declared format and visible (post-superres, pre-transform) geometry.
void validate_avif_direct_headers(const AvifPrimary&,const Av1Sequence&,const Av1FramePrefix&);
struct AvifDirectHeaders { Av1Sequence sequence; Av1FramePrefix frame; };
AvifDirectHeaders inspect_avif_direct_headers(const AvifPrimary&);
// A padded split-frame sample can contain the start of the next header.
// Return zero unless a complete split header and tile groups precede it.
std::size_t avif_split_boundary(std::span<const Av1Obu> units);
}
