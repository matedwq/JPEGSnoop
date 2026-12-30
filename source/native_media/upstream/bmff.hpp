#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>
#include <vector>
namespace cpv {
using FourCC=std::uint32_t;
constexpr FourCC fourcc(char a,char b,char c,char d) noexcept{
    return (FourCC(static_cast<unsigned char>(a))<<24)|(FourCC(static_cast<unsigned char>(b))<<16)|
           (FourCC(static_cast<unsigned char>(c))<<8)|FourCC(static_cast<unsigned char>(d));
}
struct BmffBox {
    FourCC type{};
    std::size_t offset{},size{},payload_offset{},payload_size{};
    std::optional<std::array<std::uint8_t,16>> user_type;
};
struct BmffFile {
    FourCC major_brand{};
    std::uint32_t minor_version{};
    std::vector<FourCC> compatible_brands;
    bool heif_brand{},hevc_brand{},av1_brand{},sequence_brand{};
    std::vector<BmffBox> top,meta_children;
    std::optional<BmffBox> meta;
};
// Structural index only: no item interpretation or pixel-decoding claim.
// Offset ranges borrow the immutable input. Limit: 256 MiB and 65536 indexed boxes.
// Some exported resources concatenate complete, independent AVIF stills.
// Bound reads and item extents to the first file for display only.
std::span<const std::uint8_t> first_avif_file(std::span<const std::uint8_t> bytes);
BmffFile parse_bmff(std::span<const std::uint8_t> bytes);
}
