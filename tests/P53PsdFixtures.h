#pragma once
#include "../source/native_codecs/upstream/deflate.hpp"
#include <algorithm>
#include <cstdint>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

namespace p53 {
using Bytes = std::vector<std::uint8_t>;
using View = std::span<const std::uint8_t>;
inline void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
inline void be(Bytes& out, std::uint64_t value, unsigned size) {
    for (unsigned i = size; i > 0; --i) out.push_back(static_cast<std::uint8_t>(value >> ((i - 1) * 8)));
}
inline void set(Bytes& out, std::size_t at, std::uint64_t value, unsigned size) {
    require(at <= out.size() && size <= out.size() - at, "fixture patch extent");
    for (unsigned i = 0; i < size; ++i)
        out[at + i] = static_cast<std::uint8_t>(value >> ((size - i - 1) * 8));
}
inline void append(Bytes& out, View data) { out.insert(out.end(), data.begin(), data.end()); }

inline Bytes resource(std::uint16_t id, View data) {
    Bytes out{'8','B','I','M'};
    be(out, id, 2); be(out, 0, 2); // Empty Pascal name, padded to even.
    be(out, data.size(), 4); append(out, data);
    if (data.size() % 2) out.push_back(0);
    return out;
}
inline Bytes version_info(bool real) {
    Bytes out; be(out, 1, 4); out.push_back(real ? 1 : 0);
    be(out, 1, 4); be(out, 'W', 2); be(out, 1, 4); be(out, 'R', 2); be(out, 7, 4);
    return out;
}
inline Bytes packed(View row, bool repeats) {
    Bytes out;
    if (repeats) {
        for (std::size_t at = 0; at < row.size();) {
            std::size_t n = 1;
            while (n < 128 && at + n < row.size() && row[at + n] == row[at]) ++n;
            if (n > 1) { out.push_back(static_cast<std::uint8_t>(257 - n)); out.push_back(row[at]); }
            else { out.push_back(0); out.push_back(row[at]); }
            at += n;
        }
        out.insert(out.begin(), 128); out.push_back(128); // Legal no-ops in the row.
    } else {
        for (std::size_t at = 0; at < row.size();) {
            const auto n = std::min<std::size_t>(128, row.size() - at);
            out.push_back(static_cast<std::uint8_t>(n - 1)); append(out, row.subspan(at, n)); at += n;
        }
    }
    return out;
}

struct Fixture {
    unsigned version = 1, depth = 8, mode = 3, channels = 3, compression = 0;
    std::uint32_t width = 7, height = 3;
    bool repeated = false;
    cpv::deflate::BlockMode blocks = cpv::deflate::BlockMode::stored;
    Bytes resources, color, layers, bytes, samples, bgra;
    std::size_t resource_size_at = 0, layer_size_at = 0, compression_at = 0, payload_at = 0;
    void build() {
        bytes = {'8','B','P','S'}; be(bytes, version, 2); be(bytes, 0, 6);
        be(bytes, channels, 2); be(bytes, height, 4); be(bytes, width, 4);
        be(bytes, depth, 2); be(bytes, mode, 2);
        be(bytes, color.size(), 4); append(bytes, color);
        resource_size_at = bytes.size(); be(bytes, resources.size(), 4); append(bytes, resources);
        layer_size_at = bytes.size(); be(bytes, layers.size(), version == 1 ? 4 : 8); append(bytes, layers);
        compression_at = bytes.size(); be(bytes, compression, 2); payload_at = bytes.size();
        samples.clear(); bgra.clear();
        const std::size_t pixels = std::size_t(width) * height;
        for (unsigned c = 0; c < channels; ++c) {
            for (std::size_t p = 0; p < pixels; ++p) {
                const auto y = p / width;
                const std::uint64_t value = repeated ? (c + 1) * 19 :
                    depth == 8 ? p * 131 + c * 71 + y * 17 + 33 : p * 38121 + c * 7381 + y * 509 + 513;
                be(samples, value, depth / 8);
            }
        }
        const auto step = depth / 8;
        const auto plane = pixels * step;
        for (std::size_t p = 0; p < pixels; ++p) {
            const auto r = samples[p * step];
            const auto g = mode == 1 ? r : samples[plane + p * step];
            const auto b = mode == 1 ? r : samples[plane * 2 + p * step];
            bgra.insert(bgra.end(), {b, g, r, 255});
        }
        if (compression == 0) append(bytes, samples);
        else if (compression == 1) {
            const auto row_size = std::size_t(width) * step;
            Bytes payload;
            for (std::size_t at = 0; at < samples.size(); at += row_size) {
                const auto row = packed(View(samples).subspan(at, row_size), repeated);
                require(version == 2 || row.size() <= 65535, "PSD row count fits u16");
                be(bytes, row.size(), version == 1 ? 2 : 4); append(payload, row);
            }
            append(bytes, payload);
        } else {
            auto encoded = samples;
            if (compression == 3) {
                const auto row_size = std::size_t(width) * step;
                for (std::size_t at = 0; at < samples.size(); at += row_size) {
                    for (std::size_t x = 1; x < width; ++x) {
                        const auto current = at + x * step, prior = current - step;
                        const unsigned a = depth == 8 ? samples[current] :
                            (unsigned(samples[current]) << 8) | samples[current + 1];
                        const unsigned b = depth == 8 ? samples[prior] :
                            (unsigned(samples[prior]) << 8) | samples[prior + 1];
                        set(encoded, current, static_cast<std::uint16_t>(a - b), step);
                    }
                }
            }
            append(bytes, cpv::deflate::encode_zlib(encoded, 128, blocks));
        }
    }
};
} // namespace p53
