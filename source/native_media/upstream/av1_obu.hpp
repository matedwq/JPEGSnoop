#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>
namespace cpv {
struct Av1Obu {
    std::uint8_t type{},temporal_id{},spatial_id{};
    bool extension{};
    std::size_t offset{},header_size{},payload_offset{},payload_size{};
};
// Strict AV1 low-overhead framing only. No payload semantics, entropy or pixel decoding.
// Unknown OBU types are indexed, not interpreted. Offsets refer to immutable input.
// Limits: 256 MiB input, 65536 OBUs, at most 8 LEB128 bytes, uint32 payload size.
std::vector<Av1Obu> parse_av1_obus(std::span<const std::uint8_t> bytes);
}
