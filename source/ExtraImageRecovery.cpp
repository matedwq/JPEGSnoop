// JPEGsnoop Modern 1.8.6.4.6.6 - independent image-family carver.
// GPL-2.0-or-later. Legacy JPEG, PNG, WebP, TIFF and RAW code is unchanged.
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
#include "native_app/RecoveredMedia.h"
namespace mediaapp=jpegsnoop::app;
#endif
#include "ExtraImageRecovery.h"
#include "ExportSizeRange.h"
#include "SafeExport.h"

#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <limits>
#include <memory>
#include <vector>

#if defined(_M_X64) || defined(__SSE2__)
#include <emmintrin.h>
#ifdef _MSC_VER
#include <intrin.h>
#endif
#elif defined(_M_ARM64) || defined(__aarch64__)
#if defined(_MSC_VER) && !defined(__clang__)
#include <arm64_neon.h>
#else
#include <arm_neon.h>
#endif
#endif

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#include <objbase.h>
#include <wincodec.h>
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "windowscodecs.lib")
#endif
#endif

namespace modernextra {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;
constexpr std::size_t kBlock = 1024 * 1024;
constexpr std::uint64_t kObjectLimit = 128ULL * 1024 * 1024 * 1024;
constexpr std::uint64_t kUnknownLimit = 64ULL * 1024 * 1024;
constexpr unsigned kBoxLimit = 1000000;

// Preserve the scalar tail, including candidates that need the next
// block's lookahead. In the vector body test two necessary bytes at
// each position. Zero and FF runs need no per-byte parser dispatch.
bool MayStartExtra(unsigned char byte)
{
    return byte == 40 || byte == 'G' || byte == 'B' || byte == '8' ||
        byte == 0 || byte == 0xff;
}

std::size_t NextSignatureLead(const unsigned char* data, std::size_t start,
                              std::size_t limit)
{
#if defined(_M_X64) || defined(__SSE2__)
    while (start + 19 <= limit) {
        const auto load = [&](unsigned n) {
            return _mm_loadu_si128(reinterpret_cast<const __m128i*>(data+start+n));
        };
        const auto first=load(0), second=load(1);
        const auto pair=[&](__m128i other, unsigned a, unsigned b) {
            return _mm_and_si128(_mm_cmpeq_epi8(first,_mm_set1_epi8(static_cast<char>(a))),
                                 _mm_cmpeq_epi8(other,_mm_set1_epi8(static_cast<char>(b))));
        };
        const auto bitmap=_mm_or_si128(pair(second,40,0),pair(second,'B','M'));
        const auto graphic=_mm_or_si128(pair(second,'G','I'),pair(second,'8','B'));
        const auto raw=_mm_or_si128(pair(second,255,0x4f),pair(second,255,0x0a));
        const auto hits=_mm_or_si128(_mm_or_si128(bitmap,graphic),
                                    _mm_or_si128(raw,pair(load(3),0,12)));
        const unsigned mask=static_cast<unsigned>(_mm_movemask_epi8(hits));
        if (mask) {
#ifdef _MSC_VER
            unsigned long position = 0;
            _BitScanForward(&position, mask);
            return start + static_cast<std::size_t>(position);
#else
            return start + static_cast<std::size_t>(__builtin_ctz(mask));
#endif
        }
        start+=16;
    }
#elif defined(_M_ARM64) || defined(__aarch64__)
    while (start + 19 <= limit) {
        const auto first=vld1q_u8(data+start), second=vld1q_u8(data+start+1);
        const auto pair=[&](uint8x16_t other, unsigned char a, unsigned char b) {
            return vandq_u8(vceqq_u8(first,vdupq_n_u8(a)), vceqq_u8(other,vdupq_n_u8(b)));
        };
        const auto bitmap=vorrq_u8(pair(second,40,0),pair(second,'B','M'));
        const auto graphic=vorrq_u8(pair(second,'G','I'),pair(second,'8','B'));
        const auto raw=vorrq_u8(pair(second,255,0x4f),pair(second,255,0x0a));
        const auto hits=vorrq_u8(vorrq_u8(bitmap,graphic),
                                 vorrq_u8(raw,pair(vld1q_u8(data+start+3),0,12)));
        const auto lanes=vreinterpretq_u64_u8(hits);
        if (vgetq_lane_u64(lanes,0) || vgetq_lane_u64(lanes,1)) {
            unsigned char values[16];
            vst1q_u8(values,hits);
            for (unsigned i=0;i<16;++i) if (values[i]) return start+i;
        }
        start+=16;
    }
#endif
    while (start < limit && !MayStartExtra(data[start])) ++start;
    return start;
}

File Open(const std::wstring& path, const wchar_t* mode, int* error = nullptr)
{
    FILE* handle = nullptr;
#ifdef _WIN32
    const errno_t code = _wfopen_s(&handle, path.c_str(), mode);
    if (error) *error = static_cast<int>(code);
#else
    const std::string narrow(path.begin(), path.end());
    const std::wstring wideMode(mode);
    handle = std::fopen(narrow.c_str(),
        std::string(wideMode.begin(), wideMode.end()).c_str());
    if (error) *error = handle ? 0 : errno;
#endif
    return File(handle, &std::fclose);
}

bool Seek(FILE* file, std::uint64_t at)
{
    if (at > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
        return false;
#ifdef _WIN32
    return _fseeki64(file, static_cast<__int64>(at), SEEK_SET) == 0;
#else
    return fseeko(file, static_cast<off_t>(at), SEEK_SET) == 0;
#endif
}

bool Size(FILE* file, std::uint64_t& size)
{
#ifdef _WIN32
    if (_fseeki64(file, 0, SEEK_END)) return false;
    const __int64 value = _ftelli64(file);
#else
    if (fseeko(file, 0, SEEK_END)) return false;
    const off_t value = ftello(file);
#endif
    if (value < 0) return false;
    size = static_cast<std::uint64_t>(value);
    return Seek(file, 0);
}

bool Read(FILE* file, std::uint64_t at, unsigned char* bytes, std::size_t count)
{
    return Seek(file, at) && std::fread(bytes, 1, count, file) == count;
}

std::uint64_t Be(const unsigned char* bytes, unsigned n)
{
    std::uint64_t v = 0;
    for (unsigned i = 0; i < n; ++i) v = (v << 8) | bytes[i];
    return v;
}

std::uint64_t Le(const unsigned char* bytes, unsigned n)
{
    std::uint64_t v = 0;
    for (unsigned i = 0; i < n; ++i)
        v |= static_cast<std::uint64_t>(bytes[i]) << (i * 8);
    return v;
}

void PutLe(unsigned char* bytes, std::uint64_t value, unsigned n)
{
    for (unsigned i = 0; i < n; ++i)
        bytes[i] = static_cast<unsigned char>((value >> (i * 8)) & 0xff);
}

struct Reader {
    FILE* file;
    std::uint64_t start;
    std::uint64_t limit;
    Reader(FILE* f, std::uint64_t at, std::uint64_t bytes) :
        file(f), start(at), limit(std::min(bytes, kObjectLimit)) {}
    bool Get(std::uint64_t at, unsigned char* out, std::size_t count) const {
        return at <= limit && count <= limit - at &&
            Read(file, start + at, out, count);
    }
    bool Number(std::uint64_t at, unsigned n, std::uint64_t& v, bool little = false) const {
        unsigned char raw[8] = {};
        if (n > 8 || !Get(at, raw, n)) return false;
        v = little ? Le(raw, n) : Be(raw, n);
        return true;
    }
};

bool Multiply(std::uint64_t a, std::uint64_t b, std::uint64_t& product)
{
    if (a && b > kObjectLimit / a) return false;
    product = a * b;
    return true;
}

bool Add(std::uint64_t a, std::uint64_t b, std::uint64_t& sum)
{
    if (a > kObjectLimit || b > kObjectLimit - a) return false;
    sum = a + b;
    return true;
}

Inspection Invalid() { return Inspection(); }

Inspection Finish(const std::string& format, std::uint64_t bytes,
                  bool complete, const std::string& reason)
{
    Inspection info;
    info.format = format;
    info.bytes = bytes;
    info.complete = complete;
    info.verdict = complete ? "CONTAINER_OK" : "PARTIAL_CONTAINER";
    info.detail = reason;
    return info;
}

struct Box {
    std::uint64_t at = 0;
    std::uint64_t bytes = 0;
    unsigned header = 8;
    char type[5] = {};
    bool openEnded = false;
};

bool BoxAt(const Reader& input, std::uint64_t at, Box& box)
{
    unsigned char h[16] = {};
    if (!input.Get(at, h, 8)) return false;
    for (unsigned i = 4; i < 8; ++i)
        if (h[i] < 32 || h[i] > 126) return false;
    box = Box();
    box.at = at;
    box.bytes = Be(h, 4);
    std::memcpy(box.type, h + 4, 4);
    if (box.bytes == 1) {
        if (!input.Get(at, h, 16)) return false;
        box.header = 16;
        box.bytes = Be(h + 8, 8);
    } else if (box.bytes == 0) {
        box.openEnded = true;
        return true;
    }
    return box.bytes >= box.header;
}

bool Is(const Box& b, const char* t) { return std::memcmp(b.type, t, 4) == 0; }

std::wstring Wide(const std::string& s)
{
    return std::wstring(s.begin(), s.end());
}

File OpenUnique(const std::wstring& desired, std::wstring& actual)
{
    const std::wstring fitted = safeexport::detail::FitComponentName(desired);
    const std::size_t dot = fitted.find_last_of(L'.');
    for (unsigned index = 0; index < 1000000; ++index) {
        std::wstring candidate = fitted;
        if (index) {
            wchar_t suffix[24] = {};
#ifdef _WIN32
            swprintf_s(suffix, 24, L".run%06u", index);
#else
            std::swprintf(suffix, 24, L".run%06u", index);
#endif
            candidate.insert(dot == std::wstring::npos ? candidate.size() : dot,
                suffix);
        }
        int code = 0;
        File f = Open(candidate, L"wbx", &code);
        if (f) { actual = candidate; return f; }
        if (code != EEXIST) break;
    }
    return File(nullptr, &std::fclose);
}

bool Copy(FILE* source, std::uint64_t offset, std::uint64_t length,
          const std::wstring& wanted, std::wstring& result)
{
	return safeexport::CopyRange(source, offset, length, wanted, result);
}

bool Selected(const std::vector<std::string>& formats, const std::string& format)
{
    return std::find(formats.begin(), formats.end(), format) != formats.end();
}

// --- Format-specific parsers follow ---

bool GifBlocks(const Reader& r, std::uint64_t& at)
{
    for (unsigned n = 0; n < kBoxLimit; ++n) {
        unsigned char count = 0;
        if (!r.Get(at++, &count, 1)) return false;
        if (!count) return true;
        if (count > r.limit - at) return false;
        at += count;
    }
    return false;
}

Inspection ParseGif(const Reader& r)
{
    unsigned char header[13] = {};
    if (!r.Get(0, header, 13) ||
        (std::memcmp(header, "GIF87a", 6) &&
         std::memcmp(header, "GIF89a", 6))) return Invalid();
    if (!Le(header + 6, 2) || !Le(header + 8, 2)) return Invalid();
    std::uint64_t pos = 13;
    if (header[10] & 0x80)
        pos += 3ULL * (1u << ((header[10] & 7) + 1));
    if (pos > r.limit) return Invalid();
    unsigned frames = 0;
    for (unsigned n = 0; n < kBoxLimit; ++n) {
        unsigned char tag = 0;
        if (!r.Get(pos, &tag, 1)) break;
        if (tag == 0x3b && frames)
            return Finish("GIF", pos + 1, true, "GIF trailer and image blocks found");
        if (tag == 0x21) { // Extension labels and data sub-blocks.
            if (pos + 2 > r.limit) break;
            pos += 2;
            if (!GifBlocks(r, pos)) break;
        } else if (tag == 0x2c) { // Image descriptor.
            unsigned char d[10] = {};
            if (!r.Get(pos, d, 10) || !Le(d + 5, 2) || !Le(d + 7, 2)) break;
            pos += 10;
            if (d[9] & 0x80)
                pos += 3ULL * (1u << ((d[9] & 7) + 1));
            unsigned char lzw = 0;
            if (!r.Get(pos++, &lzw, 1) || lzw < 2 || lzw > 8) break;
            if (!GifBlocks(r, pos)) break;
            ++frames;
        } else {
            break;
        }
    }
    if (!frames || pos > r.limit) return Invalid();
    Inspection info = Finish("GIF", pos, false,
        "GIF image blocks complete, but final trailer is missing");
    info.repairable = true;
    info.appendGifTrailer = true;
    return info;
}

Inspection ParseBmp(const Reader& r)
{
    unsigned char header[54] = {};
    // BITMAPCOREHEADER needs only 26 bytes including BITMAPFILEHEADER.
    // Read the DIB size before requesting the longer Windows header.
    if (!r.Get(0, header, 18) || header[0] != 'B' || header[1] != 'M')
        return Invalid();
    const std::uint64_t declared = Le(header + 2, 4);
    const std::uint64_t pixelsAt = Le(header + 10, 4);
    const std::uint64_t dib = Le(header + 14, 4);
    if (!r.Get(18, header + 18, dib == 12 ? 8 : 36)) return Invalid();
    if ((dib != 12 && (dib < 40 || dib > 124)) ||
        pixelsAt < 14 + dib || pixelsAt >= r.limit) return Invalid();
    std::uint64_t width = 0, height = 0, planes = 0, depth = 0;
    std::uint64_t compression = 0, dataSize = 0;
    if (dib == 12) {
        width = Le(header + 18, 2);
        height = Le(header + 20, 2);
        planes = Le(header + 22, 2);
        depth = Le(header + 24, 2);
    } else {
        width = Le(header + 18, 4);
        const std::uint64_t signedHeight = Le(header + 22, 4);
        height = signedHeight & 0x80000000ULL ?
            0x100000000ULL - signedHeight : signedHeight;
        planes = Le(header + 26, 2);
        depth = Le(header + 28, 2);
        compression = Le(header + 30, 4);
        dataSize = Le(header + 34, 4);
    }
    if (!width || !height || width > 300000 || height > 300000 ||
        planes != 1 ||
        (depth != 1 && depth != 4 && depth != 8 &&
         depth != 16 && depth != 24 && depth != 32) || compression > 13)
        return Invalid();
    std::uint64_t expected = 0;
    if (compression == 0 || compression == 3 || compression == 6) {
        std::uint64_t bits = 0, rows = 0, bytes = 0;
        if (!Multiply(width, depth, bits) || !Add(bits, 31, bits)) return Invalid();
        rows = (bits / 32) * 4;
        if (!Multiply(rows, height, bytes) || !Add(pixelsAt, bytes, expected))
            return Invalid();
    } else if (dataSize) {
        if (!Add(pixelsAt, dataSize, expected)) return Invalid();
    }
    if (declared >= pixelsAt && declared <= r.limit &&
        (!expected || expected <= declared))
        return Finish("BMP", declared, true, "BMP dimensions and declared length validated");
    if (expected > pixelsAt && expected <= r.limit && expected <= 0xffffffffULL) {
        Inspection info = Finish("BMP", expected, false,
            "BMP header file size contradicts validated pixel payload size");
        info.repairable = true;
        info.patchAt = 2;
        info.patchBytes = 4;
        info.patchValue = expected;
        return info;
    }
    if (declared >= pixelsAt && declared <= r.limit)
        return Finish("BMP", declared, false, "BMP pixel payload truncated");
    return Invalid();
}

Inspection ParsePsd(const Reader& r, bool standalone)
{
    unsigned char h[26] = {};
    if (!r.Get(0, h, 26) || std::memcmp(h, "8BPS", 4)) return Invalid();
    const std::uint64_t version = Be(h + 4, 2);
    if (version != 1 && version != 2) return Invalid();
    for (unsigned i = 6; i < 12; ++i) if (h[i]) return Invalid();
    const std::uint64_t channels = Be(h + 12, 2),
        height = Be(h + 14, 4), width = Be(h + 18, 4),
        depth = Be(h + 22, 2), mode = Be(h + 24, 2);
    if (!channels || channels > 56 || !height || !width ||
        height > 300000 || width > 300000 ||
        (depth != 1 && depth != 8 && depth != 16 && depth != 32) || mode > 9)
        return Invalid();
    const std::string format = version == 2 ? "PSB" : "PSD";
    std::uint64_t pos = 26, length = 0;
    for (unsigned section = 0; section < 3; ++section) {
        const unsigned sizeBytes = section == 2 && version == 2 ? 8 : 4;
        if (!r.Number(pos, sizeBytes, length)) return Invalid();
        if (!Add(pos, sizeBytes, pos) || !Add(pos, length, pos) || pos > r.limit)
            return Invalid();
    }
    std::uint64_t method = 0;
    if (!r.Number(pos, 2, method) || !Add(pos, 2, pos)) return Invalid();
    if (method == 0) { // Raw channel planes.
        std::uint64_t bytes = 0;
        if (depth == 1) {
            if (!Multiply((width + 7) / 8, height, bytes) ||
                !Multiply(bytes, channels, bytes)) return Invalid();
        } else {
            if (!Multiply(width, height, bytes) ||
                !Multiply(bytes, channels, bytes) ||
                !Multiply(bytes, depth / 8, bytes)) return Invalid();
        }
        if (!Add(pos, bytes, pos)) return Invalid();
        if (pos <= r.limit)
            return Finish(format, pos, true, "Photoshop raw channel data length validated");
        return Finish(format, r.limit, false, "Photoshop raw channel data truncated");
    }
    if (method == 1) { // PackBits row table: 2-byte PSD, 4-byte PSB.
        std::uint64_t rows = 0, tableBytes = 0;
        const unsigned widthBytes = version == 2 ? 4 : 2;
        if (!Multiply(channels, height, rows) ||
            !Multiply(rows, widthBytes, tableBytes) ||
            tableBytes > r.limit - pos) return Invalid();
        std::uint64_t dataAt = 0;
        if (!Add(pos, tableBytes, dataAt)) return Invalid();
        const std::uint64_t rowTableEnd = dataAt;
        std::vector<unsigned char> block(65536);
        while (pos < rowTableEnd) {
            const std::size_t take = static_cast<std::size_t>(
                std::min<std::uint64_t>(rowTableEnd - pos, block.size()));
            if (!r.Get(pos, block.data(), take)) return Invalid();
            for (std::size_t offset = 0; offset < take; offset += widthBytes)
                if (!Add(dataAt, Be(block.data() + offset, widthBytes), dataAt))
                    return Invalid();
            pos += take;
        }
        if (dataAt <= r.limit)
            return Finish(format, dataAt, true, "Photoshop RLE row lengths validated");
        return Finish(format, r.limit, false, "Photoshop RLE pixel data truncated");
    }
    if ((method == 2 || method == 3) && standalone)
        return Finish(format, r.limit, true,
            "Standalone Photoshop ZIP stream preserved; pixel end not parsed");
    if (method == 2 || method == 3)
        return Finish(format, std::min(r.limit, pos + kUnknownLimit), false,
            "Embedded Photoshop ZIP stream: unknown compressed end; prefix only");
    return Invalid();
}

bool J2kHeader(const Reader& r, std::uint64_t offset)
{
    unsigned char h[42] = {};
    if (!r.Get(offset, h, sizeof(h)) || h[0] != 0xff || h[1] != 0x4f ||
        h[2] != 0xff || h[3] != 0x51) return false;
    const std::uint64_t siz = Be(h + 4, 2), components = Be(h + 40, 2);
    const std::uint64_t xs = Be(h + 8, 4), ys = Be(h + 12, 4);
    const std::uint64_t xo = Be(h + 16, 4), yo = Be(h + 20, 4);
    if (!components || components > 256 || siz != 38 + 3 * components ||
        xs <= xo || ys <= yo || xs - xo > 300000 || ys - yo > 300000 ||
        siz > r.limit - offset - 4) return false;
    return true;
}

// Marker emulation prevention applies to packet data, not to marker segment
// payloads. In particular a binary COM can contain FF D9 without ending J2K.
// Skip length-delimited headers and tile parts before interpreting EOC.
bool J2kEnd(const Reader& r, std::uint64_t offset, std::uint64_t& afterEoc)
{
    if (!J2kHeader(r, offset)) return false;
    std::uint64_t siz = 0;
    if (!r.Number(offset + 4, 2, siz)) return false;
    const std::uint64_t maximum = std::min(r.limit, offset +
        std::min<std::uint64_t>(r.limit - offset, 8ULL * 1024 * 1024 * 1024));
    std::uint64_t pos = offset + 4 + siz;
    std::uint64_t tileEnd = 0;
    bool packetData = false;
    std::vector<unsigned char> buffer(kBlock);
    while (pos + 2 <= maximum) {
        if (packetData && tileEnd) {
            // Psot includes SOT and all packet bytes in this tile part.
            if (tileEnd < pos || tileEnd > maximum) return false;
            pos = tileEnd;
            packetData = false;
            tileEnd = 0;
            continue;
        }
        if (packetData) {
            // Psot == 0 is allowed for the last tile part. Only in packet
            // data can FF followed by a value >= 90 identify a marker.
            bool found = false;
            while (pos + 2 <= maximum && !found) {
                const std::size_t take = static_cast<std::size_t>(
                    std::min<std::uint64_t>(buffer.size(), maximum - pos));
                if (!r.Get(pos, buffer.data(), take)) return false;
                for (std::size_t i = 0; i + 1 < take; ++i) {
                    if (buffer[i] == 0xff && buffer[i + 1] >= 0x90) {
                        pos += i;
                        found = true;
                        break;
                    }
                }
                if (!found) pos += take - 1; // retain a boundary FF
            }
            if (!found) return false;
        }
        unsigned char marker[2] = {};
        if (!r.Get(pos, marker, 2) || marker[0] != 0xff) return false;
        if (marker[1] == 0xff) { ++pos; continue; } // marker fill bytes
        if (marker[1] == 0xd9) {
            afterEoc = pos + 2;
            return true;
        }
        if (marker[1] == 0x4f || marker[1] == 0x00) return false;
        if (marker[1] == 0x93) { // SOD has no length field.
            pos += 2;
            packetData = true;
            continue;
        }
        if (marker[1] == 0x92) { // EPH has no length field.
            pos += 2;
            continue;
        }
        std::uint64_t length = 0;
        if (!r.Number(pos + 2, 2, length) || length < 2 ||
            length > maximum - pos - 2) return false;
        if (marker[1] == 0x90) { // SOT, Lsot=10.
            std::uint64_t psot = 0;
            if (length != 10 || !r.Number(pos + 6, 4, psot)) return false;
            if (psot && (psot < 14 || psot > maximum - pos)) return false;
            tileEnd = psot ? pos + psot : 0;
            packetData = false;
        }
        pos += length + 2;
    }
    return false;
}

Inspection ParseJ2k(const Reader& r)
{
    if (!J2kHeader(r, 0)) return Invalid();
    std::uint64_t afterEoc = 0;
    if (J2kEnd(r, 0, afterEoc))
        return Finish("J2K", afterEoc, true, "SOC, SIZ and EOC markers validated");
    return Finish("J2K", std::min(r.limit, kUnknownLimit), false,
        "J2K SIZ found; EOC missing or beyond search limit; partial prefix");
}

Inspection ParseBoxed(const Reader& r, bool jxl)
{
    static const unsigned char jp2Magic[12] =
        {0, 0, 0, 12, 'j', 'P', ' ', ' ', 13, 10, 135, 10};
    static const unsigned char jxlMagic[12] =
        {0, 0, 0, 12, 'J', 'X', 'L', ' ', 13, 10, 135, 10};
    unsigned char signature[12] = {};
    if (!r.Get(0, signature, 12) ||
        std::memcmp(signature, jxl ? jxlMagic : jp2Magic, 12))
        return Invalid();
    bool ftyp = false, payload = false, singleJp2Codestream = false;
    std::uint64_t pos = 12;
    unsigned boxCount = 1;
    for (unsigned n = 0; n < kBoxLimit && pos + 8 <= r.limit; ++n) {
        Box box;
        if (!BoxAt(r, pos, box)) break;
        // A concatenated next image is a new candidate, not another box of
        // this one. Otherwise N inputs produce N progressively shorter tails
        // and each reprocessing round multiplies those aggregate exports.
        if (box.bytes == 12 && (Is(box, "jP  ") || Is(box, "JXL "))) {
            unsigned char nextMagic[12] = {};
            if (r.Get(pos, nextMagic, 12) &&
                (!std::memcmp(nextMagic, jp2Magic, 12) ||
                 !std::memcmp(nextMagic, jxlMagic, 12))) break;
        }
        // Baseline JP2 has exactly one contiguous codestream. A second
        // jp2c belongs to an enclosing/adjacent object, whereas JPX/JPXB
        // explicitly allow multiple codestreams and must retain them all.
        if (singleJp2Codestream && payload && Is(box, "jp2c")) break;
        const bool currentPayload = jxl ?
            (Is(box, "jxlc") || Is(box, "jxlp")) : Is(box, "jp2c");
        if (box.openEnded || box.bytes > r.limit - pos) {
            const unsigned overhead = box.header +
                (jxl && Is(box, "jxlp") ? 4u : 0u);
            if (currentPayload && r.limit - pos > overhead) payload = true;
            if (!ftyp || !payload) return Invalid();
            std::uint64_t end = r.limit;
            bool complete = box.openEnded;
            if (box.openEnded && !jxl && Is(box, "jp2c")) {
                // A zero LBox is legal. For embedded JP2, use the actual
                // codestream boundary instead of swallowing the disk tail.
                std::uint64_t afterEoc = 0;
                if (J2kEnd(r, pos + box.header, afterEoc)) end = afterEoc;
                else complete = false;
            } else if (!box.openEnded) {
                end = std::min(r.limit, pos + kUnknownLimit);
            }
            Inspection partial = Finish(jxl ? "JXL" : "JP2", end, complete,
                complete ? "Final zero-length box extends to the image boundary" :
                "Truncated final container box; available payload retained");
            if (complete && end < r.limit)
                partial.detail += "; excluded " + std::to_string(r.limit - end) +
                    " bytes after codestream; all tail signatures remain independently scanned";
            partial.boxes = boxCount + 1;
            return partial;
        }
        if (Is(box, "ftyp")) {
            unsigned char brand[4] = {};
            if (box.bytes < box.header + 8 ||
                !r.Get(pos + box.header, brand, 4)) return Invalid();
            if (jxl ? std::memcmp(brand, "jxl ", 4) == 0 :
                (std::memcmp(brand, "jp2 ", 4) == 0 ||
                 std::memcmp(brand, "jpx ", 4) == 0 ||
                 std::memcmp(brand, "jpxb", 4) == 0)) ftyp = true;
            if (!jxl && std::memcmp(brand, "jp2 ", 4) == 0)
                singleJp2Codestream = true;
        }
        if (jxl ? (Is(box, "jxlc") || Is(box, "jxlp")) : Is(box, "jp2c")) {
            if (box.bytes > box.header + (jxl && Is(box, "jxlp") ? 4u : 0u))
                payload = true;
        }
        ++boxCount;
        pos += box.bytes;
    }
    if (!ftyp || !payload || pos <= 32) return Invalid();
    Inspection info = Finish(jxl ? "JXL" : "JP2", pos, true,
        "JPEG image container signature, brand and codestream boxes found");
    info.boxes = boxCount;
    return info;
}

Inspection ParseJxlRaw(const Reader& r, bool standalone)
{
    unsigned char magic[2] = {};
    if (!standalone || !r.Get(0, magic, 2) ||
        magic[0] != 0xff || magic[1] != 0x0a) return Invalid();
    return Finish("JXL", r.limit, false,
        "Standalone raw JXL codestream retained; byte stream end not parsed");
}

Inspection Inspect(const Reader& r, const std::string& format, bool standalone)
{
    if (format == "GIF") return ParseGif(r);
    if (format == "BMP") return ParseBmp(r);
    if (format == "PSD" || format == "PSB") return ParsePsd(r, standalone);
    if (format == "JP2") return ParseBoxed(r, false);
    if (format == "JXL") return ParseBoxed(r, true);
    if (format == "J2K") return ParseJ2k(r);
    if (format == "RAWJXL") return ParseJxlRaw(r, standalone);
    return Invalid();
}

} // anonymous namespace

bool CarveFile(const std::wstring& input, const std::wstring& outputPrefix,
    const std::wstring& reportFile, const std::vector<std::string>& formats,
    Statistics& stats, std::vector<Recovered>* exported,
    const modernscan::Index* signatures, std::uint64_t maxExportBytes,
    std::uint64_t minExportBytes, safeexport::ExactContentIndex* exactIndex,
    const ResourceVisitor& resource)
{
    stats = Statistics();
    safeexport::ExactContentIndex localExactIndex;
    if (!exactIndex) exactIndex = &localExactIndex;
    File scan = Open(input, L"rb"), probe = Open(input, L"rb");
    File report = reportFile.empty() ? File(nullptr, &std::fclose) :
        OpenUnique(reportFile, stats.reportPath);
    if (!scan || !probe || (!reportFile.empty() && !report) ||
        !Size(scan.get(), stats.inputBytes)) {
        stats.error = "Cannot open extra-image source or report";
        return false;
    }
    if (signatures && signatures->inputBytes != stats.inputBytes)
        signatures = nullptr;
    if (report) std::fprintf(report.get(),
        "JPEGsnoop GIF/BMP/PSD/PSB/JP2/J2K/JXL forensic extraction\nInput bytes: %llu\n",
        static_cast<unsigned long long>(stats.inputBytes));
    if (report && std::fflush(report.get())) return false;
    const std::size_t slash = outputPrefix.find_last_of(L"\\/");
    const std::wstring root = slash == std::wstring::npos ?
        L"." : outputPrefix.substr(0, slash);
    const std::wstring name = slash == std::wstring::npos ?
        outputPrefix : outputPrefix.substr(slash + 1);
    std::wstring lowercaseInput = input;
    for (wchar_t& c : lowercaseInput)
        if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c + 32);
    const bool rawJxl = lowercaseInput.size() >= 4 &&
        lowercaseInput.compare(lowercaseInput.size() - 4, 4, L".jxl") == 0;
    const bool standalonePsd = lowercaseInput.size() >= 4 &&
        (lowercaseInput.compare(lowercaseInput.size() - 4, 4, L".psd") == 0 ||
         lowercaseInput.compare(lowercaseInput.size() - 4, 4, L".psb") == 0);
    std::vector<unsigned char> buffer(kBlock + 31);
    for (std::uint64_t base = 0; base < stats.inputBytes; base += kBlock) {
        if (signatures && !signatures->MayContain(modernscan::Family::Extra,
            base, std::min<std::uint64_t>(stats.inputBytes, base + kBlock)))
            continue;
        const std::size_t loaded = static_cast<std::size_t>(
            std::min<std::uint64_t>(stats.inputBytes - base, buffer.size()));
        if (!Read(scan.get(), base, buffer.data(), loaded)) {
            stats.error = "Image source stream read failed";
            return false;
        }
        // Signature lengths differ. The parser checks its own full header;
        // a short valid image at EOF must not need 31 unrelated tail bytes.
        const std::size_t valid = std::min<std::size_t>(kBlock, loaded);
        std::size_t next = 0;
        while (next < valid) {
            const std::size_t i = NextSignatureLead(buffer.data(), next, valid);
            if (i == valid) break;
            // Advance before parsing: all existing rejection paths use
            // continue, and overlapping candidates must remain independent.
            next = i + 1;
            const unsigned char* p = buffer.data() + i;
            const std::size_t remaining = loaded - i;
            if (p[0]==40) {
                if (resource && modernscan::DibLead(p,remaining) &&
                    !resource(probe.get(),base+i,stats.inputBytes-base-i)) {
                    stats.error="Embedded DIB recovery failed";
                    return false;
                }
                continue;
            }
            std::string candidate;
            if (p[0] == 'G' && remaining >= 4 && !std::memcmp(p, "GIF8", 4)) candidate = "GIF";
            else if (p[0] == 'B' && remaining >= 2 && p[1] == 'M') candidate = "BMP";
            else if (p[0] == '8' && remaining >= 4 && !std::memcmp(p, "8BPS", 4)) candidate = "PSD";
            else if (p[0] == 0 && remaining >= 8 && p[3] == 12 &&
                !std::memcmp(p + 4, "jP  ", 4)) candidate = "JP2";
            else if (p[0] == 0 && remaining >= 8 && p[3] == 12 &&
                !std::memcmp(p + 4, "JXL ", 4)) candidate = "JXL";
            else if (p[0] == 0xff && remaining >= 4 && p[1] == 0x4f &&
                p[2] == 0xff && p[3] == 0x51) candidate = "J2K";
            else if (base + i == 0 && rawJxl && remaining >= 2 && p[0] == 0xff &&
                p[1] == 0x0a) candidate = "RAWJXL";
            if (candidate.empty()) continue;
            ++stats.candidates;
            const Reader reader(probe.get(), base + i, stats.inputBytes - base - i);
            Inspection info = Inspect(reader, candidate,
                base + i == 0 && (standalonePsd || rawJxl));
            if (info.format.empty() || !info.bytes ||
                !Selected(formats, info.format)) {
                ++stats.rejected;
                continue;
            }
            if (modernexport::OutsideRange(info.bytes, minExportBytes, maxExportBytes)) {
                ++stats.skippedSize;
                if (report) std::fprintf(report.get(),
                    "SKIPPED_SIZE_LIMIT type=%s offset=%llu bytes=%llu min=%llu max=%llu\n",
                    info.format.c_str(),
                    static_cast<unsigned long long>(base + i),
                    static_cast<unsigned long long>(info.bytes),
                    static_cast<unsigned long long>(minExportBytes),
                    static_cast<unsigned long long>(maxExportBytes));
                continue;
            }
            info.sourceOffset = base + i;
            std::wstring ext = Wide(info.format);
            for (wchar_t& c : ext)
                if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c + 32);
            wchar_t suffix[96] = {};
#ifdef _WIN32
            swprintf_s(suffix, 96, L".export.%06u%ls.%ls",
                static_cast<unsigned>(stats.complete + stats.partial + 1),
                info.complete ? L"" : L".partial", ext.c_str());
#else
            std::swprintf(suffix, 96, L".export.%06u%ls.%ls",
                static_cast<unsigned>(stats.complete + stats.partial + 1),
                info.complete ? L"" : L".partial", ext.c_str());
#endif
            const std::wstring target = root + L"/" + Wide(info.format) +
                L"/" + name + suffix;
            std::wstring saved;
            bool reused = false;
            const bool exactFamily = info.format == "JP2" || info.format == "J2K";
            const bool copied = exactFamily ?
                exactIndex->CopyRange(probe.get(), base + i, info.bytes, target,
                    saved, reused) :
                Copy(probe.get(), base + i, info.bytes, target, saved);
            if (!copied) {
                stats.error = "Cannot write extracted image";
                return false;
            }
            if (exactFamily)
                exactIndex->RecordOccurrence(input, base + i, info.bytes, saved, reused);
            if (reused) {
                ++stats.duplicates;
                if (report) std::fprintf(report.get(),
                    "EXACT_DUPLICATE type=%s offset=%llu bytes=%llu existing=%ls\n",
                    info.format.c_str(), static_cast<unsigned long long>(base + i),
                    static_cast<unsigned long long>(info.bytes), saved.c_str());
                continue;
            }
            if (info.complete) ++stats.complete;
            else ++stats.partial;
            if (report) std::fprintf(report.get(),
                "%s offset=%llu bytes=%llu verdict=%s repairable=%u detail=%s\n",
                info.format.c_str(), static_cast<unsigned long long>(base + i),
                static_cast<unsigned long long>(info.bytes),
                info.verdict.c_str(), info.repairable ? 1u : 0u,
                info.detail.c_str());
            if (exported) exported->push_back({saved, info});
        }
    }
    if (report) std::fprintf(report.get(), "Candidates=%llu Rejected=%llu Complete=%llu Partial=%llu\n",
        static_cast<unsigned long long>(stats.candidates),
        static_cast<unsigned long long>(stats.rejected),
        static_cast<unsigned long long>(stats.complete),
        static_cast<unsigned long long>(stats.partial));
    if (report && stats.skippedSize) std::fprintf(report.get(),
        "SkippedBySizeLimit=%llu\n", static_cast<unsigned long long>(stats.skippedSize));
    if (report && stats.duplicates) std::fprintf(report.get(),
        "ExactDuplicates=%llu\n", static_cast<unsigned long long>(stats.duplicates));
    return !report || std::fflush(report.get()) == 0;
}

#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#ifdef _WIN32
namespace {
// Every Batch worker verifies many GIF/BMP/PSD/etc. images in sequence.
// COM, the factory and bounded pixel scratch live only on that worker;
// decoder/frame/converter objects remain independent for every image.
struct ExtraWicThreadState {
    HRESULT initialized;
    IWICImagingFactory* factory = nullptr;
    std::vector<BYTE> pixels;

    ExtraWicThreadState() : initialized(::CoInitializeEx(NULL, COINIT_MULTITHREADED)) {}
    ~ExtraWicThreadState() {
        if (factory) factory->Release();
        if (SUCCEEDED(initialized)) ::CoUninitialize();
    }
    IWICImagingFactory* Factory() {
        if (!factory && (SUCCEEDED(initialized) || initialized == RPC_E_CHANGED_MODE))
            ::CoCreateInstance(CLSID_WICImagingFactory, NULL,
                CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory));
        return factory;
    }
};

ExtraWicThreadState& WicThreadState()
{
    static thread_local ExtraWicThreadState state;
    return state;
}
} // namespace
#endif
#endif

std::string VerifyImage(const std::wstring& path,
    [[maybe_unused]] jpegsnoop::app::admission::RasterMemo* repeated)
{
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
    mediaapp::MediaRequest request{mediaapp::ValidationRoute::excluded};
    request.repeated=repeated;
    return mediaapp::VerifyMedia(path,request).Status();
#else
#ifdef _WIN32
    ExtraWicThreadState& context = WicThreadState();
    IWICImagingFactory* factory = context.Factory();
    IWICBitmapDecoder* decoder = nullptr;
    IWICBitmapFrameDecode* frame = nullptr;
    IWICFormatConverter* converter = nullptr;
    std::string status = "DECODE_FAILED";
    do {
        if (!factory) break;
        const HRESULT created = factory->CreateDecoderFromFilename(path.c_str(),
            NULL, GENERIC_READ, WICDecodeMetadataCacheOnDemand, &decoder);
        if (created == WINCODEC_ERR_COMPONENTNOTFOUND ||
            created == WINCODEC_ERR_UNKNOWNIMAGEFORMAT) {
            status = "CODEC_UNAVAILABLE";
            break;
        }
        if (FAILED(created) || FAILED(decoder->GetFrame(0, &frame))) break;
        UINT w = 0, h = 0;
        if (FAILED(frame->GetSize(&w, &h)) || !w || !h) break;
        if (FAILED(factory->CreateFormatConverter(&converter))) break;
        if (FAILED(converter->Initialize(frame, GUID_WICPixelFormat32bppBGRA,
            WICBitmapDitherTypeNone, NULL, 0, WICBitmapPaletteTypeCustom))) break;
        const std::uint64_t stride64 = static_cast<std::uint64_t>(w) * 4;
        if (!stride64 || stride64 > 8ULL * 1024 * 1024) {
            status = "DECODE_SKIPPED_SIZE";
            break;
        }
        const UINT stride = static_cast<UINT>(stride64);
        const UINT rows = std::min(h,
            std::max(1u, (8u * 1024u * 1024u) / stride));
        context.pixels.resize(static_cast<std::size_t>(stride) * rows);
        bool okay = true;
        for (UINT y = 0; y < h; y += rows) {
            const UINT take = std::min(rows, h - y);
            const WICRect rect = {0, static_cast<INT>(y),
                static_cast<INT>(w), static_cast<INT>(take)};
            if (FAILED(converter->CopyPixels(&rect, stride, stride * take,
                context.pixels.data()))) { okay = false; break; }
        }
        if (okay) status = "DECODE_OK";
    } while (false);
    if (converter) converter->Release();
    if (frame) frame->Release();
    if (decoder) decoder->Release();
    return status;
#else
    (void)path;
    return "CODEC_UNAVAILABLE";
#endif
#endif
}

bool AttemptRepair(const Recovered& input, const std::wstring& outputPrefix,
    RepairResult& result, std::uint64_t maxExportBytes,
    std::uint64_t minExportBytes, modernrepair::Observer verification,
    modernrepair::Destination destination)
{
    result = RepairResult();
    if (!input.inspection.repairable) return true;
    const std::uint64_t originalBytes = input.inspection.bytes;
    const std::uint64_t appendBytes = input.inspection.appendGifTrailer ? 1 : 0;
    if (maxExportBytes && (originalBytes > maxExportBytes ||
        appendBytes > maxExportBytes - originalBytes)) {
        result.status = "SKIPPED_SIZE_LIMIT";
        result.detail = "Repaired extra image would exceed the batch export limit";
        return true;
    }
    if (modernexport::BelowMinimumAfterAppend(originalBytes, appendBytes,
        minExportBytes)) {
        result.status = "SKIPPED_SIZE_LIMIT";
        result.detail = "Repaired extra image would fall below the minimum export size";
        return true;
    }
    File source = Open(input.path, L"rb");
    std::uint64_t bytes = 0;
    if (!source || !Size(source.get(), bytes) || bytes != input.inspection.bytes) {
        result.status = "IO_ERROR";
        return false;
    }
    const std::wstring wanted = outputPrefix + L".fixed.export." +
        Wide(input.inspection.format);
    std::wstring actual;
    safeexport::detail::TemporaryCleanup cleanup(actual);
    const auto patch = [&](FILE* file) {
        if (input.inspection.appendGifTrailer) {
            const unsigned char gifEnd = 0x3b;
            return std::fwrite(&gifEnd, 1, 1, file) == 1;
        }
        if (input.inspection.patchBytes != 4 || input.inspection.patchAt > bytes ||
            bytes - input.inspection.patchAt < 4) return false;
        unsigned char value[4] = {};
        PutLe(value, input.inspection.patchValue, 4);
        return Seek(file, input.inspection.patchAt) &&
            std::fwrite(value, 1, sizeof(value), file) == sizeof(value);
    };
    if (!safeexport::detail::WritePrivateRange(source.get(), 0, bytes, wanted,
                                               actual, cleanup, nullptr, patch)) {
        result.status = "IO_ERROR";
        return false;
    }
    File check = Open(actual, L"rb");
    std::uint64_t newBytes = 0;
    Inspection proof;
    if (check && Size(check.get(), newBytes)) {
        const Reader reader(check.get(), 0, newBytes);
        proof = Inspect(reader, input.inspection.format, true);
    }
    check.reset();
    if (!proof.complete || proof.bytes != newBytes || newBytes != originalBytes + appendBytes ||
        proof.format != input.inspection.format) {
        result.status = "UNVERIFIED";
        result.detail = "Corrected image failed structural revalidation";
        return true;
    }
    const std::string decoded = VerifyImage(actual);
    verification.Emit(input.inspection.format.c_str(), modernrepair::Phase::candidate, input.path, actual, decoded.c_str());
    const bool rejected = decoded == "DECODE_FAILED";
    result.method = input.inspection.appendGifTrailer ?
        "APPEND_MISSING_GIF_TRAILER" : "FIX_BMP_FILESIZE";
    if (rejected) {
        result.status = "UNVERIFIED";
        result.detail = "Pixel decoder rejected corrected image";
        if (!destination) return true;
    }
    using G = modernrepair::Grade;
    const auto grade = rejected ? G::unverified :
        decoded == "DECODE_OK" ? G::verified : G::structureOnly;
    const auto path = destination ? destination(wanted, grade) : wanted;
    if (!safeexport::detail::PublishRepair(actual, cleanup, path, result.outputPath)) {
        result.status = "IO_ERROR";
        result.detail = "Unable to publish BMP/GIF repair";
        return false;
    }
    if (rejected) return true;
    result.status = decoded == "DECODE_OK" ? "REPAIRED" : "REPAIRED_STRUCTURE_ONLY";
    result.detail = decoded == "DECODE_OK" ?
        "Corrected image structurally validated and first frame decoded" :
        "Corrected image structurally validated; pixel decode unavailable";
    return true;
}

} // namespace modernextra

