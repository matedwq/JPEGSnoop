// JPEGsnoop native ISO BMFF image evidence. GPL-2.0-or-later.
#pragma once
#include "../native_codecs/Validation.h"
#include "../native_core/RandomAccess.h"
#include <string>
#include <vector>

namespace jpegsnoop::media {
using U32=std::uint32_t;
struct Span { std::uint64_t offset{},size{}; };
struct Item {
    U32 id{},type{},method{};
    bool hidden{};
    std::vector<Span> extents;
    U32 width{},height{},rows{},columns{},profile{},chroma{},depth{};
};
struct Property { U32 type{}; Span range{}; };
struct Association { U32 id{},index{}; bool essential{}; };
struct Reference { U32 type{},from{}; std::vector<U32> to; };
struct Graph {
    U32 brand{},primary{},alpha{};
    bool timed{};
    std::vector<Item> items;
    std::vector<Property> properties;
    std::vector<Association> associations;
    std::vector<Reference> references;
};
struct IsoImage {
    codecs::Result evidence;
    Graph graph;
    std::vector<std::uint8_t> pixels;
    std::vector<std::uint16_t> components;
    std::string diagnostic;
};
// Optional plane capture only for independent comparison of coded items.
// The display path requests the composite only.
IsoImage DecodeIso(std::span<const std::uint8_t>,codecs::Options={},bool capture=false) noexcept;
IsoImage DecodeIso(core::RandomAccessReader&,codecs::Options={}) noexcept;
}
