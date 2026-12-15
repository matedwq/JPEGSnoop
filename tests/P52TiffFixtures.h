// Independently assembled TIFF image graph fixtures. No user images/assets.
#pragma once
#include "P51Fixtures.h"
#include <array>
#include <map>
#include <stdexcept>

namespace p52 {
using p51::Bytes;
using p51::put;
using p51::set;

inline Bytes lzw_literals(const Bytes& raw) {
    if (raw.size() > 200) throw std::runtime_error("small literal LZW fixture only");
    Bytes output;
    unsigned bits = 0, pending = 0;
    auto code = [&](unsigned value) {
        pending = (pending << 9) | value; bits += 9;
        while (bits >= 8) { bits -= 8; output.push_back(static_cast<std::uint8_t>(pending >> bits)); }
    };
    code(256); for (auto x : raw) code(x); code(257);
    if (bits) output.push_back(static_cast<std::uint8_t>(pending << (8 - bits)));
    return output;
}

struct Spec {
    std::uint32_t width = 2, height = 2;
    unsigned compression = 1, orientation = 1;
    bool gray = false, private_data = false, unknown_ifd = false;
    int next = -1;
    std::vector<unsigned> children;
    unsigned subifd_type = 0; // Zero selects LONG / IFD8 by file version.
    Bytes raw{255,0,0, 0,255,0, 0,0,255, 250,240,230};
    Bytes override_payload;
};
struct Built {
    Bytes bytes;
    bool big = false, little = true;
    unsigned field_bytes = 4;
    std::vector<std::size_t> ifds, next_fields;
    std::vector<std::map<unsigned, std::size_t>> value_fields, entry_fields;
};
struct Field { unsigned type; std::uint64_t count; Bytes data; };

inline Bytes encoded(const Spec& s) {
    if (!s.override_payload.empty()) return s.override_payload;
    if (s.compression == 32773) {
        Bytes output;
        const auto row = static_cast<std::size_t>(s.width) * (s.gray ? 1u : 3u);
        if (!row || row > 128 || s.raw.size() != row * s.height)
            throw std::runtime_error("small row PackBits fixture only");
        for (std::size_t at = 0; at < s.raw.size(); at += row) {
            output.push_back(static_cast<std::uint8_t>(row - 1));
            output.insert(output.end(), s.raw.begin() + static_cast<std::ptrdiff_t>(at),
                          s.raw.begin() + static_cast<std::ptrdiff_t>(at + row));
        }
        return output;
    }
    if (s.compression == 5) return lzw_literals(s.raw);
    if (s.compression == 8 || s.compression == 32946) return p51::stored(s.raw);
    if (s.compression == 7) return p51::jpeg(); // Independent 1x1 constant gray JPEG.
    return s.raw;
}

inline Built build(const std::vector<Spec>& specs, bool big = false, bool little = true) {
    if (specs.empty()) throw std::runtime_error("fixture needs a page");
    Built out; out.big = big; out.little = little; out.field_bytes = big ? 8u : 4u;
    const unsigned cw = big ? 8u : 2u, ew = big ? 20u : 12u, fw = out.field_bytes;
    const unsigned alignment = big ? 8u : 2u;
    std::vector<std::map<unsigned, Field>> entries(specs.size());
    std::vector<Bytes> payloads;
    for (std::size_t i = 0; i < specs.size(); ++i) {
        const auto& s = specs[i];
        auto scalar = [&](unsigned tag, unsigned type, std::uint64_t value) {
            Bytes bytes; put(bytes, value, type == 3 ? 2u : type == 16 ? 8u : 4u, little);
            entries[i].emplace(tag, Field{type, 1, std::move(bytes)});
        };
        payloads.push_back(encoded(s));
        scalar(256, 4, s.width); scalar(257, 4, s.height);
        Bytes depths; for (unsigned j = 0; j < (s.gray ? 1u : 3u); ++j) put(depths, 8, 2, little);
        entries[i].emplace(258, Field{3, s.gray ? 1u : 3u, std::move(depths)});
        scalar(259, 3, s.compression); scalar(262, 3, s.gray ? 1 : 2);
        scalar(273, big ? 16u : 4u, 0); scalar(274, 3, s.orientation);
        scalar(277, 3, s.gray ? 1 : 3); scalar(278, 4, s.height);
        scalar(279, big ? 16u : 4u, payloads.back().size());
        if (!s.children.empty()) {
            const auto type = s.subifd_type ? s.subifd_type : big ? 18u : 4u;
            entries[i].emplace(330, Field{type, s.children.size(), {}});
        }
        if (s.private_data) entries[i].emplace(34377, Field{7, 4, {'8','B','I','M'}});
        if (s.unknown_ifd) entries[i].emplace(65000, Field{big ? 18u : 13u, 1, Bytes(fw, 0)});
    }
    std::size_t pos = big ? 16u : 8u;
    for (const auto& fields : entries) {
        pos = (pos + alignment - 1) / alignment * alignment;
        out.ifds.push_back(pos);
        out.next_fields.push_back(pos + cw + fields.size() * ew);
        pos += cw + fields.size() * ew + fw;
    }
    out.bytes.resize(pos, 0);
    out.bytes[0] = out.bytes[1] = static_cast<std::uint8_t>(little ? 'I' : 'M');
    set(out.bytes, 2, big ? 43 : 42, 2, little);
    if (big) set(out.bytes, 4, 8, 2, little);
    set(out.bytes, big ? 8u : 4u, out.ifds.front(), fw, little);
    for (std::size_t i = 0; i < specs.size(); ++i) {
        while (out.bytes.size() % alignment) out.bytes.push_back(0);
        auto& strip = entries[i].at(273).data;
        strip.clear(); put(strip, out.bytes.size(), fw, little);
        out.bytes.insert(out.bytes.end(), payloads[i].begin(), payloads[i].end());
        if (!specs[i].children.empty()) {
            auto& sub = entries[i].at(330);
            const unsigned width = sub.type == 16 || sub.type == 18 ? 8u : 4u;
            for (auto child : specs[i].children) put(sub.data, out.ifds.at(child), width, little);
        }
        if (specs[i].unknown_ifd) {
            auto& field = entries[i].at(65000).data;
            field.clear(); put(field, out.ifds.back(), fw, little);
        }
    }
    for (std::size_t i = 0; i < specs.size(); ++i) {
        set(out.bytes, out.ifds[i], entries[i].size(), cw, little);
        set(out.bytes, out.next_fields[i], specs[i].next < 0 ? 0 : out.ifds.at(static_cast<std::size_t>(specs[i].next)), fw, little);
        out.entry_fields.emplace_back(); out.value_fields.emplace_back();
        pos = out.ifds[i] + cw;
        for (const auto& [tag, field] : entries[i]) {
            out.entry_fields.back()[tag] = pos;
            out.value_fields.back()[tag] = pos + (big ? 12u : 8u);
            set(out.bytes, pos, tag, 2, little); set(out.bytes, pos + 2, field.type, 2, little);
            set(out.bytes, pos + 4, field.count, fw, little);
            const auto value = out.value_fields.back().at(tag);
            if (field.data.size() <= fw) {
                std::copy(field.data.begin(), field.data.end(), out.bytes.begin() + static_cast<std::ptrdiff_t>(value));
            } else {
                while (out.bytes.size() % alignment) out.bytes.push_back(0);
                set(out.bytes, value, out.bytes.size(), fw, little);
                out.bytes.insert(out.bytes.end(), field.data.begin(), field.data.end());
            }
            pos += ew;
        }
    }
    return out;
}

inline Bytes expected(const Spec& s) {
    Bytes pixels;
    if (s.compression == 7) return {128,128,128,255};
    const auto count = static_cast<std::size_t>(s.width) * s.height;
    if (s.raw.size() != count * (s.gray ? 1u : 3u)) throw std::runtime_error("raw fixture dimensions");
    for (std::size_t i = 0; i < count; ++i) {
        if (s.gray) pixels.insert(pixels.end(), {s.raw[i],s.raw[i],s.raw[i],255});
        else pixels.insert(pixels.end(), {s.raw[3*i+2],s.raw[3*i+1],s.raw[3*i],255});
    }
    if (s.orientation == 1) return pixels;
    if (s.width != 2 || s.height != 2) throw std::runtime_error("orientation reference is explicit 2x2");
    constexpr std::array<std::array<unsigned,4>,8> order{{
        {{0,1,2,3}}, {{1,0,3,2}}, {{3,2,1,0}}, {{2,3,0,1}},
        {{0,2,1,3}}, {{2,0,3,1}}, {{3,1,2,0}}, {{1,3,0,2}}
    }};
    Bytes result;
    for (auto index : order.at(s.orientation - 1))
        result.insert(result.end(), pixels.begin() + 4 * index, pixels.begin() + 4 * index + 4);
    return result;
}
inline std::uint64_t digest(std::uint32_t width, std::uint32_t height, const Bytes& raw) {
    Bytes bytes; put(bytes, width, 4); put(bytes, height, 4); bytes.insert(bytes.end(), raw.begin(), raw.end());
    std::uint64_t value = 0xcbf29ce484222325ull;
    for (auto byte : bytes) { value ^= byte; value *= 0x100000001b3ull; }
    return value;
}
} // namespace p52
