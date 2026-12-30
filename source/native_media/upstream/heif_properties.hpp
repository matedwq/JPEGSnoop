#pragma once
#include "heif_items.hpp"
namespace cpv {
struct HeifAssociation {std::uint32_t item_id{};std::uint16_t property_index{};bool essential{};std::uint32_t transform_owner{};};
struct HeifReference {FourCC type{};std::uint32_t from{};std::vector<std::uint32_t> to;};
struct HeifProperties {
    HeifItems items;
    std::vector<BmffBox> properties; // 1-based property indexes, including unknown types
    std::vector<HeifAssociation> associations; // file order, zero = no property
    std::vector<HeifReference> references; // ordered targets, semantics deferred
};
// Index only: unknown essential properties are preserved, not declared supported.
// Typed property validation and dependency resolution are separate stages.
HeifProperties parse_heif_properties(std::span<const std::uint8_t> bytes,std::size_t stream_size=0);
}
