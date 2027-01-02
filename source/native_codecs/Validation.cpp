#include "Validation.h"
#include "Webp.h"
#include "ApngPlayback.h"
#include "BaselineJpeg.h"
#include "CmykJpeg.h"
#include "Jpeg.h"
#include "ProgressiveJpeg.h"
#include "IndexedBmp.h"
#include "Os2Bmp.h"
#include "RleBmp.h"
#include "BitfieldBmp.h"
#include "upstream/apng.hpp"
#include "upstream/bmp.hpp"
#include "upstream/gif_playback.hpp"
#include "upstream/jpeg.hpp"
#include "upstream/png.hpp"
#include "upstream/tiff.hpp"
#include "upstream/webp_canvas.hpp"

#include <algorithm>
#include <cstring>
#include <exception>
#include <new>
#include <optional>
#include <utility>
#include <vector>

namespace jpegsnoop::codecs {
namespace {
using Bytes = std::span<const std::uint8_t>;
struct Stop { Status status; Reason reason; const char* text; };
[[noreturn]] void malformed(const char* s) {
    throw Stop{Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE, s};
}
[[noreturn]] void unavailable(Reason r, const char* s) {
    throw Stop{Status::CODEC_UNAVAILABLE, r, s};
}
void message(Result& r, const char* s) noexcept {
    if (!s) return;
    std::size_t i = 0;
    for (; i + 1 < r.diagnostic.size() && s[i]; ++i) r.diagnostic[i] = s[i];
    r.diagnostic[i] = 0;
}
void require_range(Bytes b, std::uint64_t p, std::uint64_t n) {
    if (p > b.size() || n > b.size() - p) malformed("truncated structural range");
}
std::uint64_t integer(Bytes b, std::uint64_t p, unsigned n, bool little) {
    require_range(b, p, n);
    std::uint64_t value = 0;
    for (unsigned i = 0; i < n; ++i)
        value |= std::uint64_t(b[static_cast<std::size_t>(p) + (little ? i : n - 1 - i)]) << (8 * i);
    return value;
}
std::uint32_t le(Bytes b, std::uint64_t p, unsigned n = 4) {
    return static_cast<std::uint32_t>(integer(b, p, n, true));
}
std::uint32_t be(Bytes b, std::uint64_t p, unsigned n = 4) {
    return static_cast<std::uint32_t>(integer(b, p, n, false));
}
bool literal(Bytes b, std::size_t p, const char* text, std::size_t n) noexcept {
    return p <= b.size() && n <= b.size() - p && std::memcmp(b.data() + p, text, n) == 0;
}
Format sniff(Bytes b) noexcept {
    if (literal(b, 0, "BM", 2)) return Format::BMP;
    if (literal(b, 0, "GIF", 3)) return Format::GIF;
    if (literal(b, 0, "\x89PNG", 4)) return Format::PNG;
    if (b.size() >= 2 && b[0] == 255 && b[1] == 216) return Format::JPEG;
    if (literal(b, 0, "II", 2) || literal(b, 0, "MM", 2)) return Format::TIFF;
    if (literal(b, 0, "RIFF", 4) && (b.size() < 12 || literal(b, 8, "WEBP", 4))) return Format::WEBP;
    if (b.size() >= 16 && literal(b, 4, "ftyp", 4)) {
        // Identification only. The BMFF item graph and pixel codecs are not
        // linked in this foundation. Do not label upstream HEIF/AVIF absent.
        if (literal(b, 8, "avif", 4) || literal(b, 8, "avis", 4)) return Format::AVIF;
        const auto box_bytes = (std::uint32_t(b[0]) << 24) | (std::uint32_t(b[1]) << 16) |
                               (std::uint32_t(b[2]) << 8) | b[3];
        const auto end = std::min<std::size_t>(b.size(), box_bytes);
        for (std::size_t p = 16; p + 4 <= end; p += 4)
            if (literal(b, p, "avif", 4) || literal(b, p, "avis", 4)) return Format::AVIF;
        for (const char* brand : {"heic", "heix", "hevc", "hevx", "mif1", "msf1"})
            if (literal(b, 8, brand, 4)) return Format::HEIF;
    }
    return Format::UNKNOWN;
}
std::uint64_t raster(std::uint32_t w, std::uint32_t h, const Limits& l,
                     std::uint64_t codec_limit = 256 * MiB) {
    if (!w || !h) malformed("zero raster dimension");
    const auto cap = std::min(l.frame_bytes, codec_limit);
    if (w > cap / 4 || h > cap / (std::uint64_t(w) * 4))
        unavailable(Reason::LIMIT_EXCEEDED, "decoded raster capability limit");
    return std::uint64_t(w) * h * 4;
}
void add(std::uint64_t& sum, std::uint64_t n, std::uint64_t cap) {
    if (sum > cap || n > cap - sum) unavailable(Reason::LIMIT_EXCEEDED, "aggregate raster capability limit");
    sum += n;
}
void count(std::uint32_t n, const Limits& l) {
    if (n > l.frames) unavailable(Reason::LIMIT_EXCEEDED, "frame count capability limit");
}
void composite_budget(const Result& r, const Limits& l) {
    const auto n = raster(r.width, r.height, l);
    if (r.coverage.expected_frames > l.composited_bytes / n)
        unavailable(Reason::LIMIT_EXCEEDED, "all-frame compositing work capability limit");
}
void framed(Result& r, std::uint64_t n) noexcept {
    r.inspection = Inspection::FRAMING;
    r.coverage.container_extent_known = true;
    r.coverage.container_bytes = n;
    r.coverage.unexamined_trailing_bytes = n < r.coverage.supplied_bytes;
    r.coverage.frame_count_known = !r.coverage.untraversed_image_graph;
}
void one_frame(Result& r) noexcept {
    r.coverage.expected_frames = 1;
    r.coverage.frame_count_known = true;
}

struct BmpPlan {
    detail::IndexedBmp indexed{};
    detail::RleBmp rle{};
    detail::BitfieldBmp direct{};
    detail::Os2Bmp os2{};
};

BmpPlan bmp(Bytes b, Result& r, const Limits& l) {
    require_range(b, 0, 18);
    const auto dib = le(b, 14);
    const bool core = dib == 12;
    const bool compact = core || dib == 16;
    const bool os2 = dib == 16 || dib == 64;
    const bool windows = dib == 40 || dib == 52 || dib == 56 || dib == 108 || dib == 124;
    if (!core && !os2 && !windows)
        unavailable(Reason::UNSUPPORTED_VARIANT, "BMP DIB header profile deferred");
    require_range(b, 14, dib);
    const auto offset = le(b, 10);
    const auto depth = le(b, core ? 24 : 28, 2);
    const bool indexed = depth == 1 || depth == 4 || depth == 8;
    const auto compression = compact ? 0u : le(b, 30);
    // OS/2 compression 3 and 4 are Huffman 1D and RLE24, never Windows
    // BITFIELDS or embedded JPEG. Short headers have no compression field.
    const bool huffman = dib == 64 && depth == 1 && compression == 3;
    const bool rle = (depth == 4 && compression == 2) || (depth == 8 && compression == 1) ||
                     (dib == 64 && depth == 24 && compression == 4);
    const bool fields = (depth == 16 || depth == 32) && (compression == 3 || compression == 6);
    if (fields && !windows)
        unavailable(Reason::UNSUPPORTED_VARIANT, "unsupported direct-color BMP header");
    const bool rgb555 = !core && depth == 16 && compression == 0;
    const bool bgr = (depth == 24 || (!core && depth == 32)) && compression == 0;
    if (!bgr && !rgb555 && !fields && !rle && !huffman && !(indexed && compression == 0))
        unavailable(Reason::UNSUPPORTED_VARIANT, "unsupported BMP depth or compression");
    const auto w = le(b, 18, core ? 2 : 4);
    const auto rawh = le(b, core ? 20 : 22, core ? 2 : 4);
    if (!w || w > 0x7fffffffu || !rawh || rawh == 0x80000000u || le(b, core ? 22 : 26, 2) != 1)
        malformed("invalid BMP dimensions or planes");
    const bool topDown = (rawh & 0x80000000u) != 0;
    if (os2 && topDown)
        unavailable(Reason::UNSUPPORTED_VARIANT, "OS/2 BMP requires bottom-up rows");
    // OS/2 units, reserved word, recording order, rendering and color encoding.
    if (dib == 64 && (le(b, 54, 2) || le(b, 56, 2) || le(b, 58, 2) ||
                      le(b, 60, 2) > 3 || le(b, 70)))
        unavailable(Reason::UNSUPPORTED_VARIANT, "unsupported OS/2 BMP layout");
    r.width = w; r.height = topDown ? 0u - rawh : rawh;
    r.inspection = Inspection::HEADER;
    (void)raster(r.width, r.height, l);
    const auto headerEnd = std::uint64_t(dib) + 14;
    if (offset < headerEnd) malformed("BMP pixel/header overlap");
    const auto stride = ((std::uint64_t(w) * depth + 31) / 32) * 4;
    const auto imageSize = compact ? 0u : le(b, 34);
    if (rle && (topDown || !imageSize))
        unavailable(Reason::UNSUPPORTED_VARIANT, "BMP RLE requires bottom-up rows and a bounded image size");
    if (huffman && !imageSize)
        unavailable(Reason::UNSUPPORTED_VARIANT, "OS/2 Huffman requires a bounded image size");
    if (huffman && w > 262144)
        unavailable(Reason::LIMIT_EXCEEDED, "OS/2 Huffman row capability limit");
    // The compressed size is the hard command limit. Never consume a
    // following object or use the uncompressed stride as a stream length.
    const auto dataSize = rle || huffman ? imageSize : stride * r.height;
    require_range(b, offset, dataSize);
    const auto end = std::uint64_t(offset) + dataSize;
    const auto declared = le(b, 2);
    BmpPlan plan;
    const auto payload = b.subspan(offset, static_cast<std::size_t>(dataSize));
    const unsigned used = compact ? 0 : le(b, 46);
    if (indexed) {
        const unsigned entryBytes = core ? 3 : 4;
        const unsigned capacity = 1u << depth;
        const unsigned colors = used ? used : capacity;
        if (colors > capacity) malformed("BMP palette count exceeds bit depth");
        // An absent implicit palette is the historical deferred BMP case.
        // Never synthesize gray levels or infer a shorter palette from a gap.
        if (!used && offset == headerEnd)
            unavailable(Reason::UNSUPPORTED_VARIANT, "BMP has no embedded palette");
        const auto tableBytes = colors * entryBytes;
        if (tableBytes > offset - headerEnd) malformed("BMP palette overlaps pixels");
        const auto palette = b.subspan(static_cast<std::size_t>(headerEnd), tableBytes);
        if (huffman) {
            if (colors != 2) malformed("OS/2 Huffman requires two palette entries");
            plan.os2 = {palette, payload, depth};
        } else if (rle) plan.rle = {palette, payload, depth};
        else plan.indexed = {palette, payload, depth, entryBytes, topDown};
    } else {
        // BI_RGB16 is always RGB555. Its high bit is unused, even when set.
        std::array<std::uint32_t, 4> masks{0x7c00u, 0x03e0u, 0x001fu, 0u};
        auto tableStart = headerEnd;
        const bool requireAlpha = compression == 6;
        if (fields) {
            // INFO stores masks after its 40 bytes. V2 includes only RGB.
            // V3/V4/V5 include an alpha slot, optional for BI_BITFIELDS.
            const unsigned count = requireAlpha || dib >= 56 ? 4u : 3u;
            const auto maskEnd = 54u + 4u * count;
            if (dib == 40) tableStart = maskEnd;
            else if (maskEnd > headerEnd) malformed("BMP header lacks alpha mask slot");
            if (tableStart > offset) malformed("BMP masks overlap pixels");
            for (unsigned i = 0; i < count; ++i) masks[i] = le(b, 54u + 4u * i);
        }
        // High-color DIBs can declare a display palette after any external masks.
        if ((depth == 16 && used > 65536u) || std::uint64_t(used) * 4 > offset - tableStart)
            malformed("invalid BMP direct-color table");
        if (rle) plan.rle = {{}, payload, depth};
        else if (bgr) {
            // Larger BI_RGB headers use the original reader after the same
            // bounds, file length, palette and V5 checks as other layouts.
            if (compact) plan.os2 = {{}, payload, depth};
        } else if (!plan.direct.prepare(depth, masks, requireAlpha, payload, topDown))
            malformed("invalid BMP channel masks");
    }
    // In OS/2 cbSize can name the header alone. In this case require the
    // separately bounded payload to account for the entire supplied file.
    const bool headerSize = (core || os2) && declared == headerEnd && end == b.size();
    if (!headerSize && (declared < end || declared > b.size()))
        unavailable(Reason::UNSUPPORTED_VARIANT, indexed ? "inconsistent indexed BMP file size" :
                                                        "inconsistent direct-color BMP file size");
    if (imageSize && imageSize != dataSize)
        unavailable(Reason::UNSUPPORTED_VARIANT, indexed ? "inconsistent indexed BMP image size" :
                                                        "inconsistent direct-color BMP image size");
    if (dib == 124 && (le(b, 126) || le(b, 130) || le(b, 70) == 0x4c494e4bu || le(b, 70) == 0x4d424544u))
        unavailable(Reason::UNSUPPORTED_VARIANT, indexed ? "indexed BMP V5 color profile deferred" :
                                                        "direct-color BMP V5 color profile deferred");
    // Only the known image is covered, even if bfSize counts extra data.
    one_frame(r); framed(r, end);
    return plan;
}

constexpr auto kCrc32Table = [] {
    std::array<std::uint32_t, 256> table{};
    for (std::size_t i = 0; i < table.size(); ++i) {
        std::uint32_t value = static_cast<std::uint32_t>(i);
        for (unsigned bit = 0; bit < 8; ++bit)
            value = (value >> 1) ^ ((value & 1) ? 0xedb88320u : 0);
        table[i] = value;
    }
    return table;
}();
std::uint32_t crc(Bytes b) noexcept {
    std::uint32_t value = 0xffffffffu;
    for (auto byte : b)
        value = kCrc32Table[(value ^ byte) & 0xffu] ^ (value >> 8);
    return value ^ 0xffffffffu;
}
// Raster-related chunks are checked even for a structure-only request. The
// decoder independently checks IDAT, including every scanline and sample.
struct PngLayout {
    unsigned color = 0, depth = 0, channels = 0, entries = 0;
    bool transparency = false, background = false, significant = false, histogram = false;

    void header(Bytes data, std::uint32_t w, std::uint32_t h) {
        depth = data[8]; color = data[9];
        if (w > 0x7fffffffu || h > 0x7fffffffu) malformed("PNG dimension exceeds 31 bits");
        if (data[10] || data[11] || data[12] > 1) malformed("PNG compression, filter or interlace method");
        const bool packed = depth == 1 || depth == 2 || depth == 4;
        const bool direct = depth == 8 || depth == 16;
        switch (color) {
        case 0: if (packed || direct) channels = 1; break;
        case 2: if (direct) channels = 3; break;
        case 3: if (packed || depth == 8) channels = 1; break;
        case 4: if (direct) channels = 2; break;
        case 6: if (direct) channels = 4; break;
        }
        if (!channels) malformed("invalid PNG color type and bit depth");
    }

    // The filtered stream has its own 64 MiB codec ceiling. Row padding
    // and the filter byte belong to each nonempty pass, even for 1-bit PNG.
    void check_filtered(std::uint32_t w, std::uint32_t h, bool adam) const {
        std::uint64_t total = 0;
        const auto pass = [&](unsigned x, unsigned y, unsigned dx, unsigned dy) {
            if (w <= x || h <= y) return;
            const std::uint64_t columns = 1 + (w - 1 - x) / dx;
            const std::uint64_t rows = 1 + (h - 1 - y) / dy;
            const auto row = 1 + (columns * channels * depth + 7) / 8;
            add(total, rows * row, 64 * MiB);
        };
        if (adam) {
            pass(0,0,8,8); pass(4,0,8,8); pass(0,4,4,8); pass(2,0,4,4);
            pass(0,2,2,4); pass(1,0,2,2); pass(0,1,1,2);
        } else pass(0,0,1,1);
    }

    void palette(Bytes data) {
        if (entries || transparency || background || color == 0 || color == 4 ||
            data.empty() || data.size() > 768 || data.size() % 3)
            malformed("PNG PLTE order, color or size");
        entries = static_cast<unsigned>(data.size() / 3);
        if (color == 3 && entries > (1u << depth)) malformed("PNG palette exceeds index depth");
    }

    void samples(Bytes data) const {
        const unsigned count = (color == 0 || color == 4) ? 1 : 3;
        if (data.size() != 2 * count) malformed("PNG color key size");
        for (unsigned i = 0; i < count; ++i)
            if (be(data, i * 2, 2) >= (1u << depth)) malformed("PNG color key exceeds sample depth");
    }

    void ancillary(std::uint32_t type, Bytes data) {
        if (type == 0x74524e53u) { // tRNS
            if (transparency || color == 4 || color == 6) malformed("duplicate or forbidden PNG tRNS");
            if (color == 3) {
                if (data.empty() || data.size() > entries) malformed("PNG tRNS outside palette");
            } else samples(data);
            transparency = true;
        } else if (type == 0x624b4744u) { // bKGD
            if (background) malformed("duplicate PNG bKGD");
            if (color == 3) {
                if (data.size() != 1 || data[0] >= entries) malformed("PNG background outside palette");
            } else samples(data);
            background = true;
        } else if (type == 0x73424954u) { // sBIT
            if (significant || entries || data.size() != (color == 3 ? 3u : channels))
                malformed("PNG sBIT order or size");
            for (auto bits : data)
                if (!bits || bits > (color == 3 ? 8u : depth)) malformed("PNG significant bits outside sample");
            significant = true;
        } else { // hIST
            if (histogram || !entries || data.size() != entries * 2) malformed("PNG histogram outside palette");
            histogram = true;
        }
    }
};


// Each APNG rectangle has a separate zlib stream. Neither the two header
// bytes nor the checksum need to be contained in a single IDAT or fdAT.
struct PngStream {
    std::size_t size = 0;
    std::array<std::uint8_t, 2> header{};

    void append(Bytes data) noexcept {
        for (std::size_t i = 0; i < data.size() && size + i < header.size(); ++i)
            header[size + i] = data[i];
        size += data.size();
    }
    void finish() const {
        if (size < 8 || (header[0] & 15) != 8 || (header[0] >> 4) > 7 ||
            (header[1] & 32) || (256u * header[0] + header[1]) % 31)
            malformed("invalid PNG zlib header or length");
    }
};

std::uint32_t png(Bytes b, Result& r, const Limits& l) {
    if (b.size() > 64 * MiB) unavailable(Reason::LIMIT_EXCEEDED, "PNG/APNG input capability is 64 MiB");
    require_range(b, 0, 8);
    if (!literal(b, 0, "\x89PNG\r\n\x1a\n", 8)) malformed("PNG signature");
    bool header = false, idat = false, idatClosed = false, actl = false;
    PngLayout layout;
    PngStream stream;
    bool first_control_before_idat = false, frame_data = false;
    std::uint32_t controls = 0, declared = 0, plays = 0;
    std::uint64_t retained = 0, sequence = 0;
    std::size_t p = 8;
    while (p < b.size()) {
        require_range(b, p, 12);
        const auto n = be(b, p), type = be(b, p + 4);
        require_range(b, p + 8, std::uint64_t(n) + 4);
        if (crc(b.subspan(p + 4, std::size_t(n) + 4)) != be(b, p + 8 + n)) malformed("PNG chunk CRC");
        for (unsigned j = 0; j < 4; ++j) {
            const auto c = b[p + 4 + j];
            if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'))) malformed("PNG chunk type");
        }
        if (b[p + 6] & 32) malformed("PNG reserved chunk type bit");
        if (!header && type != 0x49484452u) malformed("PNG first chunk is not IHDR");
        if (idat && type != 0x49444154u) idatClosed = true;
        const auto data = b.subspan(p + 8, n);
        if (type == 0x49484452u) {
            if (header || n != 13) malformed("PNG IHDR shape");
            r.width = be(data, 0); r.height = be(data, 4);
            r.inspection = Inspection::HEADER;
            layout.header(data, r.width, r.height);
            (void)raster(r.width, r.height, l, 64 * MiB);
            layout.check_filtered(r.width, r.height, data[12] == 1);
            header = true;
        } else if (type == 0x504c5445u) {
            if (idat) malformed("PNG PLTE after IDAT");
            layout.palette(data);
        } else if (type == 0x74524e53u || type == 0x624b4744u ||
                   type == 0x73424954u || type == 0x68495354u) {
            if (idat) malformed("PNG color chunk after IDAT");
            layout.ancillary(type, data);
        } else if (type == 0x6163544cu) {
            if (actl || idat || n != 8) malformed("APNG acTL order or size");
            r.format = Format::APNG;
            declared = be(data, 0); plays = be(data, 4);
            if (!declared || declared > 0x7fffffffu || plays > 0x7fffffffu)
                malformed("APNG frame or play count outside range");
            count(declared, l); actl = true;
        } else if (type == 0x6663544cu) {
            if (n != 26 || be(data, 0) != sequence++ || (idat && !actl) || (!idat && controls))
                malformed("APNG frame control or sequence");
            if (data[24] > 2 || data[25] > 1) malformed("APNG disposal or blend operation");
            if (actl && controls >= declared) malformed("APNG extra frame control");
            if (idat) {
                stream.finish();
                stream = {};
                frame_data = true;
            }
            if (!controls) first_control_before_idat = !idat;
            ++controls; count(controls, l);
            const auto w = be(data, 4), h = be(data, 8), x = be(data, 12), y = be(data, 16);
            if (!idat && (x || y || w != r.width || h != r.height))
                malformed("APNG default frame must cover the canvas");
            if (x > r.width || y > r.height || w > r.width - x || h > r.height - y)
                malformed("APNG frame outside canvas");
            add(retained, raster(w, h, l, 64 * MiB), l.retained_animation_bytes);
        } else if (type == 0x66644154u) {
            if (!frame_data || n < 4 || be(data, 0) != sequence++) malformed("APNG frame data or sequence");
            stream.append(data.subspan(4));
        } else if (type == 0x49444154u) {
            if (controls && !actl) malformed("APNG missing acTL before IDAT");
            if (idatClosed) malformed("nonconsecutive PNG IDAT chunks");
            if (layout.color == 3 && !layout.entries) malformed("indexed PNG without PLTE");
            stream.append(data);
            idat = true;
        } else if (type == 0x49454e44u) {
            if (n || !idat) malformed("PNG IEND or missing IDAT");
            stream.finish();
            if (actl && controls != declared) malformed("APNG declared/control frame count mismatch");
            r.coverage.expected_frames = actl ? declared : 1;
            r.coverage.poster_present = actl && !first_control_before_idat;
            if (r.coverage.poster_present)
                add(retained, raster(r.width, r.height, l, 64 * MiB), l.retained_animation_bytes);
            framed(r, p + 12);
            if (actl) composite_budget(r, l);
            return plays;
        } else if (!(b[p + 4] & 32)) {
            unavailable(Reason::UNSUPPORTED_VARIANT, "unknown critical PNG chunk");
        }
        p += std::size_t(n) + 12;
    }
    malformed("PNG missing IEND");
}

void gif(Bytes b, Result& r, const Limits& l) {
    if (b.size() > 64 * MiB) unavailable(Reason::LIMIT_EXCEEDED, "GIF input capability is 64 MiB");
    require_range(b, 0, 13);
    if (!literal(b, 0, "GIF87a", 6) && !literal(b, 0, "GIF89a", 6))
        unavailable(Reason::UNSUPPORTED_VARIANT, "GIF version profile");
    r.width = le(b, 6, 2); r.height = le(b, 8, 2); r.inspection = Inspection::HEADER;
    (void)raster(r.width, r.height, l, 64 * MiB);
    std::size_t p = 13;
    auto table = [&](unsigned flags) -> unsigned {
        if (!(flags & 128)) return 0;
        const unsigned colors = 2u << (flags & 7);
        require_range(b, p, 3u * colors);
        p += 3u * colors;
        return colors;
    };
    auto blocks = [&] {
        for (;;) { require_range(b, p, 1); const auto n = b[p++]; if (!n) break; require_range(b, p, n); p += n; }
    };
    const auto global = table(b[10]);
    if (global && b[11] >= global) malformed("GIF global background index");
    bool control = false, loop = false;
    unsigned transparent = 0;
    bool hasTransparency = false;
    std::uint64_t retained = 0;
    while (p < b.size()) {
        const auto tag = b[p++];
        if (tag == 0x3b) {
            if (control) malformed("GIF graphic control without a frame");
            if (!r.coverage.expected_frames) malformed("GIF has no image frames");
            framed(r, p); composite_budget(r, l); return;
        }
        if (tag == 0x21) {
            require_range(b, p, 1);
            const auto label = b[p++];
            if (label == 1) unavailable(Reason::UNSUPPORTED_VARIANT, "GIF Plain Text rendering is deferred");
            if (label == 0xf9) {
                require_range(b, p, 6);
                if (control || b[p] != 4 || b[p + 5] || (b[p + 1] & 0xe0))
                    malformed("invalid or duplicate GIF graphic control");
                if (((b[p + 1] >> 2) & 7) > 3)
                    unavailable(Reason::UNSUPPORTED_VARIANT, "reserved GIF disposal method");
                control = true;
                hasTransparency = (b[p + 1] & 1) != 0;
                transparent = b[p + 4];
                p += 6;
            } else if (label == 0xff) {
                require_range(b, p, 12);
                if (b[p++] != 11) malformed("GIF application identifier size");
                const bool repeats = literal(b, p, "NETSCAPE2.0", 11) || literal(b, p, "ANIMEXTS1.0", 11);
                p += 11;
                if (repeats) {
                    require_range(b, p, 5);
                    if (loop || b[p] != 3 || b[p + 1] != 1 || b[p + 4])
                        malformed("invalid or duplicate GIF loop extension");
                    loop = true;
                    p += 5;
                } else blocks();
            } else if (label == 0xfe) {
                blocks();
            } else {
                // An unknown rendering block may itself consume the control.
                unavailable(Reason::UNSUPPORTED_VARIANT, "unknown GIF extension");
            }
            continue;
        }
        if (tag != 0x2c) malformed("GIF block introducer");
        require_range(b, p, 9);
        const auto x = le(b, p, 2), y = le(b, p + 2, 2), w = le(b, p + 4, 2), h = le(b, p + 6, 2);
        const auto size = raster(w, h, l, 64 * MiB);
        if (x > r.width || y > r.height || w > r.width - x || h > r.height - y) malformed("GIF rectangle bounds");
        const auto flags = b[p + 8]; p += 9;
        if (flags & 0x18) malformed("GIF image descriptor reserved bits");
        const auto local = table(flags);
        const auto colors = local ? local : global;
        if (!colors) unavailable(Reason::UNSUPPORTED_VARIANT, "GIF requires an external palette");
        if (hasTransparency && transparent >= colors) malformed("GIF transparent index outside active palette");
        control = hasTransparency = false;
        require_range(b, p, 2);
        const auto code_size = b[p++];
        if (code_size < 2 || code_size > 8) unavailable(Reason::UNSUPPORTED_VARIANT, "GIF LZW code-size profile");
        if (!b[p]) malformed("empty GIF image data");
        blocks();
        ++r.coverage.expected_frames; count(r.coverage.expected_frames, l);
        add(retained, size, l.retained_animation_bytes);
    }
    malformed("GIF missing trailer");
}

enum class JpegProfile { any, baseline, progressive, cmyk };
struct JpegTarget {
    JpegProfile profile;
    std::vector<std::uint8_t>& pixels;
    unsigned scans = 0;
};

bool jpeg(Bytes b, Result& r, const Limits& l, JpegTarget* target, unsigned& lines) {
    std::size_t p = 2;
    bool frame = false, progressive = false, extended = false, four = false;
    unsigned scans = 0;
    bool after_first_scan = false;
    while (p < b.size()) {
        if (b[p++] != 255) malformed("JPEG marker framing");
        while (p < b.size() && b[p] == 255) ++p;
        require_range(b, p, 1); const auto marker = b[p++];
        // T.81 B.2.5. Only the marker terminating the first entropy
        // segment can define or redefine Y. Ignore marker-like APP data.
        if (after_first_scan && marker != 220) {
            if (!r.height) unavailable(Reason::UNSUPPORTED_VARIANT, "JPEG DNL height profile deferred");
            (void)raster(r.width, r.height, l);
        }
        if (marker == 217) {
            if (!frame || !scans) malformed("JPEG missing frame or scan");
            if (target) target->scans = scans;
            one_frame(r); framed(r, p); return true;
        }
        if (marker == 0 || marker == 216 || (marker >= 208 && marker <= 215)) malformed("JPEG unexpected standalone marker");
        if (marker == 1) unavailable(Reason::UNSUPPORTED_VARIANT, "JPEG TEM profile deferred");
        require_range(b, p, 2);
        const auto length = be(b, p, 2);
        if (length < 2) malformed("JPEG segment length");
        require_range(b, p, length); const auto data = b.subspan(p + 2, length - 2);
        if (marker == 220) {
            if (!after_first_scan || data.size() != 2 || !be(data, 0, 2))
                malformed("JPEG invalid DNL");
            lines = r.height = be(data, 0, 2);
            (void)raster(r.width, r.height, l);
        }
        after_first_scan = false;
        if (marker >= 192 && marker <= 207 && marker != 196 && marker != 200 && marker != 204) {
            if (frame) malformed("JPEG duplicate frame");
            if (marker != 192 && marker != 193 && marker != 194)
                unavailable(Reason::UNSUPPORTED_VARIANT, "JPEG mode is outside 8-bit Huffman sequential/progressive profile");
            require_range(data, 0, 6);
            if (marker == 192 && data[0] != 8) malformed("JPEG baseline precision must be eight bits");
            if (data[0] != 8) unavailable(Reason::UNSUPPORTED_VARIANT, "JPEG sample precision profile");
            r.height = be(data, 1, 2); r.width = be(data, 3, 2); r.inspection = Inspection::HEADER;
            if (!data[5] || data.size() != 6u + 3u * data[5]) malformed("JPEG frame component list");
            progressive = marker == 194;
            extended = marker == 193;
            four = data[5] == 4;
            if (target && target->profile != JpegProfile::any) {
                if (target->profile == JpegProfile::cmyk) {
                    if (!four) unavailable(Reason::UNSUPPORTED_VARIANT, "Expected four-component JPEG");
                } else if ((data[5] != 1 && data[5] != 3) || extended ||
                           progressive != (target->profile == JpegProfile::progressive)) {
                    unavailable(Reason::UNSUPPORTED_VARIANT, target->profile == JpegProfile::progressive
                        ? "Expected grayscale or three-component JPEG progressive"
                        : "Expected grayscale or three-component JPEG baseline");
                }
            }
            if (data[5] != 1 && data[5] != 3 && data[5] != 4)
                unavailable(Reason::UNSUPPORTED_VARIANT, "JPEG component count profile");
            if (!r.width) malformed("zero raster dimension");
            frame = true;
        }
        if (marker == 226 && literal(data, 0, "MPF\0", 4)) r.coverage.untraversed_image_graph = true;
        p += length;
        if (marker == 218) {
            if (!frame) malformed("JPEG scan before frame");
            if (data.empty() || !data[0] || data[0] > (four ? 4 : 3) || data.size() != 4u + 2u * data[0])
                malformed(four ? "JPEG four-component scan component list" :
                          extended ? "JPEG extended scan component list" :
                          progressive ? "JPEG progressive scan component list" : "JPEG baseline scan component list");
            if (++scans > 512) unavailable(Reason::LIMIT_EXCEEDED, "JPEG scan capability is 512");
            after_first_scan = scans == 1;
            // Account for stuffed bytes, fill and restart markers; leave the
            // next segment marker for the bounded marker reader above.
            while (p < b.size()) {
                // Skip only entropy bytes which cannot start a marker.
                // Interpret every FF, including fill at the end of the input.
                const auto* next = static_cast<const std::uint8_t*>(
                    std::memchr(b.data() + p, 255, b.size() - p));
                if (!next) { p = b.size(); break; }
                p = static_cast<std::size_t>(next - b.data());
                const auto start = p++;
                while (p < b.size() && b[p] == 255) ++p;
                require_range(b, p, 1);
                const auto m = b[p];
                if (m == 0 || (m >= 208 && m <= 215)) { ++p; continue; }
                p = start; break;
            }
        }
    }
    malformed("JPEG missing EOI");
}

void tiff(Bytes b, Result& r, const Limits& l) {
    require_range(b, 0, 8);
    const bool little = b[0] == 'I';
    auto read = [&](std::uint64_t p, unsigned n) { return integer(b, p, n, little); };
    const auto magic = read(2, 2);
    if (magic != 42 && magic != 43) unavailable(Reason::UNSUPPORTED_VARIANT, "TIFF magic/profile");
    const bool big = magic == 43;
    if (big && (read(4, 2) != 8 || read(6, 2))) unavailable(Reason::UNSUPPORTED_VARIANT, "BigTIFF offset profile");
    const unsigned header = big ? 16u : 8u, count_bytes = big ? 8u : 2u;
    const unsigned entry_bytes = big ? 20u : 12u, field_bytes = big ? 8u : 4u;
    auto offset = read(big ? 8 : 4, field_bytes);
    std::vector<std::uint64_t> visited;
    bool first = true;
    while (offset) {
        if (offset < header) malformed("TIFF directory points into header");
        if (offset & 1) unavailable(Reason::UNSUPPORTED_VARIANT, "odd TIFF IFD alignment outside upstream profile");
        if (std::find(visited.begin(), visited.end(), offset) != visited.end()) malformed("TIFF IFD cycle");
        count(static_cast<std::uint32_t>(visited.size() + 1), l); visited.push_back(offset);
        const auto entries = read(offset, count_bytes);
        if (entries > 4096) unavailable(Reason::LIMIT_EXCEEDED, "TIFF per-IFD entry capability is 4096");
        require_range(b, offset + count_bytes, entries * entry_bytes + field_bytes);
        for (std::uint64_t i = 0; i < entries; ++i) {
            const auto p = offset + count_bytes + i * entry_bytes;
            const auto tag = read(p, 2), type = read(p + 2, 2), n = read(p + 4, field_bytes);
            if (tag == 330 && n) r.coverage.untraversed_image_graph = true;
            if (!first || (tag != 256 && tag != 257 && tag != 259)) continue;
            if (n != 1 || (type != 3 && type != 4 && !(big && type == 16)))
                unavailable(Reason::UNSUPPORTED_VARIANT, "TIFF scalar raster tag profile");
            const auto v = read(p + 4 + field_bytes, type == 3 ? 2 : type == 4 ? 4 : 8);
            if (tag == 259) {
                if (v != 1 && v != 2 && v != 3 && v != 4 && v != 5 && v != 7 && v != 8 && v != 32773 && v != 32946)
                    unavailable(Reason::UNSUPPORTED_VARIANT, "TIFF compression profile deferred");
            } else {
                if (v > 0xffffffffull) unavailable(Reason::LIMIT_EXCEEDED, "TIFF dimension exceeds raster interface");
                if (tag == 256) r.width = static_cast<std::uint32_t>(v); else r.height = static_cast<std::uint32_t>(v);
            }
        }
        first = false;
        offset = read(offset + count_bytes + entries * entry_bytes, field_bytes);
    }
    r.inspection = Inspection::DIRECTORY_INDEX;
    r.coverage.expected_frames = static_cast<std::uint32_t>(visited.size());
    r.coverage.frame_count_known = !r.coverage.untraversed_image_graph;
    if (!r.width || !r.height) unavailable(Reason::UNSUPPORTED_VARIANT, "TIFF primary is not an admitted raster IFD");
    (void)raster(r.width, r.height, l);
}

cpv::WebpContainer webp(Bytes b, Result& r, const Limits& l) {
    require_range(b, 0, 12);
    const auto extent = std::uint64_t(le(b, 4)) + 8;
    if (extent < 12 || extent > b.size() || (extent & 1))
        malformed("invalid WebP RIFF extent");
    auto parsed = cpv::parse_webp(b.first(static_cast<std::size_t>(extent)));
    r.width = parsed.width; r.height = parsed.height;
    r.coverage.expected_frames = static_cast<std::uint32_t>(parsed.frames.size());
    count(r.coverage.expected_frames, l); (void)raster(r.width, r.height, l);
    std::uint64_t retained = 0;
    for (const auto& f : parsed.frames)
        add(retained, raster(f.width, f.height, l), parsed.animated ? l.retained_animation_bytes : l.frame_bytes);
    framed(r, extent);
    if (parsed.animated) composite_budget(r, l);
    return parsed;
}

void hash_byte(std::uint64_t& hash, std::uint8_t value) noexcept { hash = (hash ^ value) * 1099511628211ull; }
void hash_image(std::uint64_t& hash, const cpv::Image& image) noexcept {
    for (auto value : {image.width, image.height})
        for (unsigned i = 0; i < 4; ++i) hash_byte(hash, static_cast<std::uint8_t>(value >> (8 * i)));
    for (auto value : image.pixels) hash_byte(hash, value);
}
void rectangle(Result& r, const cpv::Image& image, bool poster = false) {
    if (!image.width || !image.height || std::uint64_t(image.width) * image.height > 256 * MiB / 4 ||
        std::uint64_t(image.width) * image.height * 4 != image.pixels.size())
        unavailable(Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "upstream raster contract mismatch");
    hash_image(r.rectangle_digest, image); r.decoded_pixel_bytes += image.pixels.size();
    if (poster) r.coverage.poster_decoded = true; else ++r.coverage.decoded_frames;
}
void canvas(Result& r, const cpv::Image& image) noexcept {
    hash_image(r.canvas_digest, image); r.composited_pixel_bytes += image.pixels.size(); ++r.coverage.composited_frames;
}
class ApngValidation final : public cpv::ApngFrameSink {
    Result& result_;
    std::uint32_t plays_;
    detail::ApngPlayback playback_;

    void check(const cpv::Apng& info) const {
        if (info.width != result_.width || info.height != result_.height || info.plays != plays_ ||
            info.default_is_frame == result_.coverage.poster_present)
            unavailable(Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "APNG disagrees with preflight");
    }
public:
    ApngValidation(Result& result, std::uint32_t plays)
        : result_(result), plays_(plays),
          playback_(result.width, result.height, result.coverage.expected_frames, plays) {}
    void on_poster(const cpv::Apng& info, const cpv::Image& poster) override {
        check(info);
        const auto& c = result_.coverage;
        if (!c.poster_present || c.poster_decoded || c.decoded_frames ||
            poster.width != info.width || poster.height != info.height)
            unavailable(Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "APNG poster mismatch");
        rectangle(result_, poster, true);
    }
    void on_frame(const cpv::Apng& info, const cpv::ApngFrame& frame) override {
        check(info);
        const auto& c = result_.coverage;
        if (c.poster_present != c.poster_decoded || c.decoded_frames >= c.expected_frames)
            unavailable(Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "APNG frame order mismatch");
        // Validate each declared frame once, regardless of the play count.
        const auto& shown = playback_.show(c.decoded_frames, frame);
        rectangle(result_, frame.image);
        canvas(result_, shown);
    }
};
class GifValidation final : public cpv::GifFrameSink {
    Result& result_;
    std::optional<cpv::GifCanvas> screen_;
public:
    explicit GifValidation(Result& result) : result_(result) {}
    void on_frame(const cpv::Gif& current) override {
        if (current.frames.size() != 1 || current.width != result_.width || current.height != result_.height ||
            result_.coverage.decoded_frames >= result_.coverage.expected_frames)
            unavailable(Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "GIF frame disagrees with preflight");
        if (!screen_) screen_.emplace(current);
        const auto& frame = current.frames.front();
        rectangle(result_, frame.image);
        canvas(result_, screen_->show(frame));
    }
};
void still(Result& r, const cpv::Image& image) {
    rectangle(r, image);
    r.canvas_digest = r.rectangle_digest;
    r.composited_pixel_bytes += image.pixels.size();
    ++r.coverage.composited_frames;
    r.width = image.width; r.height = image.height;
}
void finish(Result& r) noexcept {
    const auto& c = r.coverage;
    if (c.frame_count_known && c.expected_frames && c.decoded_frames == c.expected_frames &&
        c.composited_frames == c.expected_frames && (!c.poster_present || c.poster_decoded) &&
        !c.untraversed_image_graph && !c.unexamined_trailing_bytes) {
        r.status = Status::FULL_DECODE; r.reason = Reason::NONE;
    } else {
        r.status = Status::STRUCTURE_ONLY; r.reason = Reason::PARTIAL_IMAGE_COVERAGE;
        message(r, "primary raster decoded; complete document image coverage is not established");
    }
}
} // namespace

static Result validate_image(Bytes bytes, const Options& options, JpegTarget* target,
                             cpv::WebpContainer* webp_info = nullptr, WebpSink* webp_sink = nullptr) noexcept {
    Result r; r.coverage.supplied_bytes = bytes.size(); r.format = sniff(bytes);
    bool typed_jpeg = false;
    try {
        const auto& l = options.limits;
        if (!l.input_bytes || l.input_bytes > 256 * MiB || !l.frame_bytes || l.frame_bytes > 256 * MiB ||
            !l.retained_animation_bytes || l.retained_animation_bytes > 128 * MiB ||
            !l.composited_bytes || l.composited_bytes > 512 * MiB || !l.frames || l.frames > 4096)
            unavailable(Reason::INVALID_REQUEST, "limits may only narrow the bounded native profile");
        if (bytes.size() > l.input_bytes) unavailable(Reason::LIMIT_EXCEEDED, "input capability limit");
        if (r.format == Format::UNKNOWN) unavailable(Reason::UNKNOWN_FORMAT, "unrecognized format signature");
        if (target && r.format != Format::JPEG)
            unavailable(Reason::UNSUPPORTED_VARIANT, "Expected a JPEG signature");
        if (webp_info && r.format != Format::WEBP)
            unavailable(Reason::UNSUPPORTED_VARIANT, "Expected a WebP signature");
        if (r.format == Format::HEIF || r.format == Format::AVIF)
            unavailable(Reason::DEFERRED_CODEC, "upstream codec exists; not imported/qualified in P5.1");
        cpv::WebpContainer parsed;
        BmpPlan bitmap;
        unsigned lines = 0;
        std::uint32_t plays = 0;
        switch (r.format) {
        case Format::BMP: bitmap = bmp(bytes, r, l); break;
        case Format::GIF: gif(bytes, r, l); break;
        case Format::PNG: plays = png(bytes, r, l); break;
        case Format::JPEG: typed_jpeg = jpeg(bytes, r, l, target, lines); break;
        case Format::TIFF: tiff(bytes, r, l); break;
        case Format::WEBP: parsed = webp(bytes, r, l); break;
        default: unavailable(Reason::UNKNOWN_FORMAT, "unhandled codec format");
        }
        if (raster(r.width, r.height, l) > l.composited_bytes)
            unavailable(Reason::LIMIT_EXCEEDED, "displayed raster work capability limit");
        if (!options.decode_pixels) {
            r.status = Status::STRUCTURE_ONLY; r.reason = Reason::STRUCTURE_REQUESTED;
            message(r, "bounded structural preflight only; compressed samples are not validated"); return r;
        }
        r.decode_attempted = true;
        switch (r.format) {
        case Format::BMP:
            if (bitmap.indexed.depth || bitmap.rle.depth || bitmap.direct.ready() || bitmap.os2.depth) {
                cpv::Image image{r.width, r.height,
                    std::vector<std::uint8_t>(std::size_t(r.width) * r.height * 4)};
                if (bitmap.rle.depth) {
                    const auto end = bitmap.rle.decode(r.width, r.height, image.pixels);
                    if (!end.consumed) malformed("invalid BMP RLE command stream or missing end marker");
                    // A valid end marker can precede the declared end of the
                    // compressed region. Never count the unexamined tail.
                    framed(r, r.coverage.container_bytes - bitmap.rle.stream.size() + end.consumed);
                    if (!end.covered)
                        unavailable(Reason::UNSUPPORTED_VARIANT, "BMP RLE ended without complete row coverage");
                } else if (bitmap.os2.depth) {
                    if (!bitmap.os2.decode(r.width, r.height, image.pixels))
                        malformed("invalid short BMP raster or OS/2 Huffman stream");
                } else if (bitmap.indexed.depth) {
                    if (!bitmap.indexed.decode(r.width, r.height, image.pixels))
                        malformed("BMP pixel references an absent palette entry");
                } else if (!bitmap.direct.decode(r.width, r.height, image.pixels)) {
                    malformed("incomplete BMP direct-color raster");
                }
                still(r, image);
            } else {
                still(r, cpv::decode_bmp(bytes));
            }
            break;
        case Format::PNG:
            // Decode exactly the framed object. finish() keeps any suffix
            // visible as incomplete coverage of the supplied bytes.
            still(r, cpv::decode_png(bytes.first(static_cast<std::size_t>(r.coverage.container_bytes))));
            break;
        case Format::JPEG: {
            auto image = cpv::decode_checked_jpeg(bytes.first(static_cast<std::size_t>(r.coverage.container_bytes)), lines);
            if (image.width != r.width || image.height != r.height)
                unavailable(Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "JPEG dimensions disagree with frame");
            still(r, image);
            finish(r);
            if (target && r.complete()) target->pixels.swap(image.pixels);
            return r;
        }
        case Format::TIFF: still(r, cpv::decode_tiff(bytes)); break;
        case Format::APNG: {
            ApngValidation sink(r, plays);
            cpv::visit_apng(bytes.first(static_cast<std::size_t>(r.coverage.container_bytes)), sink);
            break;
        }
        case Format::GIF: {
            GifValidation sink(r);
            // Only the first container is framed. The coverage gate preserves
            // the unexamined suffix even when its leading animation succeeds.
            cpv::visit_gif(bytes.first(static_cast<std::size_t>(r.coverage.container_bytes)), sink);
            break;
        }
        case Format::WEBP: {
            const auto object = bytes.first(static_cast<std::size_t>(r.coverage.container_bytes));
            std::optional<cpv::WebpCanvas> screen;
            if (parsed.animated) screen.emplace(parsed.width, parsed.height);
            for (std::size_t i = 0; i < parsed.frames.size(); ++i) {
                const auto& f = parsed.frames[i];
                auto image = cpv::decode_webp_frame(object, f);
                if (!screen) {
                    still(r, image);
                    if (webp_sink) webp_sink->frame(parsed, i, image.pixels, image.pixels);
                    break;
                }
                cpv::WebpAnimationFrame frame{std::move(image), f.x, f.y, f.duration_ms,
                    f.dispose_background, f.no_blend, f.codec, f.alpha_hint};
                rectangle(r, frame.image);
                const auto& shown = screen->show(frame);
                canvas(r, shown);
                if (webp_sink) webp_sink->frame(parsed, i, frame.image.pixels, shown.pixels);
            }
            finish(r);
            if (webp_info && r.complete()) *webp_info = std::move(parsed);
            return r;
        }
        default: unavailable(Reason::UNKNOWN_FORMAT, "unhandled pixel decoder");
        }
        finish(r);
    } catch (const Stop& s) {
        r.status = s.status; r.reason = s.reason; message(r, s.text);
    } catch (const cpv::WebpDataError& e) {
        r.status = Status::DECODE_FAILED; r.reason = Reason::MALFORMED_STRUCTURE; message(r, e.what());
    } catch (const cpv::WebpLimitError& e) {
        r.status = Status::CODEC_UNAVAILABLE; r.reason = Reason::LIMIT_EXCEEDED; message(r, e.what());
    } catch (const cpv::WebpProfileError& e) {
        r.status = Status::CODEC_UNAVAILABLE; r.reason = Reason::UNSUPPORTED_VARIANT; message(r, e.what());
    } catch (const cpv::JpegDataError& e) {
        r.status = typed_jpeg ? Status::DECODE_FAILED : Status::CODEC_UNAVAILABLE;
        r.reason = typed_jpeg ? Reason::MALFORMED_STRUCTURE : Reason::UPSTREAM_REJECTION_UNCLASSIFIED;
        message(r, e.what());
    } catch (const cpv::JpegProfileError& e) {
        r.status = Status::CODEC_UNAVAILABLE;
        r.reason = typed_jpeg ? Reason::UNSUPPORTED_VARIANT : Reason::UPSTREAM_REJECTION_UNCLASSIFIED;
        message(r, e.what());
    } catch (const cpv::JpegLimitError& e) {
        r.status = Status::CODEC_UNAVAILABLE;
        r.reason = typed_jpeg ? Reason::LIMIT_EXCEEDED : Reason::UPSTREAM_REJECTION_UNCLASSIFIED;
        message(r, e.what());
    } catch (const cpv::PngRasterError& e) {
        r.status = Status::DECODE_FAILED; r.reason = Reason::MALFORMED_STRUCTURE; message(r, e.what());
    } catch (const cpv::GifDataAfterEnd& e) {
        r.status = Status::DECODE_FAILED; r.reason = Reason::MALFORMED_STRUCTURE; message(r, e.what());
    } catch (const std::bad_alloc&) {
        r.status = Status::CODEC_UNAVAILABLE; r.reason = Reason::RESOURCE_UNAVAILABLE; message(r, "allocation unavailable");
    } catch (const std::exception& e) {
        r.status = Status::CODEC_UNAVAILABLE; r.reason = Reason::UPSTREAM_REJECTION_UNCLASSIFIED; message(r, e.what());
    } catch (...) {
        r.status = Status::CODEC_UNAVAILABLE; r.reason = Reason::UPSTREAM_REJECTION_UNCLASSIFIED; message(r, "unclassified upstream exception");
    }
    return r;
}

Result validate(Bytes bytes, const Options& options) noexcept {
    return validate_image(bytes, options, nullptr);
}

Webp decode_webp(Bytes bytes, const Options& options, WebpSink* sink) noexcept {
    Webp out;
    out.evidence = validate_image(bytes, options, nullptr, &out.info, sink);
    return out;
}

Jpeg decode_jpeg(Bytes bytes, const Options& options) noexcept {
    Jpeg result;
    JpegTarget target{JpegProfile::any, result.pixels};
    result.evidence = validate_image(bytes, options, &target);
    if (result.evidence.complete()) result.scans = target.scans;
    return result;
}

BaselineJpeg decode_baseline_jpeg(Bytes bytes, const Options& options) noexcept {
    BaselineJpeg result;
    JpegTarget target{JpegProfile::baseline, result.pixels};
    result.evidence = validate_image(bytes, options, &target);
    return result;
}

ProgressiveJpeg decode_progressive_jpeg(Bytes bytes, const Options& options) noexcept {
    ProgressiveJpeg result;
    JpegTarget target{JpegProfile::progressive, result.pixels};
    result.evidence = validate_image(bytes, options, &target);
    if (result.evidence.complete()) result.scans = target.scans;
    return result;
}

CmykJpeg decode_cmyk_jpeg(Bytes bytes, const Options& options) noexcept {
    CmykJpeg result;
    JpegTarget target{JpegProfile::cmyk, result.pixels};
    result.evidence = validate_image(bytes, options, &target);
    if (result.evidence.complete()) result.scans = target.scans;
    return result;
}

const char* name(Format f) noexcept {
    switch (f) {
    case Format::UNKNOWN:return "UNKNOWN";case Format::BMP:return "BMP";case Format::GIF:return "GIF";
    case Format::PNG:return "PNG";case Format::APNG:return "APNG";case Format::JPEG:return "JPEG";
    case Format::TIFF:return "TIFF";case Format::WEBP:return "WEBP";case Format::HEIF:return "HEIF";case Format::AVIF:return "AVIF";
    } return "UNKNOWN";
}
const char* name(Status s) noexcept {
    switch (s) {
    case Status::STRUCTURE_ONLY:return "STRUCTURE_ONLY";case Status::CODEC_UNAVAILABLE:return "CODEC_UNAVAILABLE";
    case Status::DECODE_FAILED:return "DECODE_FAILED";case Status::FULL_DECODE:return "FULL_DECODE";
    } return "CODEC_UNAVAILABLE";
}
const char* name(Reason r) noexcept {
    switch (r) {
    case Reason::NONE:return "NONE";case Reason::STRUCTURE_REQUESTED:return "STRUCTURE_REQUESTED";
    case Reason::UNKNOWN_FORMAT:return "UNKNOWN_FORMAT";case Reason::DEFERRED_CODEC:return "DEFERRED_CODEC";
    case Reason::UNSUPPORTED_VARIANT:return "UNSUPPORTED_VARIANT";case Reason::LIMIT_EXCEEDED:return "LIMIT_EXCEEDED";
    case Reason::INVALID_REQUEST:return "INVALID_REQUEST";case Reason::MALFORMED_STRUCTURE:return "MALFORMED_STRUCTURE";
    case Reason::UPSTREAM_REJECTION_UNCLASSIFIED:return "UPSTREAM_REJECTION_UNCLASSIFIED";
    case Reason::RESOURCE_UNAVAILABLE:return "RESOURCE_UNAVAILABLE";case Reason::PARTIAL_IMAGE_COVERAGE:return "PARTIAL_IMAGE_COVERAGE";
    } return "UPSTREAM_REJECTION_UNCLASSIFIED";
}
const char* name(Inspection i) noexcept {
    switch (i) {
    case Inspection::SIGNATURE_ONLY:return "SIGNATURE_ONLY";case Inspection::HEADER:return "HEADER";
    case Inspection::FRAMING:return "FRAMING";case Inspection::DIRECTORY_INDEX:return "DIRECTORY_INDEX";
    } return "SIGNATURE_ONLY";
}
} // namespace jpegsnoop::codecs
