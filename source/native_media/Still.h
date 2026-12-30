// JPEGsnoop high-precision image dispatch. GPL-2.0-or-later.
#pragma once
#include "../native_codecs/Validation.h"
#include "../native_core/RandomAccess.h"
#include <string>
#include <vector>

namespace jpegsnoop::media {
enum class Kind { unknown,jp2,j2k,jxl };
struct Fragment { std::uint64_t offset{},length{}; };
struct Still {
    Kind kind{};
    codecs::Result evidence{};
    unsigned depth{},components{},levels{},layers{},order{},tiles{},parts{},boxes{};
    bool reversible{},transformed{},highThroughput{},indexed{};
    std::uint64_t offset{},length{};
    std::vector<std::uint8_t> pixels;
    std::vector<std::uint8_t> canvases;
    std::vector<Fragment> fragments;
    std::vector<std::uint32_t> delays;
    unsigned loops{},orientation{},alpha{};
    bool modular{},animated{};
    std::string diagnostic;
};
Still DecodeStill(std::span<const std::uint8_t> bytes,codecs::Options options={},bool capture=false) noexcept;
Still DecodeStill(core::RandomAccessReader& file,codecs::Options options={}) noexcept;
}
