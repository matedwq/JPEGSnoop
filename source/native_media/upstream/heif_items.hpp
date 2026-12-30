#pragma once
#include "bmff.hpp"
#include <string>
namespace cpv {
struct HeifExtent {std::size_t offset{},size{};};
struct HeifItem {
    std::uint32_t id{};FourCC type{};bool hidden{};
    std::string name,content_type,content_encoding,uri;
    bool located{};std::uint8_t method{};
    std::vector<HeifExtent> extents;
    std::size_t total_size{};
};
struct HeifItems {
    std::uint32_t primary_id{};
    std::vector<HeifItem> items; // sorted by ID
    const HeifItem* find(std::uint32_t id) const noexcept;
};
// Still-item metadata subset. No external data references, protected items,
// method 2, implicit/zero-length extents or legacy infe 0/1.
// All resolved ranges are offsets into immutable original bytes.
HeifItems parse_heif_items(std::span<const std::uint8_t> bytes,std::size_t stream_size=0);
}
