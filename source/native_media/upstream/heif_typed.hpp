#pragma once
#include "heif_properties.hpp"
#include <variant>
namespace cpv {
struct HeifSpatial {std::uint32_t width{},height{};};
struct HeifPixelInfo {std::vector<std::uint8_t> depths;};
struct HeifRotation {std::uint8_t quarter_turns_ccw{};};
struct HeifMirror {std::uint8_t axis{};}; // raw encoded axis, execution deferred
struct HeifAperture {
    std::uint32_t width_n{},width_d{},height_n{},height_d{};
    std::int32_t horizontal_n{};std::uint32_t horizontal_d{};
    std::int32_t vertical_n{};std::uint32_t vertical_d{};
};
struct HeifAspect {std::uint32_t horizontal{},vertical{};};
struct HeifColor {
    FourCC type{};std::uint16_t primaries{},transfer{},matrix{};bool full_range{};
    HeifExtent profile; // raw ICC or unknown colour payload
};
struct HeifAux {std::string type;HeifExtent subtype;};
struct HevcNalArray {std::uint8_t type{};bool complete{};std::vector<HeifExtent> units;};
struct HevcConfig {
    std::uint8_t profile_space{},profile_idc{},level_idc{},chroma_format{},luma_depth{},chroma_depth{},parallelism{},constant_frame_rate{},temporal_layers{},length_bytes{};
    bool tier{},temporal_nested{};
    std::uint32_t compatibility{};std::uint64_t constraints{};
    std::uint16_t min_spatial_segmentation{},average_frame_rate{};
    std::vector<HevcNalArray> arrays;
    bool separate_layers{};
};
using HeifValue=std::variant<std::monostate,HeifSpatial,HeifPixelInfo,HeifRotation,HeifMirror,HeifAperture,HeifAspect,HeifColor,HeifAux,HevcConfig>;
// Unknown property types remain monostate. This is syntax parsing, not
// support for applying essential properties, ICC, or HEVC decoding.
HeifValue parse_heif_property(std::span<const std::uint8_t> bytes,const BmffBox& box);
struct HeifTyped {HeifProperties graph;std::vector<HeifValue> values;};
// The display selector may ignore empty nonessential ICC metadata.
HeifTyped parse_heif_for_display(std::span<const std::uint8_t> bytes,std::size_t stream_size=0);
HeifTyped parse_heif_typed(std::span<const std::uint8_t> bytes,std::size_t stream_size=0);
}
