// JPEGsnoop Modern 1.8.6.4.6.5 - HEIC / HEIF / AVIF ISO BMFF carver.
// Uses on-disk file type boxes, top-level boxes and item extents; does
// not decode AV1/HEVC bitstreams. Copyright (C) 2026 contributors.
// GPL-2.0-or-later. Earlier image decoders are unchanged.
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
#include "native_app/RecoveredMedia.h"
namespace mediaapp=jpegsnoop::app;
#endif
#include "HeifAvifRecovery.h"
#include "ExportSizeRange.h"
#include "SafeExport.h"
#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#include "HeifBuiltinDecoder.h"
#endif

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <limits>
#include <memory>
#include <utility>
#include <vector>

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

namespace modernheif {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;
constexpr std::size_t kBlock = 1024 * 1024;


File Open(const std::wstring& path, const wchar_t* mode, int* code = nullptr)
{
    FILE* file = nullptr;
#ifdef _WIN32
    const errno_t err = _wfopen_s(&file, path.c_str(), mode);
    if (code) *code = static_cast<int>(err);
#else
    const std::string narrow(path.begin(), path.end());
    const std::wstring wm(mode);
    file = std::fopen(narrow.c_str(), std::string(wm.begin(), wm.end()).c_str());
    if (code) *code = file ? 0 : errno;
#endif
    return File(file, &std::fclose);
}

bool Seek(FILE* file, std::uint64_t off)
{
    if (off > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
        return false;
#ifdef _WIN32
    return _fseeki64(file, static_cast<__int64>(off), SEEK_SET) == 0;
#else
    return fseeko(file, static_cast<off_t>(off), SEEK_SET) == 0;
#endif
}

bool Size(FILE* file, std::uint64_t& bytes)
{
#ifdef _WIN32
    if (_fseeki64(file, 0, SEEK_END)) return false;
    const __int64 last = _ftelli64(file);
#else
    if (fseeko(file, 0, SEEK_END)) return false;
    const off_t last = ftello(file);
#endif
    if (last < 0) return false;
    bytes = static_cast<std::uint64_t>(last);
    return Seek(file, 0);
}

bool Read(FILE* file, std::uint64_t at, unsigned char* out, std::size_t count,
    Progress* trace = nullptr)
{
    if (!trace) return Seek(file, at) && std::fread(out, 1, count, file) == count;
    const auto start = std::chrono::steady_clock::now();
    trace->lastReadOffset = at; trace->lastReadBytes = count;
    ++trace->sourceReadCalls;
    const bool positioned = Seek(file, at);
    const std::size_t got = positioned ? std::fread(out, 1, count, file) : 0;
    trace->sourceReadBytes += got;
    if (!positioned || got != count) ++trace->sourceReadFailures;
    const auto elapsed = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now() - start).count());
    trace->sourceReadUs += elapsed;
    trace->sourceReadMaxUs = (std::max)(trace->sourceReadMaxUs, elapsed);
    return positioned && got == count;
}

class ProgressReporter {
    ProgressCallback callback_;
    void* context_;
    const Statistics& stats_;
    std::uint64_t maximum_;
    Progress state_;
    std::chrono::steady_clock::time_point last_;
public:
    ProgressReporter(ProgressCallback callback, void* context, const Statistics& stats,
        std::uint64_t maximum) : callback_(callback), context_(context), stats_(stats), maximum_(maximum) {}
    Progress& State() noexcept { return state_; }
    void Pulse(bool force = false) noexcept {
        if (!callback_) return;
        try {
            const auto now = std::chrono::steady_clock::now();
            if (!force && now - last_ < std::chrono::seconds(1)) return;
            last_ = now;
            state_.inputBytes = stats_.inputBytes;
            state_.exportLimitBytes = maximum_;
            state_.candidatesSeen = stats_.candidates;
            state_.exportedFiles = stats_.complete + stats_.partial;
            state_.exportedBytes = stats_.exportedBytes;
            state_.rejectedCandidates = stats_.rejected;
            state_.sizeSkipped = stats_.skippedSize;
            callback_(state_, context_);
        } catch (...) {} // Observations never control recovery.
    }
    void Begin(std::uint64_t at) noexcept {
        const Progress previous = state_;
        state_ = Progress();
        state_.sourceReadCalls = previous.sourceReadCalls;
        state_.sourceReadBytes = previous.sourceReadBytes;
        state_.sourceReadFailures = previous.sourceReadFailures;
        state_.sourceReadUs = previous.sourceReadUs;
        state_.sourceReadMaxUs = previous.sourceReadMaxUs;
        state_.optionalReadFailures = previous.optionalReadFailures;
        state_.candidateOffset = state_.absoluteOffset = at;
        state_.sourceRemaining = stats_.inputBytes - at;
        state_.candidateActive = true; state_.stage = "heif-candidate-enter"; Pulse(true);
    }
    void End() noexcept { state_.candidateActive = false; state_.stage = "heif-candidate-leave"; Pulse(true); }
};

struct CandidateScope {
    ProgressReporter* progress;
    CandidateScope(ProgressReporter* p, std::uint64_t at) : progress(p) { if (progress) progress->Begin(at); }
    ~CandidateScope() { if (progress) progress->End(); }
};

bool ExportLimitProven(Inspection& result, std::uint64_t end,
    std::uint64_t maximum, ProgressReporter* progress)
{
    if (!maximum || end <= maximum) return false;
    result.bytes = end;
    result.exportLimitReached = true;
    result.complete = false;
    result.verdict = "EXPORT_LIMIT_PROVEN";
    result.detail = "Validated BMFF box span exceeds export maximum; full classification unfinished";
    if (progress) {
        progress->State().exportLimitReached = true;
        progress->State().exportSpanLowerBound = end;
        progress->State().stage = "heif-export-limit";
        progress->Pulse(true);
    }
    return true;
}

std::uint64_t BE(const unsigned char* b, unsigned n)
{
    std::uint64_t v = 0;
    for (unsigned i = 0; i < n; ++i) v = (v << 8) | b[i];
    return v;
}

void WriteBE(unsigned char* b, std::uint64_t v, unsigned n)
{
    for (unsigned i = 0; i < n; ++i) {
        b[n - i - 1] = static_cast<unsigned char>(v & 0xff);
        v >>= 8;
    }
}

struct Reader {
    FILE* file;
    std::uint64_t start, limit;
    bool legacyBounds;
    ProgressReporter* progress;
    mutable unsigned char cache[16384];
    mutable std::uint64_t cachedAt = 0;
    mutable std::size_t cachedBytes = 0;
    Reader(FILE* stream, std::uint64_t s, std::uint64_t len, bool legacy = false,
        ProgressReporter* reporter = nullptr) : file(stream), start(s),
        limit(legacy ? std::min<std::uint64_t>(len, 128ULL * 1024 * 1024 * 1024) : len),
        legacyBounds(legacy), progress(reporter) {}
    Progress* Trace() const { return progress ? &progress->State() : nullptr; }
    bool Get(std::uint64_t rel, unsigned char* b, std::size_t n) const {
        if (rel > limit || n > limit - rel) return false;
        if (!n || n > sizeof(cache)) return Read(file, start + rel, b, n, Trace());
        if (rel >= cachedAt && rel - cachedAt <= cachedBytes &&
            n <= cachedBytes - static_cast<std::size_t>(rel - cachedAt)) {
            std::memcpy(b, cache + static_cast<std::size_t>(rel - cachedAt), n);
            return true;
        }
        // Prefetch is optional: a failure in bytes the old parser did not yet
        // need must not reject an otherwise readable header or item field.
        if (!std::ferror(file) && !std::feof(file)) {
            const auto take = static_cast<std::size_t>((std::min<std::uint64_t>)(sizeof(cache), limit - rel));
            cachedBytes = 0;
            if (Read(file, start + rel, cache, take, Trace())) {
                cachedAt = rel; cachedBytes = take;
                std::memcpy(b, cache, n); return true;
            }
            if (Trace()) ++Trace()->optionalReadFailures;
            std::clearerr(file);
        }
        return Read(file, start + rel, b, n, Trace());
    }
};

struct Box {
    std::uint64_t at = 0;
    std::uint64_t bytes = 0;
    unsigned header = 8;
    char type[5] = {};
    bool toEnd = false;
};

bool Name(const unsigned char* c)
{
    for (unsigned i = 0; i < 4; ++i)
        if (c[i] < 0x20 || c[i] > 0x7e) return false;
    return true;
}

bool BoxAt(const Reader& r, std::uint64_t at, Box& box)
{
    unsigned char h[16] = {};
    if (!r.Get(at, h, 8) || !Name(h + 4)) return false;
    box = Box();
    box.at = at;
    std::memcpy(box.type, h + 4, 4);
    box.bytes = BE(h, 4);
    if (box.bytes == 1) {
        if (!r.Get(at, h, 16)) return false;
        box.header = 16;
        box.bytes = BE(h + 8, 8);
    }
    if (box.bytes == 0) {
        box.toEnd = true;
        return true;
    }
    if (r.Trace()) {
        auto& p = *r.Trace(); p.boxRelative = box.at; p.boxBytes = box.bytes;
        std::memcpy(p.boxType, box.type, sizeof(p.boxType));
    }
    return box.bytes >= box.header;
}

bool Is(const Box& box, const char* type)
{
    return std::memcmp(box.type, type, 4) == 0;
}

void IncludeBrand(const unsigned char* b, bool& heic, bool& avif, bool& heif)
{
    // Compare the same four bytes as before, without constructing a string
    // and walking every brand list for each word in an untrusted ftyp box.
    if (b[0] == 'a' && (!std::memcmp(b, "avif", 4) || !std::memcmp(b, "avis", 4))) avif = true;
    if (b[0] == 'h') {
        if (!std::memcmp(b, "heic", 4) || !std::memcmp(b, "heix", 4) ||
            !std::memcmp(b, "hevc", 4) || !std::memcmp(b, "hevx", 4) ||
            !std::memcmp(b, "heis", 4) || !std::memcmp(b, "heim", 4) ||
            !std::memcmp(b, "hevm", 4) || !std::memcmp(b, "hevs", 4)) heic = true;
        if (!std::memcmp(b, "heif", 4)) heif = true;
    }
    if (b[0] == 'm' && (!std::memcmp(b, "mif1", 4) || !std::memcmp(b, "msf1", 4) ||
        !std::memcmp(b, "miaf", 4))) heif = true;
}

struct Iloc {
    std::uint64_t at;
    std::uint64_t bytes;
};

bool Pull(const Reader& r, std::uint64_t& cursor, std::uint64_t end,
          unsigned width, std::uint64_t& value)
{
    if (width > 8 || cursor > end || width > end - cursor) return false;
    value = 0;
    if (width) {
        unsigned char raw[8] = {};
        if (!r.Get(cursor, raw, width)) return false;
        value = BE(raw, width);
    }
    cursor += width;
    return true;
}

bool CheckIloc(const Reader& r, const Iloc& loc,
               std::uint64_t idatBytes, Inspection& result)
{
    const std::uint64_t end = loc.at + loc.bytes;
    std::uint64_t pos = loc.at;
    std::uint64_t vf = 0, sizes = 0, flags = 0;
    if (!Pull(r, pos, end, 1, vf) || !Pull(r, pos, end, 3, flags) ||
        !Pull(r, pos, end, 2, sizes)) return false;
    if (vf > 2) return true; // New syntax: do not declare corrupt.
    const unsigned os = static_cast<unsigned>((sizes >> 12) & 15);
    const unsigned ls = static_cast<unsigned>((sizes >> 8) & 15);
    const unsigned bs = static_cast<unsigned>((sizes >> 4) & 15);
    const unsigned is = vf ? static_cast<unsigned>(sizes & 15) : 0;
    if (os > 8 || ls > 8 || bs > 8 || is > 8) return false;
    std::uint64_t items = 0;
    if (!Pull(r, pos, end, vf == 2 ? 4 : 2, items) ||
        (r.legacyBounds && items > 100000))
        return false;
    if (r.Trace()) {
        auto& p = *r.Trace(); p.ilocRelative = loc.at; p.ilocBytes = loc.bytes;
        p.ilocVersion = static_cast<unsigned>(vf); p.itemCount = items;
        p.offsetWidth = os; p.lengthWidth = ls; p.baseWidth = bs; p.indexWidth = is;
    }
    for (std::uint64_t i = 0; i < items; ++i) {
        if (r.progress && i % 1024 == 0) {
            auto& p = *r.Trace(); p.stage = "heif-iloc-items";
            p.itemIndex = i; p.absoluteOffset = r.start + pos;
            p.arrayIndex = i; p.arrayCount = items; r.progress->Pulse();
        }
        std::uint64_t ignored = 0, method = 0, base = 0, count = 0;
        if (!Pull(r, pos, end, vf == 2 ? 4 : 2, ignored)) return false;
        if (vf && !Pull(r, pos, end, 2, method)) return false;
        method &= 15;
        if (!Pull(r, pos, end, 2, ignored) ||
            !Pull(r, pos, end, bs, base) ||
            !Pull(r, pos, end, 2, count)) return false;
        if (r.Trace()) { r.Trace()->extentCount = count; r.Trace()->extentIndex = 0; }
        if (!os && !ls && (!vf || !is)) {
            result.itemExtents += static_cast<unsigned>(count);
            if (r.Trace()) r.Trace()->zeroWidthExtents += count;
            continue;
        }
        for (std::uint64_t j = 0; j < count; ++j) {
            if (r.progress && j % 1024 == 0) {
                auto& p = *r.Trace(); p.stage = "heif-iloc-extents";
                p.itemIndex = i; p.extentIndex = j; p.absoluteOffset = r.start + pos;
                p.arrayIndex = j; p.arrayCount = count; r.progress->Pulse();
            }
            std::uint64_t offset = 0, bytes = 0;
            if (vf && is && !Pull(r, pos, end, is, ignored)) return false;
            if (!Pull(r, pos, end, os, offset) ||
                !Pull(r, pos, end, ls, bytes)) return false;
            if (r.Trace()) { r.Trace()->extentOffset = offset; r.Trace()->extentBytes = bytes; }
            ++result.itemExtents;
            if (!bytes || method > 1) continue; // Open-ended or derived items.
            const std::uint64_t limit = method ? idatBytes : r.limit;
            if (base > limit || offset > limit - base ||
                bytes > limit - base - offset) {
                result.damaged = true;
            } else if (method == 0) {
                const std::uint64_t start = base + offset;
                const std::uint64_t extentEnd = start + bytes;
                if (extentEnd > result.highestExtentEnd) {
                    result.highestExtentStart = start;
                    result.highestExtentEnd = extentEnd;
                }
            }
        }
    }
    return true;
}

bool ParseMeta(const Reader& r, const Box& meta, Inspection& result,
               bool& idat)
{
    const std::uint64_t end = meta.at + meta.bytes;
    if (meta.bytes < meta.header + 4) return false;
    std::uint64_t pos = meta.at + meta.header + 4; // FullBox header
    std::uint64_t idatBytes = 0;
    // First find idat; iloc can appear before it. A second bounded read
    // avoids allocating one Iloc record for every untrusted metadata box.
    for (std::uint64_t n = 0; pos + 8 <= end &&
        (!r.legacyBounds || n < 1000000); ++n) {
        if (r.progress && n % 1024 == 0) {
            auto& p = *r.Trace(); p.stage = "heif-meta-index"; p.metaPass = 1;
            p.boxIndex = n; p.absoluteOffset = r.start + pos; r.progress->Pulse();
        }
        Box child;
        if (!BoxAt(r, pos, child) || child.toEnd || child.bytes > end - pos)
            return false;
        ++result.metaBoxes;
        if (Is(child, "idat")) {
            idat = true;
            idatBytes = child.bytes - child.header;
        }
        pos += child.bytes;
    }
    if (pos != end) return false;
    pos = meta.at + meta.header + 4;
    std::uint64_t checked = 0;
    while (pos < end) {
        if (r.progress && checked++ % 1024 == 0) {
            auto& p = *r.Trace(); p.stage = "heif-meta-parse"; p.metaPass = 2;
            p.boxIndex = checked - 1; p.absoluteOffset = r.start + pos; r.progress->Pulse();
        }
        Box child;
        if (!BoxAt(r, pos, child) || child.toEnd || child.bytes > end - pos)
            return false;
        if (Is(child, "iloc") && !CheckIloc(r,
            {pos + child.header, child.bytes - child.header}, idatBytes, result))
            return false;
        pos += child.bytes;
    }
    return true;
}

Inspection Parse(FILE* file, std::uint64_t at, std::uint64_t length, bool legacyBounds = false,
    ProgressReporter* progress = nullptr, std::uint64_t maximum = 0)
{
    Inspection result;
    result.sourceOffset = at;
    if (progress) {
        auto& p = progress->State(); p.legacySpan = legacyBounds;
        p.exportLimitReached = false; p.exportSpanLowerBound = 0;
        p.stage = "heif-header"; p.boxType[0] = 0;
        p.boxRelative = p.boxBytes = p.boxIndex = 0;
        p.arrayIndex = p.arrayCount = p.itemIndex = p.itemCount = 0;
        p.extentIndex = p.extentCount = p.brandsRead = p.brandCount = p.metaPass = 0;
    }
    if (at > length || length - at < 24) return result;
    Reader reader(file, at, length - at, legacyBounds, progress);
    Box first;
    if (!BoxAt(reader, 0, first) || !Is(first, "ftyp") || first.toEnd ||
        (legacyBounds && first.bytes > 1024 * 1024) || first.bytes > reader.limit ||
        first.bytes < first.header + 8 ||
        (first.bytes - first.header - 8) % 4) return result;
    if (progress) {
        auto& p = progress->State(); p.legacySpan = legacyBounds;
        p.exportLimitReached = false; p.exportSpanLowerBound = 0;
        p.readerLimit = reader.limit; p.stage = "heif-ftyp";
    }
    // Every accepted original includes the complete validated ftyp span.
    // Historical partial parsing also rejects ftyp >1 MiB, so the compatible
    // fallback is still checked by CarveFile before skipping the candidate.
    if (ExportLimitProven(result, first.bytes, maximum, progress)) return result;
    bool heicBrand = false, avifBrand = false, heifBrand = false;
    unsigned char value[4] = {};
    if (!reader.Get(first.header, value, 4)) return result;
    result.majorBrand.assign(reinterpret_cast<const char*>(value), 4);
    IncludeBrand(value, heicBrand, avifBrand, heifBrand);
    std::vector<unsigned char> brandWindow(static_cast<std::size_t>(
        std::min<std::uint64_t>(65536, first.bytes - first.header - 8)));
    if (progress) progress->State().brandCount = (first.bytes - first.header - 8) / 4;
    for (std::uint64_t pos = first.header + 8; pos < first.bytes;) {
        if (progress) {
            auto& p = progress->State(); p.stage = "heif-brands";
            p.absoluteOffset = at + pos; p.brandsRead = (pos - first.header - 8) / 4;
            p.arrayIndex = p.brandsRead; p.arrayCount = p.brandCount;
            progress->Pulse();
        }
        const std::size_t bytes = static_cast<std::size_t>(
            std::min<std::uint64_t>(brandWindow.size(), first.bytes - pos));
        if (!reader.Get(pos, brandWindow.data(), bytes)) return Inspection();
        for (std::size_t i = 0; i < bytes; i += 4)
            IncludeBrand(brandWindow.data() + i, heicBrand, avifBrand, heifBrand);
        pos += bytes;
    }
    result.format = avifBrand ? "AVIF" : (heicBrand ? "HEIC" : (heifBrand ? "HEIF" : ""));
    if (result.format.empty()) return Inspection();
    bool meta = false, moov = false, mdat = false, idat = false;
    bool lastBoxIsMdat = false, lastMdatAfterMeta = false;
    std::uint64_t lastMdatStart = 0, lastMdatDeclaredEnd = 0;
    unsigned lastMdatHeader = 0;
    std::uint64_t pos = 0;
    for (std::uint64_t n = 0; pos + 8 <= reader.limit &&
        (!legacyBounds || n < 1000000); ++n) {
        if (progress && n % 1024 == 0) {
            auto& p = progress->State(); p.stage = "heif-boxes";
            p.boxIndex = n; p.absoluteOffset = at + pos; progress->Pulse();
        }
        Box box;
        if (!BoxAt(reader, pos, box)) break;
        if (n == 0 && (!Is(box, "ftyp") || box.bytes != first.bytes))
            return Inspection();
        if (box.toEnd) {
            result.damaged = true;
            if (Is(box, "mdat") && meta) {
                mdat = true;
                result.hasImageData = true;
                // ISO BMFF size==0 legitimately means "to EOF", but there
                // is no known EOF when carving an embedded file from a disk
                // image. Only an explicit in-bounds iloc media extent can
                // bound an OPTIONAL normalized copy. Keep the original scan
                // length unchanged so pre-existing exports remain identical.
                if (result.highestExtentStart >= pos + box.header &&
                    result.highestExtentEnd > result.highestExtentStart &&
                    result.highestExtentEnd < reader.limit &&
                    result.highestExtentEnd - pos <= 0xffffffffULL) {
                    result.openEndedMdat = true;
                    result.brokenLastBoxSize = true;
                    result.brokenSizeOffset = pos;
                    result.brokenSizeBytes = 4;
                    result.repairTargetEnd = result.highestExtentEnd;
                }
                pos = reader.limit; // Open-ended mdat: original is partial.
            }
            break;
        }
        if (box.bytes > reader.limit - pos) {
            result.damaged = true;
            if (Is(box, "mdat") && meta && reader.limit - pos >= box.header) {
                mdat = true;
                result.hasImageData = true;
                result.brokenLastBoxSize = true;
                result.brokenSizeOffset = pos + (box.header == 16 ? 8 : 0);
                result.brokenSizeBytes = box.header == 16 ? 8u : 4u;
                pos = reader.limit;
            }
            break;
        }
        // A validated in-bounds positive box is always included in pos;
        // damaged/truncated boxes are deliberately handled above, unchanged.
        if (ExportLimitProven(result, pos + box.bytes, maximum, progress)) return result;
        if (progress) progress->State().exportSpanLowerBound = pos + box.bytes;
        ++result.boxes;
        if (Is(box, "meta")) {
            meta = true;
            if (!ParseMeta(reader, box, result, idat)) result.damaged = true;
        }
        if (Is(box, "moov")) moov = true;
        if (Is(box, "mdat")) {
            mdat = true;
            result.hasImageData = true;
            lastBoxIsMdat = true;
            lastMdatAfterMeta = meta;
            lastMdatStart = pos;
            lastMdatDeclaredEnd = pos + box.bytes;
            lastMdatHeader = box.header;
        } else {
            lastBoxIsMdat = false;
        }
        pos += box.bytes;
    }
    if (!meta && !(moov && mdat)) return Inspection();
    if (!mdat && !idat) return Inspection();
    // A corrupted final mdat may claim FEWER bytes than are needed by
    // the image's own iloc table. Never extend based on heuristics alone:
    // require an in-bounds, explicit media extent starting inside mdat;
    // a valid following top-level box also rules out this repair.
    if (!result.damaged && lastBoxIsMdat && lastMdatAfterMeta &&
        result.highestExtentStart >= lastMdatStart + lastMdatHeader &&
        result.highestExtentStart <= lastMdatDeclaredEnd &&
        result.highestExtentEnd > lastMdatDeclaredEnd &&
        result.highestExtentEnd <= reader.limit &&
        (!legacyBounds || result.highestExtentEnd <= 128ULL * 1024 * 1024 * 1024)) {
        result.damaged = true;
        result.shortLastMdatSize = true;
        result.brokenLastBoxSize = true;
        result.brokenSizeOffset = lastMdatStart +
            (lastMdatHeader == 16 ? 8u : 0u);
        result.brokenSizeBytes = lastMdatHeader == 16 ? 8u : 4u;
        pos = result.highestExtentEnd;
    }
    result.hasImageData = mdat || idat;
    result.bytes = pos;
    if (pos <= first.bytes) return Inspection();
    result.complete = !result.damaged;
    result.verdict = result.brokenLastBoxSize ? "BAD_LAST_BOX_SIZE" :
        (result.complete ? "CONTAINER_OK" : "PARTIAL_CONTAINER");
    result.detail = result.openEndedMdat ?
        "Open-ended final mdat: bounded repair candidate based on iloc extent" :
        (result.shortLastMdatSize ?
        "Final mdat ends before a validated iloc media extent; original preserved" :
        (result.complete ?
        "ISO BMFF image container and top-level metadata/extent boundaries found" :
        "Damaged BMFF structure or truncated image media data; original preserved"));
    return result;
}

File OpenUnique(const std::wstring& wanted, std::wstring& actual)
{
    const std::wstring fitted = safeexport::detail::FitComponentName(wanted);
    const std::size_t dot = fitted.find_last_of(L'.');
    for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
        std::wstring name = fitted;
        if (attempt) {
            wchar_t suffix[24] = {};
#ifdef _WIN32
            swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#else
            std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#endif
            name.insert(dot == std::wstring::npos ? name.size() : dot, suffix);
        }
        int code = 0;
        File f = Open(name, L"wbx", &code);
        if (f) { actual = name; return f; }
        if (code != EEXIST) break;
    }
    return File(nullptr, &std::fclose);
}

bool Delete(const std::wstring& path)
{
#ifdef _WIN32
    return _wremove(path.c_str()) == 0;
#else
    return std::remove(std::string(path.begin(), path.end()).c_str()) == 0;
#endif
}

bool Copy(FILE* in, std::uint64_t at, std::uint64_t len,
          const std::wstring& wanted, std::wstring& saved)
{
	return safeexport::CopyRange(in, at, len, wanted, saved);
}

std::wstring Wide(const std::string& value)
{
    return std::wstring(value.begin(), value.end());
}

bool Selected(const std::vector<std::string>& formats, const std::string& format)
{
    return std::find(formats.begin(), formats.end(), format) != formats.end();
}

} // anonymous namespace

bool CarveFile(const std::wstring& input, const std::wstring& outputPrefix,
    const std::wstring& reportFile, const std::vector<std::string>& formats,
    bool /*deepCheck*/, Statistics& stats, std::vector<Recovered>* exported,
    const modernscan::Index* signatures, std::uint64_t maxExportBytes,
    std::uint64_t minExportBytes, ProgressCallback callback, void* progressContext)
{
    stats = Statistics();
    File scan = Open(input, L"rb"), probe = Open(input, L"rb");
    File report = reportFile.empty() ? File(nullptr, &std::fclose) :
        OpenUnique(reportFile, stats.reportPath);
    if (!scan || !probe || (!reportFile.empty() && !report) ||
        !Size(scan.get(), stats.inputBytes)) {
        stats.error = "Cannot open HEIC/HEIF/AVIF input or per-source report";
        return false;
    }
    if (signatures && signatures->inputBytes != stats.inputBytes)
        signatures = nullptr;
    if (report) std::fprintf(report.get(), "JPEGsnoop HEIC/HEIF/AVIF recovery\nInput bytes: %llu\n",
        static_cast<unsigned long long>(stats.inputBytes));
    if (report && std::fflush(report.get())) return false;
    const std::size_t slash = outputPrefix.find_last_of(L"\\/");
    const std::wstring root = slash == std::wstring::npos ? L"." : outputPrefix.substr(0, slash);
    const std::wstring name = slash == std::wstring::npos ? outputPrefix : outputPrefix.substr(slash + 1);
    ProgressReporter notifier(callback, progressContext, stats, maxExportBytes);
    ProgressReporter* progress = callback ? &notifier : nullptr;
    if (progress) progress->Pulse(true);
    std::vector<unsigned char> buffer(kBlock + 31);
    for (std::uint64_t base = 0; base < stats.inputBytes; base += kBlock) {
        if (progress) {
            progress->State().stage = "heif-scan"; progress->State().absoluteOffset = base;
            progress->State().candidateActive = false; progress->Pulse();
        }
        if (signatures && !signatures->MayContain(modernscan::Family::Heif,
            base, std::min<std::uint64_t>(stats.inputBytes, base + kBlock)))
            continue;
        const std::size_t len = static_cast<std::size_t>(
            std::min<std::uint64_t>(buffer.size(), stats.inputBytes - base));
        if (!Read(scan.get(), base, buffer.data(), len, progress ? &progress->State() : nullptr)) {
            stats.error = "HEIF source stream read failed";
            return false;
        }
        const std::size_t valid = len == buffer.size() ? kBlock :
            (len >= 24 ? std::min<std::size_t>(kBlock, len - 23) : 0);
        for (std::size_t i = 0; i < valid; ++i) {
            const unsigned char* b = buffer.data() + i;
            if (b[4] != 'f' || std::memcmp(b + 4, "ftyp", 4)) continue;
            ++stats.candidates;
            CandidateScope candidateProgress(progress, base + i);
            Inspection info = Parse(probe.get(), base + i, stats.inputBytes, false, progress, maxExportBytes);
            if (!info.exportLimitReached && (info.format.empty() || !info.hasImageData || info.bytes < 24 ||
                !Selected(formats, info.format))) {
                ++stats.rejected;
                continue;
            }
            if (info.exportLimitReached || (maxExportBytes && info.bytes > maxExportBytes)) {
                Inspection legacy = Parse(probe.get(), base + i, stats.inputBytes, true, progress, maxExportBytes);
                if (!legacy.exportLimitReached && !legacy.format.empty() && legacy.hasImageData && legacy.bytes >= 24 &&
                    Selected(formats, legacy.format) &&
                    !modernexport::OutsideRange(legacy.bytes, minExportBytes, maxExportBytes)) {
                    legacy.complete = false;
                    legacy.damaged = true;
                    legacy.exportRangeFallback = true;
                    legacy.verdict = "EXPORT_RANGE_FALLBACK";
                    legacy.detail = info.exportLimitReached ?
                        "Compatibility prefix retained; full BMFF classification unfinished after proven size excess" :
                        "Discovered span exceeds export maximum; legacy partial span retained";
                    if (report) std::fprintf(report.get(),
                        "EXPORT_RANGE_FALLBACK type=%s offset=%llu span_bytes_or_proven_min=%llu retained_bytes=%llu max=%llu\n",
                        legacy.format.c_str(), static_cast<unsigned long long>(base + i),
                        static_cast<unsigned long long>(info.bytes),
                        static_cast<unsigned long long>(legacy.bytes),
                        static_cast<unsigned long long>(maxExportBytes));
                    info = std::move(legacy);
                }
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
            std::wstring extension = Wide(info.format);
            for (wchar_t& c : extension)
                if (c >= L'A' && c <= L'Z') c += L'a' - L'A';
            wchar_t suffix[96] = {};
#ifdef _WIN32
            swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]),
                L".export.%06u%ls.%ls", static_cast<unsigned>(
                    stats.complete + stats.partial + 1),
                info.complete ? L"" : L".partial", extension.c_str());
#else
            std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]),
                L".export.%06u%ls.%ls", static_cast<unsigned>(
                    stats.complete + stats.partial + 1),
                info.complete ? L"" : L".partial", extension.c_str());
#endif
            const std::wstring desired = root + L"/" + Wide(info.format) + L"/" + name + suffix;
            std::wstring saved;
            if (!Copy(probe.get(), base + i, info.bytes, desired, saved)) {
                stats.error = "Cannot write HEIC/HEIF/AVIF original";
                return false;
            }
            stats.exportedBytes += info.bytes;
            if (info.complete) ++stats.complete;
            else ++stats.partial;
            if (report) std::fprintf(report.get(), "%s offset=%llu bytes=%llu boxes=%u meta_boxes=%u extents=%u verdict=%s\n",
                info.format.c_str(), static_cast<unsigned long long>(base + i),
                static_cast<unsigned long long>(info.bytes), info.boxes,
                info.metaBoxes, info.itemExtents, info.verdict.c_str());
            if (exported) exported->push_back({saved, std::move(info)});
        }
    }
    if (report) std::fprintf(report.get(), "Candidates=%llu Rejected=%llu Complete=%llu Partial=%llu\n",
        static_cast<unsigned long long>(stats.candidates),
        static_cast<unsigned long long>(stats.rejected),
        static_cast<unsigned long long>(stats.complete),
        static_cast<unsigned long long>(stats.partial));
    if (report && stats.skippedSize) std::fprintf(report.get(),
        "SkippedBySizeLimit=%llu\n", static_cast<unsigned long long>(stats.skippedSize));
    if (progress) {
        progress->State().stage = "heif-scan-end"; progress->State().candidateActive = false;
        progress->State().absoluteOffset = stats.inputBytes; progress->Pulse(true);
    }
    return !report || std::fflush(report.get()) == 0;
}

#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#ifdef _WIN32
namespace {
// One WIC factory and bounded scratch buffer per Batch worker. Each image
// still owns its own decoder, frame and converter, so failures cannot leak
// state into later recovery candidates.
struct HeifWicThreadState {
    HRESULT initialized;
    IWICImagingFactory* factory = nullptr;
    std::vector<BYTE> pixels;

    HeifWicThreadState() : initialized(::CoInitializeEx(NULL, COINIT_MULTITHREADED)) {}
    ~HeifWicThreadState() {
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

HeifWicThreadState& WicThreadState()
{
    static thread_local HeifWicThreadState state;
    return state;
}
} // namespace
#endif
#endif

std::string VerifyImage(const std::wstring& path, std::string* backend)
{
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
    mediaapp::MediaRequest request{mediaapp::ValidationRoute::heif};
    request.detectIso=true;
    const auto proof=mediaapp::VerifyMedia(path,request);
    if (backend) *backend=proof.route==mediaapp::ValidationRoute::avif ? "NATIVE_AVIF" : "NATIVE_HEIF";
    return proof.Status();
#else
    if (backend) *backend = "NONE";
    std::string wicStatus = "CODEC_UNAVAILABLE";
#ifdef _WIN32
    HeifWicThreadState& context = WicThreadState();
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
        for (UINT y = 0; y < h;) {
            const UINT take = std::min(rows, h - y);
            const WICRect rect = {0, static_cast<INT>(y),
                static_cast<INT>(w), static_cast<INT>(take)};
            if (FAILED(converter->CopyPixels(&rect, stride, stride * take,
                context.pixels.data()))) { okay = false; break; }
            y += take;
        }
        if (okay) status = "DECODE_OK";
    } while (false);
    if (converter) converter->Release();
    if (frame) frame->Release();
    if (decoder) decoder->Release();
    if (status == "DECODE_OK") {
        if (backend) *backend = "WIC";
        return status;
    }
    wicStatus = status;
#endif
    // The original compressed file stays untouched. Only the automatic
    // integrity check calls the private, locally bundled pixel decoder.
    const BuiltinDecodeResult local = DecodeWithBuiltin(path);
    if (local.backend == "LIBHEIF" && backend) *backend = "LIBHEIF";
    if (local.status != "CODEC_UNAVAILABLE") return local.status;
    if (wicStatus == "CODEC_UNAVAILABLE") return local.status;
    if (backend) *backend = "WIC";
    return wicStatus;
#endif
}

bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
                   RepairResult& result, std::uint64_t maxExportBytes,
                   std::uint64_t minExportBytes, modernrepair::Observer verification)
{
    result = RepairResult();
    const Inspection& info = original.inspection;
    if (info.exportRangeFallback) return true;
    if (!info.brokenLastBoxSize || !info.brokenSizeBytes ||
        info.brokenSizeOffset >= info.bytes ||
        info.brokenSizeBytes > info.bytes - info.brokenSizeOffset)
        return true;
    const std::uint64_t header = info.brokenSizeBytes == 8 ? 16 : 8;
    const std::uint64_t boxStart = info.brokenSizeOffset -
        (info.brokenSizeBytes == 8 ? 8 : 0);
    if (boxStart > info.bytes || info.bytes - boxStart < header) return true;
    const std::uint64_t fixedLength = info.openEndedMdat ?
        info.repairTargetEnd : info.bytes;
    if (fixedLength > info.bytes || fixedLength < boxStart ||
        fixedLength - boxStart < header) return true;
    if (maxExportBytes && fixedLength > maxExportBytes) {
        result.status = "SKIPPED_SIZE_LIMIT";
        result.detail = "Repaired HEIF/AVIF would exceed the batch export limit";
        return true;
    }
    if (modernexport::BelowMinimum(fixedLength, minExportBytes)) {
        result.status = "SKIPPED_SIZE_LIMIT";
        result.detail = "Repaired HEIF/AVIF would fall below the minimum export size";
        return true;
    }
    const std::uint64_t corrected = fixedLength - boxStart;
    if (info.brokenSizeBytes == 4 && corrected > 0xffffffffULL) return true;
    File src = Open(original.path, L"rb");
    std::uint64_t length = 0;
    if (!src || !Size(src.get(), length) || length != info.bytes) {
        result.status = "IO_ERROR";
        return false;
    }
    std::wstring saved;
    if (!Copy(src.get(), 0, fixedLength, outputPrefix + L".mdat_size.export." +
        Wide(info.format), saved)) {
        result.status = "IO_ERROR";
        return false;
    }
    File modified = Open(saved, L"r+b");
    unsigned char bytes[8] = {};
    WriteBE(bytes, corrected, info.brokenSizeBytes);
    const bool ok = modified && Seek(modified.get(), info.brokenSizeOffset) &&
        std::fwrite(bytes, 1, info.brokenSizeBytes, modified.get()) ==
        info.brokenSizeBytes && std::fflush(modified.get()) == 0;
    modified.reset();
    if (!ok) {
        Delete(saved);
        result.status = "IO_ERROR";
        return false;
    }
    File proof = Open(saved, L"rb");
    std::uint64_t checkLength = 0;
    Inspection after;
    if (proof && Size(proof.get(), checkLength))
        after = Parse(proof.get(), 0, checkLength);
    proof.reset();
    if (!after.complete || after.bytes != fixedLength ||
        after.format != info.format || after.brokenLastBoxSize) {
        Delete(saved);
        result.status = "UNVERIFIED";
        result.detail = "Rewritten final mdat size failed structural recheck";
        return true;
    }
    std::string backend;
    const std::string decoded = VerifyImage(saved, verification.callback ? &backend : nullptr);
    verification.Emit(info.format.c_str(), modernrepair::Phase::candidate, original.path, saved, decoded.c_str(), backend.c_str());
    // Do not silently lose a structurally repaired candidate merely because
    // an available HEVC/AV1 decoder rejects damaged compressed pixels.
    // Retain it explicitly as STRUCTURE_ONLY, never as a pixel-level repair.
    result.status = decoded == "DECODE_OK" ? "REPAIRED" : "REPAIRED_STRUCTURE_ONLY";
    result.method = info.openEndedMdat ? "BOUND_ZERO_MDAT_TO_ILOC_EXTENT" :
        (info.shortLastMdatSize ?
        "EXTEND_FINAL_MDAT_TO_ILOC_EXTENT" : "FIX_FINAL_MDAT_SIZE");
    result.detail = decoded == "DECODE_OK" ?
        "Corrected final mdat box length; first image decoded" :
        (decoded == "DECODE_FAILED" ?
        "Structure revalidated; pixel decoder rejected damaged payload" :
        (info.openEndedMdat ?
        "Bound open-ended mdat using iloc extent; structural-only, pixels unverified" :
        (info.shortLastMdatSize ?
        "Extended final mdat to cover iloc extent; structural-only, pixels unverified" :
        "Corrected final mdat length; structural-only check, pixels unverified")));
    result.outputPath = saved;
    return true;
}

} // namespace modernheif
