// Independently assembled, small format fixtures for the P5.1 adapter contract.
// No viewer artwork or files from a user's photo library.
#pragma once
#include <cstdint>
#include <vector>

namespace p51 {
using Bytes = std::vector<std::uint8_t>;
inline void put(Bytes& b, std::uint64_t value, unsigned n, bool little = true) {
    for (unsigned i = 0; i < n; ++i)
        b.push_back(static_cast<std::uint8_t>(value >> (8 * (little ? i : n - 1 - i))));
}
inline void set(Bytes& b, std::size_t p, std::uint64_t value, unsigned n, bool little = true) {
    for (unsigned i = 0; i < n; ++i)
        b.at(p + i) = static_cast<std::uint8_t>(value >> (8 * (little ? i : n - 1 - i)));
}
inline std::uint32_t crc(const Bytes& b, std::size_t begin) {
    std::uint32_t c = 0xffffffffu;
    for (std::size_t p = begin; p < b.size(); ++p) {
        c ^= b[p];
        for (unsigned i = 0; i < 8; ++i) c = (c >> 1) ^ ((c & 1) ? 0xedb88320u : 0);
    }
    return c ^ 0xffffffffu;
}
inline void chunk(Bytes& b, const char* tag, const Bytes& data) {
    put(b, data.size(), 4, false); const auto start = b.size();
    b.insert(b.end(), tag, tag + 4); b.insert(b.end(), data.begin(), data.end());
    put(b, crc(b, start), 4, false);
}
inline Bytes stored(const Bytes& raw) {
    Bytes b{0x78, 0x01, 0x01}; put(b, raw.size(), 2); put(b, 0xffffu - raw.size(), 2);
    b.insert(b.end(), raw.begin(), raw.end());
    unsigned a = 1, c = 0;
    for (auto x : raw) { a = (a + x) % 65521; c = (c + a) % 65521; }
    put(b, (c << 16) | a, 4, false); return b;
}
inline Bytes png(bool animated = false, bool poster = false) {
    Bytes b{137, 80, 78, 71, 13, 10, 26, 10}, header;
    put(header, 1, 4, false); put(header, 1, 4, false); header.insert(header.end(), {8, 6, 0, 0, 0});
    chunk(b, "IHDR", header);
    if (!animated) { chunk(b, "IDAT", stored({0, 20, 40, 60, 255})); chunk(b, "IEND", {}); return b; }
    Bytes control; put(control, 2, 4, false); put(control, 0, 4, false); chunk(b, "acTL", control);
    unsigned sequence = 0;
    if (poster) chunk(b, "IDAT", stored({0, 90, 80, 70, 255}));
    for (unsigned i = 0; i < 2; ++i) {
        Bytes f; put(f, sequence++, 4, false); put(f, 1, 4, false); put(f, 1, 4, false);
        put(f, 0, 4, false); put(f, 0, 4, false); put(f, 1, 2, false); put(f, 10, 2, false); f.insert(f.end(), {0, 0});
        chunk(b, "fcTL", f);
        Bytes raw{0, static_cast<std::uint8_t>(20 + i), 40, 60, 255};
        auto z = stored(raw);
        if (!i && !poster) chunk(b, "IDAT", z);
        else { Bytes data; put(data, sequence++, 4, false); data.insert(data.end(), z.begin(), z.end()); chunk(b, "fdAT", data); }
    }
    chunk(b, "IEND", {}); return b;
}
inline Bytes bmp() {
    Bytes b(54, 0); b[0] = 'B'; b[1] = 'M'; set(b, 2, 58, 4); set(b, 10, 54, 4);
    set(b, 14, 40, 4); set(b, 18, 1, 4); set(b, 22, 1, 4); set(b, 26, 1, 2); set(b, 28, 24, 2);
    b.insert(b.end(), {60, 40, 20, 0}); return b;
}
inline Bytes gif(unsigned frames = 2) {
    Bytes b{'G','I','F','8','9','a',1,0,1,0,0x80,0,0,255,0,0,0,255,0};
    for (unsigned i = 0; i < frames; ++i) {
        b.insert(b.end(), {0x21,0xf9,4,4,1,0,0,0,0x2c,0,0,0,0,1,0,1,0,0,2,2});
        b.push_back(i & 1 ? 0x4c : 0x44); b.insert(b.end(), {1,0});
    }
    b.push_back(0x3b); return b;
}
inline void segment(Bytes& b, unsigned marker, const Bytes& data) {
    b.push_back(255); b.push_back(static_cast<std::uint8_t>(marker)); put(b, data.size() + 2, 2, false);
    b.insert(b.end(), data.begin(), data.end());
}
inline Bytes jpeg(bool progressive = false) {
    Bytes b{255,216}, quant(65, 8); quant[0] = 0; segment(b, 219, quant);
    segment(b, progressive ? 194 : 192, {8,0,1,0,1,1,1,0x11,0});
    Bytes dc(18, 0); dc[1] = 1;
    Bytes ac = dc; ac[0] = 16; dc.insert(dc.end(), ac.begin(), ac.end()); segment(b, 196, dc);
    segment(b, 218, {1,1,0,0,static_cast<std::uint8_t>(progressive ? 0 : 63),0});
    b.push_back(progressive ? 0x7f : 0x3f);
    if (progressive) { segment(b, 218, {1,1,0,1,63,0}); b.push_back(0x7f); }
    b.insert(b.end(), {255,217}); return b;
}
inline Bytes tiff(unsigned pages = 1, bool big = false, bool little = true, bool subifd = false) {
    const unsigned fields = subifd ? 10 : 9, start = big ? 16 : 8, cw = big ? 8 : 2, ew = big ? 20 : 12, fw = big ? 8 : 4;
    const unsigned ifd_size = cw + fields * ew + fw;
    Bytes b{static_cast<std::uint8_t>(little ? 'I' : 'M'), static_cast<std::uint8_t>(little ? 'I' : 'M')};
    put(b, big ? 43 : 42, 2, little);
    if (big) { put(b, 8, 2, little); put(b, 0, 2, little); }
    put(b, start, fw, little);
    for (unsigned page = 0; page < pages; ++page) {
        put(b, fields, cw, little);
        auto entry = [&](unsigned tag, unsigned type, std::uint64_t value) {
            put(b, tag, 2, little); put(b, type, 2, little); put(b, 1, fw, little);
            const unsigned bytes = type == 3 ? 2 : type == 4 ? 4 : 8;
            put(b, value, bytes, little); b.insert(b.end(), fw - bytes, 0);
        };
        entry(256, 4, 1); entry(257, 4, 1); entry(258, 3, 8); entry(259, 3, 1); entry(262, 3, 1);
        entry(273, big ? 16 : 4, start + pages * ifd_size + page); entry(277, 3, 1); entry(278, 4, 1); entry(279, 4, 1);
        if (subifd) entry(330, big ? 16 : 4, start);
        put(b, page + 1 < pages ? start + (page + 1) * ifd_size : 0, fw, little);
    }
    for (unsigned i = 0; i < pages; ++i) b.push_back(static_cast<std::uint8_t>(17 + i));
    return b;
}
inline void riffchunk(Bytes& b, const char* tag, const Bytes& payload) {
    b.insert(b.end(), tag, tag + 4); put(b, payload.size(), 4); b.insert(b.end(), payload.begin(), payload.end());
    if (payload.size() & 1) b.push_back(0);
}
inline Bytes webp(bool animated = false) {
    // Independently Pillow/libwebp-encoded 2x2 constant RGBA(30,20,10,128),
    // also pinned verbatim in upstream tests/webp_animation_tests.cpp.
    const Bytes payload{0x2f,0x01,0x40,0x00,0x10,0x07,0x50,0x8a,0x7a,0x54,0xa1,0x80,0x81,0x88,0xe8,0x7f,0x00};
    Bytes body{'W','E','B','P'};
    if (!animated) riffchunk(body, "VP8L", payload);
    else {
        riffchunk(body, "VP8X", {0x12,0,0,0,1,0,0,1,0,0}); riffchunk(body, "ANIM", {0,0,0,0,0,0});
        for (unsigned i = 0; i < 2; ++i) {
            Bytes frame; put(frame, 0, 3); put(frame, 0, 3); put(frame, 1, 3); put(frame, 1, 3); put(frame, 10 + i, 3);
            frame.push_back(2); riffchunk(frame, "VP8L", payload); riffchunk(body, "ANMF", frame);
        }
    }
    Bytes b{'R','I','F','F'}; put(b, body.size(), 4); b.insert(b.end(), body.begin(), body.end()); return b;
}
} // namespace p51
