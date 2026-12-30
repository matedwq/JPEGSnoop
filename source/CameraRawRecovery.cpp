// JPEGsnoop Modern 1.8.6.4.6.3: independent NEF/CR2/ARW/RAF/ORF/RW2/
// PEF/SRW/CR3 forensic extraction. Copyright (C) 2026 contributors.
// GPL-2.0-or-later. No previous-format decoder is called or modified here.
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
#include "native_app/RecoveredMedia.h"
namespace mediaapp=jpegsnoop::app;
#endif
#include "CameraRawRecovery.h"
#include "ExportSizeRange.h"
#include "SafeExport.h"
#include "RecoveryTiffTools.h"
#include "RecoveryTraversalStore.h"

#include <algorithm>
#include <array>
#include <bitset>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <exception>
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

namespace modernraw {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;
constexpr std::size_t kBlock = 1024 * 1024;


File Open(const std::wstring& path, const wchar_t* mode, int* code = nullptr)
{
    FILE* f = nullptr;
#ifdef _WIN32
    const errno_t err = _wfopen_s(&f, path.c_str(), mode);
    if (code) *code = static_cast<int>(err);
#else
    const std::string narrow(path.begin(), path.end());
    const std::wstring wm(mode);
    f = std::fopen(narrow.c_str(), std::string(wm.begin(), wm.end()).c_str());
    if (code) *code = f ? 0 : errno;
#endif
    return File(f, &std::fclose);
}

bool Seek(FILE* f, std::uint64_t off)
{
    if (off > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
        return false;
#ifdef _WIN32
    return _fseeki64(f, static_cast<__int64>(off), SEEK_SET) == 0;
#else
    return fseeko(f, static_cast<off_t>(off), SEEK_SET) == 0;
#endif
}

bool Size(FILE* f, std::uint64_t& n)
{
#ifdef _WIN32
    if (_fseeki64(f, 0, SEEK_END)) return false;
    const __int64 end = _ftelli64(f);
#else
    if (fseeko(f, 0, SEEK_END)) return false;
    const off_t end = ftello(f);
#endif
    if (end < 0) return false;
    n = static_cast<std::uint64_t>(end);
    return Seek(f, 0);
}

bool Read(FILE* f, std::uint64_t off, unsigned char* b, std::size_t n)
{
    return Seek(f, off) && std::fread(b, 1, n, f) == n;
}

std::uint64_t Num(const unsigned char* b, unsigned n, bool little)
{
    std::uint64_t value = 0;
    for (unsigned i = 0; i < n; ++i)
        value = (value << 8) | b[little ? n - 1 - i : i];
    return value;
}

unsigned Unit(unsigned type)
{
    switch (type) {
    case 1: case 2: case 6: case 7: return 1;
    case 3: case 8: return 2;
    case 4: case 9: case 11: case 13: return 4;
    case 5: case 10: case 12: case 16: case 17: case 18: return 8;
    default: return 0;
    }
}

bool Integer(unsigned type)
{
    return type == 1 || type == 3 || type == 4 || type == 13 ||
        type == 16 || type == 18;
}

struct Reader {
    FILE* file;
    std::uint64_t start;
    std::uint64_t limit;
    bool little;
    bool big;
    bool legacyBounds;
    Reader(FILE* f, std::uint64_t pos, std::uint64_t available,
           bool le, bool bt, bool legacy = false) : file(f), start(pos),
        limit(legacy ? std::min<std::uint64_t>(available, 128ULL * 1024 * 1024 * 1024) : available),
        little(le), big(bt), legacyBounds(legacy) {}
    bool Get(std::uint64_t at, unsigned char* b, std::size_t n) const {
        return at <= limit && n <= limit - at && Read(file, start + at, b, n);
    }
    std::uint64_t Num(const unsigned char* b, unsigned n) const {
        return modernraw::Num(b, n, little);
    }
    std::uint64_t Value(const unsigned char* b, unsigned n) const {
        return modernraw::Num(b, n, little);
    }
};

struct Follow {
    std::uint64_t at;
    std::uint64_t link;
    unsigned linkSize;
    bool next;
};

class ProgressReporter {
    ProgressCallback callback_;
    void* context_;
    std::uint64_t inputBytes_;
    Progress state_;
    RecoveryTraversal::StorageMetrics completed_;
    RecoveryTraversal::StorageMetrics live_[4];
    std::chrono::steady_clock::time_point last_;

    static std::uint64_t Add(std::uint64_t left, std::uint64_t right) noexcept {
        const auto maximum = (std::numeric_limits<std::uint64_t>::max)();
        return right > maximum - left ? maximum : left + right;
    }
    void Totals() noexcept {
        state_.scratchReadBytes = completed_.readBytes;
        state_.scratchWriteBytes = completed_.writeBytes;
        state_.scratchRehashes = completed_.rehashes;
        for (const auto& metrics : live_) {
            state_.scratchReadBytes = Add(state_.scratchReadBytes, metrics.readBytes);
            state_.scratchWriteBytes = Add(state_.scratchWriteBytes, metrics.writeBytes);
            state_.scratchRehashes = Add(state_.scratchRehashes, metrics.rehashes);
        }
    }
public:
    ProgressReporter(ProgressCallback callback, void* context, std::uint64_t bytes) :
        callback_(callback), context_(context), inputBytes_(bytes), completed_(), live_(), last_() {
        state_.inputBytes = bytes;
    }
    Progress& State() noexcept { return state_; }
    void Pulse(bool immediate = false) noexcept {
        if (!callback_) return;
        try {
            const auto now = std::chrono::steady_clock::now();
            if (!immediate && now - last_ < std::chrono::seconds(1)) return;
            last_ = now;
            const Progress snapshot = state_;
            callback_(snapshot, context_);
        } catch (...) {
            // Reporting is observational: even a broken callback must not
            // change traversal, outputs, limits, or the final recovery status.
        }
    }
    void BeginCandidate(std::uint64_t offset) noexcept {
        state_ = Progress();
        state_.inputBytes = inputBytes_;
        state_.candidateOffset = offset;
        state_.absoluteOffset = offset;
        state_.candidateActive = true;
        state_.stage = "candidate-enter";
        Totals();
        Pulse(true);
    }
    void EndCandidate() noexcept {
        state_.candidateActive = false;
        state_.stage = "candidate-leave";
        Totals();
        Pulse(true);
    }
    void SetMetrics(unsigned slot, const RecoveryTraversal::StorageMetrics& metrics) noexcept {
        live_[slot] = metrics;
        Totals();
    }
    void Retire(unsigned slot) noexcept {
        completed_.readBytes = Add(completed_.readBytes, live_[slot].readBytes);
        completed_.writeBytes = Add(completed_.writeBytes, live_[slot].writeBytes);
        completed_.rehashes = Add(completed_.rehashes, live_[slot].rehashes);
        live_[slot] = RecoveryTraversal::StorageMetrics();
        Totals();
    }
    void Storage(unsigned slot, const RecoveryTraversal::StorageActivity& activity) noexcept {
        SetMetrics(slot, activity.metrics);
        state_.stage = activity.stage;
        state_.scratchDone = activity.done;
        state_.scratchTotal = activity.total;
        // The helper emits immediate begin/end events, but GUI heartbeats
        // still share this one-second gate across every store and parser loop.
        Pulse();
    }
};

template <typename Store>
class StorageProgressWatch {
    Store& store_;
    ProgressReporter* reporter_;
    unsigned slot_;
    static void Notify(void* context, const RecoveryTraversal::StorageActivity& activity) noexcept {
        auto* self = static_cast<StorageProgressWatch*>(context);
        self->reporter_->Storage(self->slot_, activity);
    }
public:
    StorageProgressWatch(Store& store, ProgressReporter* reporter, unsigned slot) :
        store_(store), reporter_(reporter), slot_(slot) {
        if (reporter_) {
            reporter_->SetMetrics(slot_, store_.Metrics());
            store_.SetProgressObserver(&Notify, this);
        }
    }
    ~StorageProgressWatch() noexcept {
        if (!reporter_) return;
        try {
            store_.SetProgressObserver(nullptr, nullptr);
            Sync();
            reporter_->Retire(slot_);
        } catch (...) {}
    }
    void Sync() noexcept {
        if (!reporter_) return;
        try { reporter_->SetMetrics(slot_, store_.Metrics()); } catch (...) {}
    }
};

class CandidateProgressScope {
    ProgressReporter* reporter_;
public:
    CandidateProgressScope(ProgressReporter* reporter, std::uint64_t offset) noexcept :
        reporter_(reporter) { if (reporter_) reporter_->BeginCandidate(offset); }
    ~CandidateProgressScope() noexcept { if (reporter_) reporter_->EndCandidate(); }
};

void Reference(Inspection& result, std::uint64_t& end,
               std::uint64_t off, std::uint64_t bytes, std::uint64_t limit)
{
    if (!off || !bytes) return;
    if (off >= limit) { result.damaged = true; return; }
    if (bytes > limit - off) {
        result.damaged = true;
        end = std::max(end, limit);
    } else end = std::max(end, off + bytes);
}

// Only a range already included by the historical span calculation can
// prove oversize. Declared counts, absolute source offsets and queue sizes
// alone cannot justify stopping a forensic parse.
bool ProvenExportLimit(Inspection& result, std::uint64_t end,
    std::uint64_t maximum, ProgressReporter* progress)
{
    if (!maximum || end <= maximum) return false;
    result.bytes = end;
    result.complete = false;
    result.exportLimitReached = true;
    result.verdict = "EXPORT_LIMIT_PROVEN";
    result.detail = "Referenced RAW span exceeds export maximum; remaining full traversal not performed";
    if (progress) {
        auto& snapshot = progress->State();
        snapshot.stage = "export-limit";
        snapshot.exportLimitReached = true;
        snapshot.exportLimitBytes = maximum;
        snapshot.exportSpanLowerBound = end;
        progress->Pulse(true);
    }
    return true;
}

using IntegralArray = recoverytiff::IntegralArray<Reader>;

bool Array(const Reader& r, const unsigned char* e, unsigned type,
    std::uint64_t count, std::uint64_t bytes, std::uint64_t offset,
    unsigned inlineBytes, IntegralArray& output)
{
    return (!r.legacyBounds || count <= 500000) &&
        Integer(type) && output.Initialize(r, e, Unit(type), count,
        bytes, offset, inlineBytes, r.big ? 12 : 8);
}

void Segments(Inspection& result, std::uint64_t& end,
    const IntegralArray& offsets, const IntegralArray& lengths,
    std::uint64_t limit, bool legacyBounds = false,
    ProgressReporter* progress = nullptr, std::uint64_t sourceStart = 0,
    std::uint64_t exportMaximum = 0)
{
    if (!offsets.Size() && !lengths.Size()) return;
    if (!offsets.Size() || offsets.Size() != lengths.Size()) {
        result.damaged = true;
        if (legacyBounds) return;
    }
    const std::uint64_t count = std::min(offsets.Size(), lengths.Size());
    for (std::uint64_t i = 0; i < count; ++i) {
        if (progress && i % 1024 == 0) {
            auto& snapshot = progress->State();
            snapshot.stage = "segments";
            snapshot.arrayIndex = i;
            snapshot.arrayCount = count;
            if (!offsets.Inline())
                snapshot.absoluteOffset = sourceStart + offsets.Offset() + i * offsets.Unit();
            progress->Pulse();
        }
        std::uint64_t offset = 0, length = 0;
        if (!offsets.Get(i, offset) || !lengths.Get(i, length)) {
            result.damaged = true;
            continue;
        }
        if (!offset || !length) continue;
        if (offset >= limit) { result.damaged = true; continue; }
        Reference(result, end, offset, length, limit);
        result.hasRawData = true;
        ++result.segments;
        if (exportMaximum && end > exportMaximum) {
            if (progress) {
                progress->State().arrayIndex = i;
                progress->State().arrayCount = count;
                progress->State().absoluteOffset = sourceStart + offset;
            }
            ProvenExportLimit(result, end, exportMaximum, progress);
            return;
        }
    }
    if (progress) {
        progress->State().arrayIndex = count;
        progress->State().arrayCount = count;
    }
}

std::string Upper(std::string v)
{
    for (char& c : v) if (c >= 'a' && c <= 'z') c -= ('a' - 'A');
    return v;
}

unsigned CompressionFlag(std::uint64_t value)
{
    // Identify only observes these four codes. Unknown compression values
    // must not allocate one tree node apiece on damaged TIFF-like input.
    switch (value) {
    case 34713: return 1u;
    case 32767: return 2u;
    case 65535: return 4u;
    case 32770: return 8u;
    default: return 0u;
    }
}

std::string Identify(const std::string& make, bool cfa, unsigned compression)
{
    const std::string vendor = Upper(make);
    if (compression & 1u) return "NEF";
    if (compression & 2u) return "ARW";
    if (compression & 4u) return "PEF";
    if (compression & 8u) return "SRW";
    if (!cfa) return std::string();
    if (vendor.find("NIKON") != std::string::npos) return "NEF";
    if (vendor.find("SONY") != std::string::npos) return "ARW";
    if (vendor.find("PENTAX") != std::string::npos ||
        vendor.find("RICOH") != std::string::npos) return "PEF";
    if (vendor.find("SAMSUNG") != std::string::npos) return "SRW";
    return std::string();
}

Inspection ParseTiff(FILE* file, std::uint64_t at, std::uint64_t length,
    bool legacyBounds = false, ProgressReporter* progress = nullptr,
    std::uint64_t exportMaximum = 0)
{
    Inspection r;
    r.sourceOffset = at;
    if (progress) {
        progress->State().legacySpan = legacyBounds;
        progress->State().exportLimitReached = false;
        progress->State().exportLimitBytes = exportMaximum;
        progress->State().exportSpanLowerBound = 0;
    }
    if (at > length || length - at < 8) return r;
    unsigned char h[16] = {};
    if (!Read(file, at, h, 8)) return r;
    if (!((h[0] == 'I' && h[1] == 'I') ||
          (h[0] == 'M' && h[1] == 'M'))) return r;
    const bool little = h[0] == 'I';
    const unsigned magic = static_cast<unsigned>(Num(h + 2, 2, little));
    const bool customOrf = (magic == 0x4f52 || magic == 0x5352);
    const bool rw2 = magic == 85;
    const bool big = magic == 43;
    if (!big && magic != 42 && !customOrf && !rw2) return r;
    if (big && (length - at < 16 || !Read(file, at, h, 16) ||
        Num(h + 4, 2, little) != 8 || Num(h + 6, 2, little))) return r;
    const bool cr2 = magic == 42 && length - at >= 16 &&
        Read(file, at + 8, h + 8, 8) && h[8] == 'C' &&
        h[9] == 'R' && h[10] == 2;
    const unsigned header = big ? 16 : 8;
    Reader reader(file, at, length - at, little, big, legacyBounds);
    const std::uint64_t first = Num(h + (big ? 8 : 4), big ? 8 : 4, little);
    if (first < header || first >= reader.limit) return r;
    r.format = cr2 ? "CR2" : (customOrf ? "ORF" : (rw2 ? "RW2" : ""));
    const unsigned countSize = big ? 8 : 2;
    const unsigned entrySize = big ? 20 : 12;
    const unsigned inlineSize = big ? 8 : 4;
    const unsigned pointerSize = big ? 8 : 4;
    const unsigned minimumIfdBytes = countSize + entrySize + pointerSize;
    const auto canHoldIfd = [&](std::uint64_t offset) {
        return offset <= reader.limit && minimumIfdBytes <= reader.limit - offset;
    };
    RecoveryTraversal::SpillStack<Follow> pending;
    RecoveryTraversal::OffsetMap queued, visited;
    // Every admitted target stays queued or visited until this parse ends.
    // Cache small targets without repeatedly probing disk-backed hash pages
    // for BYTE/SHORT SubIFD arrays. NextIFD ownership/repair remains unchanged.
    std::bitset<65536> knownSmallTargets;
    struct CompletedArray {
        std::uint64_t offset = 0, count = 0;
        unsigned unit = 0;
    };
    // An evicted/colliding descriptor is merely scanned again. This fixed
    // exact-match cache adds no scratch-file failures or traversal quotas.
    std::array<CompletedArray, 512> completedArrays{};
    StorageProgressWatch<RecoveryTraversal::SpillStack<Follow>> pendingProgress(pending, progress, 0);
    StorageProgressWatch<RecoveryTraversal::OffsetMap> queuedProgress(queued, progress, 1);
    StorageProgressWatch<RecoveryTraversal::OffsetMap> visitedProgress(visited, progress, 2);
    queued.Put(first, pending.Push({first, 0, 0, false}));
    if (cr2) {
        const std::uint64_t rawIfd = Num(h + 12, 4, little);
        std::uint64_t existing = 0;
        if (rawIfd >= 16 && rawIfd < reader.limit && !queued.Find(rawIfd, existing)) {
            if (!canHoldIfd(rawIfd)) r.damaged = true;
            else queued.Put(rawIfd, pending.Push({rawIfd, 0, 0, false}));
        }
    }
    unsigned compressions = 0;
    bool unvisitedLegacyLink = false;
    std::string make;
    bool cfa = false;
    bool isDng = false;
    std::uint64_t end = cr2 ? 16 : header;
    const auto limitReached = [&]() {
        if (!exportMaximum || end <= exportMaximum) return false;
        if (progress) {
            pendingProgress.Sync(); queuedProgress.Sync(); visitedProgress.Sync();
            progress->State().visited = visited.Size();
            progress->State().pending = pending.Size();
        }
        return ProvenExportLimit(r, end, exportMaximum, progress);
    };
    if (limitReached()) return r;
    while (pending.Size() && (!legacyBounds || r.ifds < 1024)) {
        Follow job = {};
        if (!pending.Pop(job))
            throw RecoveryTraversal::TraversalIoError("RAW directory stack underflow");
        queued.Erase(job.at);
        if (!visited.Insert(job.at)) {
            // A NextIFD link pointing back into an already visited IFD
            // creates a cycle. Unlike a broken SubIFD pointer, we know the
            // exact trailing link field and can safely zero it in a COPY.
            if (job.next && !r.invalidNextIfd) {
                r.invalidNextIfd = true;
                r.brokenNextPointerOffset = job.link;
                r.brokenNextPointerBytes = job.linkSize;
            } else if (job.next) {
                r.damaged = true;
            }
            continue;
        }
        if (progress) {
            pendingProgress.Sync(); queuedProgress.Sync(); visitedProgress.Sync();
            auto& snapshot = progress->State();
            snapshot.stage = "ifd";
            snapshot.ifdOffset = at + job.at;
            snapshot.absoluteOffset = at + job.at;
            snapshot.entryIndex = snapshot.entryCount = 0;
            snapshot.arrayIndex = snapshot.arrayCount = 0;
            snapshot.visited = visited.Size();
            snapshot.pending = pending.Size();
            progress->Pulse();
        }
        unsigned char countRaw[8] = {};
        const bool countRead = reader.Get(job.at, countRaw, countSize);
        const std::uint64_t entries = countRead ? reader.Value(countRaw, countSize) : 0;
        const bool bound = countRead && entries && (!legacyBounds || entries <= 8192) &&
            job.at <= reader.limit && countSize <= reader.limit - job.at &&
            entries <= (reader.limit - job.at - countSize) / entrySize &&
            reader.limit - job.at - countSize - entries * entrySize >= pointerSize;
        if (!bound) {
            if (job.next && !r.invalidNextIfd) {
                r.invalidNextIfd = true;
                r.brokenNextPointerOffset = job.link;
                r.brokenNextPointerBytes = job.linkSize;
            } else r.damaged = true;
            continue;
        }
        const std::uint64_t size = entries * entrySize + pointerSize;
        recoverytiff::Entries<Reader> table(reader, job.at + countSize, entries, entrySize);
        ++r.ifds;
        Reference(r, end, job.at, countSize + size, reader.limit);
        if (exportMaximum && end > exportMaximum) {
            if (progress) {
                progress->State().entryIndex = 0;
                progress->State().entryCount = entries;
            }
            limitReached();
            return r;
        }
        IntegralArray strips, stripSize, tiles, tileSize;
        RecoveryTraversal::DescriptorSet followedArrays;
        StorageProgressWatch<RecoveryTraversal::DescriptorSet> arraysProgress(followedArrays, progress, 3);
        std::uint64_t jpegOffset = 0, jpegSize = 0, rw2Offset = 0;
        for (std::uint64_t i = 0; i < entries; ++i) {
            if (progress && i % 256 == 0) {
                pendingProgress.Sync(); queuedProgress.Sync(); visitedProgress.Sync(); arraysProgress.Sync();
                auto& snapshot = progress->State();
                snapshot.stage = "entries";
                snapshot.entryIndex = i; snapshot.entryCount = entries;
                snapshot.arrayIndex = snapshot.arrayCount = 0;
                snapshot.absoluteOffset = at + job.at + countSize + i * entrySize;
                snapshot.visited = visited.Size(); snapshot.pending = pending.Size();
                progress->Pulse();
            }
            const unsigned char* e = table.Get(i);
            if (!e) { r.damaged = true; break; }
            const unsigned tag = static_cast<unsigned>(reader.Value(e, 2));
            const unsigned type = static_cast<unsigned>(reader.Value(e + 2, 2));
            const unsigned unit = Unit(type);
            const std::uint64_t count = reader.Value(e + 4, big ? 8 : 4);
            const std::uint64_t off = reader.Value(e + (big ? 12 : 8), inlineSize);
            if (!unit || !count) continue;
            if (count > std::numeric_limits<std::uint64_t>::max() / unit) {
                r.damaged = true;
                continue;
            }
            const std::uint64_t bytes = count * unit;
            if (bytes > inlineSize) Reference(r, end, off, bytes, reader.limit);
            if (exportMaximum && end > exportMaximum) {
                if (progress) {
                    progress->State().entryIndex = i;
                    progress->State().entryCount = entries;
                    progress->State().arrayIndex = progress->State().arrayCount = 0;
                    progress->State().absoluteOffset = at + job.at + countSize + i * entrySize;
                }
                limitReached();
                return r;
            }
            if (tag == 50706 && type == 1 && count == 4) isDng = true;
            if (tag == 271 && type == 2 && count >= 2 && count < 256) {
                std::vector<unsigned char> raw(static_cast<std::size_t>(count));
                if (bytes <= inlineSize) std::memcpy(raw.data(), e + (big ? 12 : 8), raw.size());
                else if (!reader.Get(off, raw.data(), raw.size())) continue;
                make.assign(reinterpret_cast<const char*>(raw.data()), raw.size());
                const std::size_t nul = make.find('\0');
                if (nul != std::string::npos) make.resize(nul);
            }
            if ((rw2 && (tag == 2 || tag == 3 || tag == 0x118)) ||
                tag == 256 || tag == 257 || tag == 259 || tag == 262 ||
                tag == 513 || tag == 514 || tag == 273 || tag == 279 ||
                tag == 324 || tag == 325 || tag == 330 || tag == 34665 ||
                tag == 34853) {
                IntegralArray values;
                if (!Array(reader, e, type, count, bytes, off, inlineSize, values)) {
                    r.damaged = true;
                    continue;
                }
                std::uint64_t value = 0;
                if (!values.Get(0, value)) { r.damaged = true; continue; }
                if (tag == 256 && value <= 0xffffffffULL && !r.width)
                    r.width = static_cast<unsigned>(value);
                if (tag == 257 && value <= 0xffffffffULL && !r.height)
                    r.height = static_cast<unsigned>(value);
                if (rw2 && tag == 2 && value <= 0xffffffffULL && !r.width)
                    r.width = static_cast<unsigned>(value);
                if (rw2 && tag == 3 && value <= 0xffffffffULL && !r.height)
                    r.height = static_cast<unsigned>(value);
                if (rw2 && tag == 0x118 && values.Size() == 1)
                    rw2Offset = value;
                if (tag == 259) compressions |= CompressionFlag(value);
                if (tag == 262 && (value == 32803 || value == 34892)) cfa = true;
                if (tag == 513) jpegOffset = value;
                if (tag == 514) jpegSize = value;
                if (tag == 273) strips = std::move(values);
                if (tag == 279) stripSize = std::move(values);
                if (tag == 324) tiles = std::move(values);
                if (tag == 325) tileSize = std::move(values);
                if (tag == 330 || tag == 34665 || tag == 34853) {
                    if (!values.Inline() && !followedArrays.Insert(
                        values.Offset(), values.Size(), values.Unit())) continue;
                    const std::array<std::uint64_t, 3> arrayKey =
                        {{values.Offset(), values.Size(), values.Unit()}};
                    const std::size_t slot = RecoveryTraversal::detail::KeyHash<3>()(arrayKey) % completedArrays.size();
                    CompletedArray& completed = completedArrays[slot];
                    if (!values.Inline() && completed.count == values.Size() &&
                        completed.offset == values.Offset() && completed.unit == values.Unit()) continue;
                    bool arrayComplete = true;
                    unsigned farProbes = 0;
                    for (std::uint64_t j = 0; j < values.Size(); ++j) {
                        if (progress && j % 1024 == 0) {
                            pendingProgress.Sync(); queuedProgress.Sync(); visitedProgress.Sync(); arraysProgress.Sync();
                            auto& snapshot = progress->State();
                            snapshot.stage = "subifds";
                            snapshot.entryIndex = i; snapshot.entryCount = entries;
                            snapshot.arrayIndex = j; snapshot.arrayCount = values.Size();
                            snapshot.absoluteOffset = values.Inline() ?
                                at + job.at + countSize + i * entrySize + (big ? 12u : 8u) :
                                at + values.Offset() + j * values.Unit();
                            snapshot.visited = visited.Size(); snapshot.pending = pending.Size();
                            progress->Pulse();
                        }
                        std::uint64_t v = 0;
                        if (!values.Get(j, v)) { r.damaged = true; arrayComplete = false; break; }
                        if (v < header) continue; // Preserve the existing loose SubIFD policy.
                        const bool cacheableTarget = v < knownSmallTargets.size();
                        if (cacheableTarget && knownSmallTargets[static_cast<std::size_t>(v)]) continue;
                        // Reject impossible locations before creating graph state.
                        // Their surviving metadata span was already accounted above.
                        if (!canHoldIfd(v)) {
                            r.damaged = true;
                            if (cacheableTarget) knownSmallTargets.set(static_cast<std::size_t>(v));
                            continue;
                        }
                        std::uint64_t existing = 0;
                        if (visited.Find(v, existing) || queued.Find(v, existing)) {
                            if (cacheableTarget) knownSmallTargets.set(static_cast<std::size_t>(v));
                            continue;
                        }
                        // A fresh admitted child will eventually be visited by
                        // the unlimited primary traversal. Validate its exact
                        // count/table bounds before using that future span as
                        // a size proof. The legacy pass has an IFD-count limit,
                        // so the same lookahead would not be sound there.
                        if (!legacyBounds && exportMaximum && v > exportMaximum &&
                            (farProbes < 16 || j % 1024 == 0) &&
                            !std::ferror(file) && !std::feof(file)) {
                            if (farProbes < 16) ++farProbes;
                            unsigned char farCountRaw[8] = {};
                            const bool readCount = reader.Get(v, farCountRaw, countSize);
                            const std::uint64_t farEntries = readCount ? reader.Value(farCountRaw, countSize) : 0;
                            const bool validFar = readCount && farEntries &&
                                countSize <= reader.limit - v &&
                                farEntries <= (reader.limit - v - countSize) / entrySize &&
                                reader.limit - v - countSize - farEntries * entrySize >= pointerSize;
                            if (validFar) {
                                Reference(r, end, v, countSize + farEntries * entrySize + pointerSize, reader.limit);
                                if (progress) {
                                    progress->State().ifdOffset = at + v;
                                    progress->State().absoluteOffset = at + v;
                                    progress->State().entryIndex = 0;
                                    progress->State().entryCount = farEntries;
                                    progress->State().arrayIndex = j;
                                    progress->State().arrayCount = values.Size();
                                }
                                if (limitReached()) return r;
                            }
                            // This optional probe started with clean stream
                            // flags. Do not let a failed probe poison normal
                            // queueing or later, historically required reads.
                            if (!readCount) std::clearerr(file);
                        }
                        queued.Put(v, pending.Push({v, 0, 0, false}));
                        if (cacheableTarget) knownSmallTargets.set(static_cast<std::size_t>(v));
                    }
                    // Failed/partial reads are never remembered as complete:
                    // a later IFD may retry the same descriptor successfully.
                    if (!values.Inline() && arrayComplete)
                        completed = {values.Offset(), values.Size(), values.Unit()};
                    if (progress) {
                        progress->State().arrayIndex = values.Size();
                        progress->State().arrayCount = values.Size();
                    }
                }
            }
        }
        if (progress) {
            pendingProgress.Sync(); queuedProgress.Sync(); visitedProgress.Sync(); arraysProgress.Sync();
            progress->State().visited = visited.Size();
            progress->State().pending = pending.Size();
            progress->State().entryIndex = entries;
            progress->State().entryCount = entries;
        }
        // Some Panasonic RW2 files store the raw strip offset in tag 0x118
        // instead of the ordinary StripOffsets field (0x111).
        if (rw2 && !strips.Size() && rw2Offset && stripSize.Size() == 1) {
            std::uint64_t length = 0;
            if (stripSize.Get(0, length) && length && rw2Offset < reader.limit) {
                Reference(r, end, rw2Offset, length, reader.limit);
                r.hasRawData = true;
                ++r.segments;
            } else r.damaged = true;
            if (limitReached()) return r;
        } else Segments(r, end, strips, stripSize, reader.limit, legacyBounds, progress, at, exportMaximum);
        if (r.exportLimitReached) return r;
        Segments(r, end, tiles, tileSize, reader.limit, legacyBounds, progress, at, exportMaximum);
        if (r.exportLimitReached) return r;
        if (jpegOffset && jpegSize && jpegOffset < reader.limit) {
            Reference(r, end, jpegOffset, jpegSize, reader.limit);
            ++r.segments;
            if (limitReached()) return r;
        }
        const std::uint64_t nextAt = job.at + countSize + entries * entrySize;
        if (progress) progress->State().absoluteOffset = at + nextAt;
        unsigned char nextRaw[8] = {};
        if (!reader.Get(nextAt, nextRaw, pointerSize)) { r.damaged = true; continue; }
        const std::uint64_t next = reader.Value(nextRaw, pointerSize);
        if (next) {
            std::uint64_t existing = 0;
            if (visited.Find(next, existing)) {
                if (!r.invalidNextIfd) {
                    r.invalidNextIfd = true;
                    r.brokenNextPointerOffset = nextAt;
                    r.brokenNextPointerBytes = pointerSize;
                } else r.damaged = true;
            } else if (!canHoldIfd(next)) {
                // An impossible NextIFD would be the next LIFO job. Record its
                // precise repair field without putting a junk address in RAM
                // or in the disk index. The legacy-span fallback stops before
                // popping this job when its historical IFD count is reached.
                if (legacyBounds && r.ifds >= 1024) unvisitedLegacyLink = true;
                else if (!r.invalidNextIfd) {
                    r.invalidNextIfd = true;
                    r.brokenNextPointerOffset = nextAt;
                    r.brokenNextPointerBytes = pointerSize;
                } else r.damaged = true;
            } else if (!queued.Find(next, existing)) {
                queued.Put(next, pending.Push({next, nextAt, pointerSize, true}));
            } else {
                const Follow queuedJob = pending.Read(existing);
                if (!queuedJob.next) {
                    // Replace the same stack slot: moving it to the top would
                    // change first dimensions, last Make and broken-link order.
                    pending.Update(existing, {next, nextAt, pointerSize, true});
                }
            }
        }
    }
    if (progress) {
        pendingProgress.Sync(); queuedProgress.Sync(); visitedProgress.Sync();
        progress->State().visited = visited.Size();
        progress->State().pending = pending.Size();
    }
    if (pending.Size() || unvisitedLegacyLink) r.damaged = true;
    if (isDng) return Inspection(); // The earlier DNG module owns these outputs.
    if (r.format.empty()) r.format = Identify(make, cfa, compressions);
    if (r.format.empty() || !r.ifds || !r.hasRawData) return Inspection();
    r.bytes = end;
    r.complete = !r.damaged && !r.invalidNextIfd && r.width && r.height;
    r.verdict = r.invalidNextIfd ? "BAD_NEXT_IFD" :
        (r.complete ? "STRUCTURE_OK" : "PARTIAL_RAW");
    r.detail = r.invalidNextIfd ? "Invalid trailing TIFF directory pointer" :
        (r.complete ? "RAW IFD and referenced data spans present" :
         "Damaged or incomplete metadata/pixel references; original bytes preserved");
    return r;
}

std::uint64_t Big32(const unsigned char* b)
{
    return Num(b, 4, false);
}

Inspection ParseRaf(FILE* file, std::uint64_t at, std::uint64_t length, bool legacyBounds = false)
{
    Inspection r;
    r.sourceOffset = at;
    if (at > length || length - at < 108) return r;
    unsigned char h[108] = {};
    if (!Read(file, at, h, sizeof(h)) ||
        std::memcmp(h, "FUJIFILMCCD-RAW ", 16)) return r;
    r.format = "RAF";
    const std::uint64_t jpeg = Big32(h + 84), jpegLen = Big32(h + 88);
    const std::uint64_t meta = Big32(h + 92), metaLen = Big32(h + 96);
    const std::uint64_t raw = Big32(h + 100), rawLen = Big32(h + 104);
    Reader reader(file, at, length - at, false, false, legacyBounds);
    std::uint64_t end = 108;
    if (!raw || !rawLen || raw >= reader.limit || raw < 108)
        return Inspection();
    // A truncated RAF has a 32-bit raw-length field which still describes
    // the original full mosaic. If the surviving stream ends inside that
    // extent and the independent JPEG/CFA-header ranges are intact, an
    // additional copy may adjust the length to the surviving byte count.
    // This does NOT recover missing pixel data.
    const bool rawPastEnd = rawLen > reader.limit - raw;
    const bool jpegInBounds = !jpegLen || (jpeg >= 108 &&
        jpeg < reader.limit && jpegLen <= reader.limit - jpeg);
    const bool metaInBounds = !metaLen || (meta >= 108 &&
        meta < reader.limit && metaLen <= reader.limit - meta);
    if (rawPastEnd && jpegInBounds && metaInBounds &&
        reader.limit - raw >= 64 && reader.limit - raw <= 0xffffffffULL) {
        r.invalidRafLength = true;
        r.rafCorrectedLength = reader.limit - raw;
    }
    Reference(r, end, raw, rawLen, reader.limit);
    if (jpeg && jpegLen) Reference(r, end, jpeg, jpegLen, reader.limit);
    if (meta && metaLen) Reference(r, end, meta, metaLen, reader.limit);
    r.hasRawData = true;
    r.segments = 1 + (jpeg && jpegLen ? 1u : 0u);
    r.complete = !r.damaged;
    r.bytes = end;
    r.verdict = r.invalidRafLength ? "BAD_RAF_RAW_LENGTH" :
        (r.complete ? "STRUCTURE_OK" : "PARTIAL_RAW");
    r.detail = r.invalidRafLength ?
        "RAF raw length exceeds surviving data; header-only repair possible" :
        (r.complete ? "RAF JPEG/metadata/CFA extents present" :
        "RAF offset/length exceeds available data; surviving bytes preserved");
    return r;
}

bool BoxName(const unsigned char* b)
{
    for (unsigned i = 0; i < 4; ++i)
        if (b[i] < 0x20 || b[i] > 0x7e) return false;
    return true;
}

Inspection ParseCr3(FILE* file, std::uint64_t at, std::uint64_t length,
    bool legacyBounds = false, ProgressReporter* progress = nullptr)
{
    Inspection r;
    r.sourceOffset = at;
    if (at > length || length - at < 24) return r;
    Reader reader(file, at, length - at, false, false, legacyBounds);
    unsigned char h[32] = {};
    if (!reader.Get(0, h, 24) || std::memcmp(h + 4, "ftyp", 4) ||
        std::memcmp(h + 8, "crx ", 4)) return r;
    const std::uint64_t ftyp = Big32(h);
    if (ftyp < 16 || (legacyBounds && ftyp > 1024 * 1024) || ftyp > reader.limit) return r;
    r.format = "CR3";
    bool moov = false, mdat = false;
    std::uint64_t end = 0;
    for (std::uint64_t boxes = 0; end + 8 <= reader.limit &&
        (!legacyBounds || boxes < 1000000); ++boxes) {
        if (progress && boxes % 1024 == 0) {
            auto& snapshot = progress->State();
            snapshot.stage = "cr3-boxes";
            snapshot.legacySpan = legacyBounds;
            snapshot.entryIndex = boxes; snapshot.entryCount = 0;
            snapshot.absoluteOffset = at + end;
            progress->Pulse();
        }
        unsigned char b[16] = {};
        if (!reader.Get(end, b, 8) || !BoxName(b + 4)) break;
        // A second file-type box after a complete CR3 is a new container,
        // not a continuation of the first file. Do not inspect inside mdat.
        if (!legacyBounds && moov && mdat && std::memcmp(b + 4, "ftyp", 4) == 0)
            break;
        const bool completeBeforeBox = moov && mdat;
        std::uint64_t size = Big32(b);
        unsigned header = 8;
        if (size == 1) {
            if (!reader.Get(end, b, 16)) { r.damaged = true; break; }
            size = Num(b + 8, 8, false);
            header = 16;
        }
        if (size == 0) {
            // Length zero means EOF. This cannot be resolved when carving
            // an embedded file out of an arbitrary disk stream.
            r.damaged = true;
            if (!legacyBounds && std::memcmp(b + 4, "mdat", 4) == 0 && moov) {
                // Keep an open-ended media box as an uncertain partial
                // original, as in the independent HEIF carver.
                mdat = true;
                end = reader.limit;
            }
            break;
        }
        if (size < header || (legacyBounds && size > 128ULL * 1024 * 1024 * 1024)) { r.damaged = true; break; }
        if (boxes == 0 && (std::memcmp(b + 4, "ftyp", 4) || size != ftyp))
            return Inspection();
        if (std::memcmp(b + 4, "moov", 4) == 0) moov = true;
        if (std::memcmp(b + 4, "mdat", 4) == 0) mdat = true;
        if (size > reader.limit - end) {
            // An unknown truncated vendor box can be genuine. Only treat
            // an out-of-range unknown box as a printable garbage boundary
            // when its size field is also four printable ASCII bytes.
            // Retain plausible truncated boxes and all fully bounded boxes.
            if (!legacyBounds && completeBeforeBox && header == 8 && BoxName(b) &&
                std::memcmp(b + 4, "mdat", 4) && std::memcmp(b + 4, "moov", 4) &&
                std::memcmp(b + 4, "uuid", 4) && std::memcmp(b + 4, "free", 4) &&
                std::memcmp(b + 4, "skip", 4) && std::memcmp(b + 4, "wide", 4) &&
                std::memcmp(b + 4, "meta", 4) && std::memcmp(b + 4, "mfra", 4) &&
                std::memcmp(b + 4, "moof", 4)) break;
            r.damaged = true;
            if (mdat || moov) end = reader.limit;
            break;
        }
        end += size;
        if (progress) {
            progress->State().entryIndex = boxes + 1;
            progress->State().absoluteOffset = at + end;
        }
    }
    if (!moov || !mdat || end <= ftyp) return Inspection();
    r.hasRawData = true;
    r.segments = 1;
    r.bytes = end;
    r.complete = !r.damaged;
    r.verdict = r.complete ? "CONTAINER_OK" : "PARTIAL_RAW";
    r.detail = r.complete ? "Canon CR3 ftyp/moov/mdat box extents present" :
        "Incomplete CR3 box; surviving original bytes preserved";
    return r;
}

File OpenUnique(const std::wstring& wanted, std::wstring& path)
{
    const std::wstring fitted = safeexport::detail::FitComponentName(wanted);
    const std::size_t dot = fitted.find_last_of(L'.');
    for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
        std::wstring name = fitted;
        if (attempt) {
            wchar_t suffix[32] = {};
#ifdef _WIN32
            swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#else
            std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#endif
            name.insert(dot == std::wstring::npos ? name.size() : dot, suffix);
        }
        int err = 0;
        File out = Open(name, L"wbx", &err);
        if (out) { path = name; return out; }
        if (err != EEXIST) break;
    }
    return File(nullptr, &std::fclose);
}

bool Delete(const std::wstring& name)
{
#ifdef _WIN32
    return _wremove(name.c_str()) == 0;
#else
    return std::remove(std::string(name.begin(), name.end()).c_str()) == 0;
#endif
}

bool Copy(FILE* source, std::uint64_t at, std::uint64_t bytes,
          const std::wstring& desired, std::wstring& saved)
{
	return safeexport::CopyRange(source, at, bytes, desired, saved);
}

std::wstring Wide(const std::string& value)
{
    return std::wstring(value.begin(), value.end());
}

bool Enabled(const std::vector<std::string>& types, const std::string& format)
{
    return std::find(types.begin(), types.end(), format) != types.end();
}

} // anonymous namespace

bool CarveFile(const std::wstring& input, const std::wstring& outputPrefix,
    const std::wstring& reportFile, const std::vector<std::string>& selectedFormats,
    bool /*deepCheck*/, Statistics& stats, std::vector<Recovered>* exported,
    const modernscan::Index* signatures, std::uint64_t maxExportBytes,
    std::uint64_t minExportBytes, ProgressCallback progressCallback, void* progressContext)
{
    stats = Statistics();
    File scan = Open(input, L"rb"), probe = Open(input, L"rb");
    File report = reportFile.empty() ? File(nullptr, &std::fclose) :
        OpenUnique(reportFile, stats.reportPath);
    if (!scan || !probe || (!reportFile.empty() && !report) ||
        !Size(scan.get(), stats.inputBytes)) {
        stats.error = "Cannot open RAW input or per-source report";
        return false;
    }
    if (signatures && signatures->inputBytes != stats.inputBytes)
        signatures = nullptr;
    if (report) std::fprintf(report.get(), "JPEGsnoop camera RAW recovery\nInput bytes: %llu\n",
        static_cast<unsigned long long>(stats.inputBytes));
    if (report && std::fflush(report.get())) return false;
    const std::size_t sep = outputPrefix.find_last_of(L"\\/");
    const std::wstring root = sep == std::wstring::npos ? L"." : outputPrefix.substr(0, sep);
    const std::wstring name = sep == std::wstring::npos ?
        outputPrefix : outputPrefix.substr(sep + 1);
    ProgressReporter notifier(progressCallback, progressContext, stats.inputBytes);
    ProgressReporter* progress = progressCallback ? &notifier : nullptr;
    if (progress) progress->Pulse(true);
    const bool wantRaf = Enabled(selectedFormats, "RAF");
    const bool wantCr3 = Enabled(selectedFormats, "CR3");
    const bool wantTiffRaw = Enabled(selectedFormats, "NEF") ||
        Enabled(selectedFormats, "CR2") || Enabled(selectedFormats, "ARW") ||
        Enabled(selectedFormats, "ORF") || Enabled(selectedFormats, "RW2") ||
        Enabled(selectedFormats, "PEF") || Enabled(selectedFormats, "SRW");
    const auto traversalFailure = [&](std::uint64_t offset, const std::exception& error) {
        ++stats.traversalFailures;
        if (stats.error.empty()) stats.error = "RAW traversal failed at offset " +
            std::to_string(offset) + ": " + error.what();
    };
    std::vector<unsigned char> window(kBlock + 31);
    for (std::uint64_t base = 0; base < stats.inputBytes; base += kBlock) {
        if (progress) {
            progress->State().stage = "scan";
            progress->State().candidateActive = false;
            progress->State().absoluteOffset = base;
            progress->Pulse();
        }
        if (signatures && !signatures->MayContain(modernscan::Family::Raw,
            base, std::min<std::uint64_t>(stats.inputBytes, base + kBlock)))
            continue;
        const std::size_t length = static_cast<std::size_t>(
            std::min<std::uint64_t>(window.size(), stats.inputBytes - base));
        if (!Read(scan.get(), base, window.data(), length)) {
            stats.error = "RAW stream read failure";
            return false;
        }
        const std::size_t valid = length == window.size() ? kBlock :
            (length >= 8 ? std::min(kBlock, length - 7) : 0);
        for (std::size_t i = 0; i < valid; ++i) {
            const unsigned char* b = window.data() + i;
            const bool isTiff = modernscan::RawTiffHeader(b);
            const bool isRaf = length - i >= 16 &&
                b[0] == 'F' && !std::memcmp(b, "FUJIFILMCCD-RAW ", 16);
            const bool isCr3 = length - i >= 24 && b[4] == 'f' &&
                !std::memcmp(b + 4, "ftyp", 4) && !std::memcmp(b + 8, "crx ", 4);
            if (!isTiff && !isRaf && !isCr3) continue;
            ++stats.candidates;
            if ((isRaf && !wantRaf) || (!isRaf && isCr3 && !wantCr3) ||
                (!isRaf && !isCr3 && !wantTiffRaw)) {
                ++stats.rejected;
                continue;
            }
            const std::uint64_t at = base + i;
            CandidateProgressScope candidateProgress(progress, at);
            Inspection info;
            try {
                info = isRaf ? ParseRaf(probe.get(), at, stats.inputBytes) :
                    (isCr3 ? ParseCr3(probe.get(), at, stats.inputBytes, false, progress) :
                             ParseTiff(probe.get(), at, stats.inputBytes, false, progress, maxExportBytes));
            } catch (const std::exception& error) {
                traversalFailure(at, error);
                continue; // A failed candidate must not hide later images.
            }
            // A proven oversized span may stop before its vendor or image
            // tags are reached. The compatible legacy-prefix check therefore
            // has to run before the ordinary format/data acceptance filter.
            if (!info.exportLimitReached && (info.format.empty() || !info.hasRawData || info.bytes < 8 ||
                !Enabled(selectedFormats, info.format))) {
                ++stats.rejected;
                continue;
            }
            if (info.exportLimitReached || (maxExportBytes && info.bytes > maxExportBytes)) {
                Inspection legacy;
                try {
                    legacy = isRaf ? ParseRaf(probe.get(), at, stats.inputBytes, true) :
                        (isCr3 ? ParseCr3(probe.get(), at, stats.inputBytes, true, progress) :
                                 ParseTiff(probe.get(), at, stats.inputBytes, true, progress, maxExportBytes));
                } catch (const std::exception& error) {
                    traversalFailure(at, error);
                    continue;
                }
                if (!legacy.exportLimitReached && !legacy.format.empty() && legacy.hasRawData && legacy.bytes >= 8 &&
                    Enabled(selectedFormats, legacy.format) &&
                    !modernexport::OutsideRange(legacy.bytes, minExportBytes, maxExportBytes)) {
                    legacy.complete = false;
                    legacy.damaged = true;
                    legacy.exportRangeFallback = true;
                    legacy.verdict = "EXPORT_RANGE_FALLBACK";
                    legacy.detail = info.exportLimitReached ?
                        "Compatibility prefix retained; full RAW classification unfinished after proven size excess" :
                        "Discovered span exceeds export maximum; legacy partial span retained";
                    if (report) {
                        if (info.exportLimitReached) std::fprintf(report.get(),
                            "EXPORT_RANGE_FALLBACK type=%s offset=%llu proven_min_bytes=%llu retained_bytes=%llu max=%llu full_traversal=0 export_limit_proven=1 classification_unfinished=1\n",
                            legacy.format.c_str(), static_cast<unsigned long long>(at),
                            static_cast<unsigned long long>(info.bytes),
                            static_cast<unsigned long long>(legacy.bytes),
                            static_cast<unsigned long long>(maxExportBytes));
                        else std::fprintf(report.get(),
                            "EXPORT_RANGE_FALLBACK type=%s offset=%llu full_bytes=%llu retained_bytes=%llu max=%llu\n",
                            legacy.format.c_str(), static_cast<unsigned long long>(at),
                            static_cast<unsigned long long>(info.bytes),
                            static_cast<unsigned long long>(legacy.bytes),
                            static_cast<unsigned long long>(maxExportBytes));
                    }
                    info = std::move(legacy);
                }
            }
            if (modernexport::OutsideRange(info.bytes, minExportBytes, maxExportBytes)) {
                ++stats.skippedSize;
                if (report) {
                    if (info.exportLimitReached) std::fprintf(report.get(),
                        "SKIPPED_SIZE_LIMIT type=%s offset=%llu proven_min_bytes=%llu min=%llu max=%llu full_traversal=0 export_limit_proven=1 classification_unfinished=1\n",
                        info.format.c_str(), static_cast<unsigned long long>(at),
                        static_cast<unsigned long long>(info.bytes),
                        static_cast<unsigned long long>(minExportBytes),
                        static_cast<unsigned long long>(maxExportBytes));
                    else std::fprintf(report.get(),
                        "SKIPPED_SIZE_LIMIT type=%s offset=%llu bytes=%llu min=%llu max=%llu\n",
                        info.format.c_str(), static_cast<unsigned long long>(at),
                        static_cast<unsigned long long>(info.bytes),
                        static_cast<unsigned long long>(minExportBytes),
                        static_cast<unsigned long long>(maxExportBytes));
                }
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
            std::wstring path;
            // File name ends in the conventional lowercase RAW extension.
            const std::wstring desired = root + L"/" + Wide(info.format) +
                L"/" + name + suffix;
            if (!Copy(probe.get(), at, info.bytes, desired, path)) {
                stats.error = "Cannot save extracted RAW original";
                return false;
            }
            stats.exportedBytes += info.bytes;
            if (info.complete) ++stats.complete;
            else ++stats.partial;
            if (report) std::fprintf(report.get(), "%s offset=%llu bytes=%llu complete=%u ifds=%u segments=%u verdict=%s\n",
                info.format.c_str(), static_cast<unsigned long long>(at),
                static_cast<unsigned long long>(info.bytes), info.complete ? 1u : 0u,
                info.ifds, info.segments, info.verdict.c_str());
            if (exported) exported->push_back({path, std::move(info)});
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
        progress->State().stage = "scan-end";
        progress->State().candidateActive = false;
        progress->State().absoluteOffset = stats.inputBytes;
        progress->Pulse(true);
    }
    const bool reportOkay = !report || std::fflush(report.get()) == 0;
    return stats.traversalFailures == 0 && reportOkay;
}

std::string VerifyImage(const std::wstring& path, unsigned width, unsigned height)
{
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
    return mediaapp::VerifyMedia(path,{mediaapp::ValidationRoute::camera_raw,width,height}).Status();
#else
#ifdef _WIN32
    const HRESULT initialized = ::CoInitializeEx(NULL, COINIT_MULTITHREADED);
    const bool uninitialize = SUCCEEDED(initialized);
    IWICImagingFactory* factory = nullptr;
    IWICBitmapDecoder* decoder = nullptr;
    IWICBitmapFrameDecode* frame = nullptr;
    IWICFormatConverter* converter = nullptr;
    std::string status = "DECODE_FAILED";
    do {
        if (FAILED(::CoCreateInstance(CLSID_WICImagingFactory, NULL,
            CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory)))) break;
        const HRESULT created = factory->CreateDecoderFromFilename(path.c_str(),
            NULL, GENERIC_READ, WICDecodeMetadataCacheOnDemand, &decoder);
        if (created == WINCODEC_ERR_COMPONENTNOTFOUND ||
            created == WINCODEC_ERR_UNKNOWNIMAGEFORMAT) {
            status = "CODEC_UNAVAILABLE";
            break;
        }
        if (FAILED(created) || FAILED(decoder->GetFrame(0, &frame))) break;
        UINT w = 0, h = 0;
        if (FAILED(frame->GetSize(&w, &h))) break;
        // Some RAW formats expose a scaled embedded preview as WIC frame 0.
        // Do not misclassify its dimensions as a corrupt mosaic.
        if (!w || !h) break;
        if (FAILED(factory->CreateFormatConverter(&converter))) break;
        if (FAILED(converter->Initialize(frame, GUID_WICPixelFormat32bppBGRA,
            WICBitmapDitherTypeNone, NULL, 0, WICBitmapPaletteTypeCustom))) break;
        const std::uint64_t stride64 = static_cast<std::uint64_t>(w) * 4;
        if (!stride64 || stride64 > 8ULL * 1024 * 1024) {
            status = "DECODE_SKIPPED_SIZE";
            break;
        }
        const UINT stride = static_cast<UINT>(stride64);
        const UINT rows = std::max(1u, (8u * 1024u * 1024u) / stride);
        std::vector<BYTE> pixels(static_cast<std::size_t>(stride) * rows);
        bool okay = true;
        for (UINT y = 0; y < h;) {
            const UINT take = std::min(rows, h - y);
            const WICRect rect = {0, static_cast<INT>(y),
                static_cast<INT>(w), static_cast<INT>(take)};
            if (FAILED(converter->CopyPixels(&rect, stride, stride * take,
                pixels.data()))) { okay = false; break; }
            y += take;
        }
        if (okay) status = "DECODE_OK";
    } while (false);
    if (converter) converter->Release();
    if (frame) frame->Release();
    if (decoder) decoder->Release();
    if (factory) factory->Release();
    if (uninitialize) ::CoUninitialize();
    (void)width; (void)height;
    return status;
#else
    (void)path; (void)width; (void)height;
    return "CODEC_UNAVAILABLE";
#endif
#endif
}

bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
                   RepairResult& repair, std::uint64_t maxExportBytes,
                   std::uint64_t minExportBytes, modernrepair::Observer verification)
{
    repair = RepairResult();
    const Inspection& info = original.inspection;
    if (info.exportRangeFallback || info.exportLimitReached) return true;
    if (maxExportBytes && info.bytes > maxExportBytes) {
        repair.status = "SKIPPED_SIZE_LIMIT";
        repair.detail = "Repaired camera RAW would exceed the batch export limit";
        return true;
    }
    if (modernexport::BelowMinimum(info.bytes, minExportBytes)) {
        repair.status = "SKIPPED_SIZE_LIMIT";
        repair.detail = "Repaired camera RAW would fall below the minimum export size";
        return true;
    }
    if (info.format == "RAF" && info.invalidRafLength) {
        if (!info.rafCorrectedLength || info.rafCorrectedLength > 0xffffffffULL)
            return true;
        File source = Open(original.path, L"rb");
        std::uint64_t length = 0;
        unsigned char header[108] = {};
        if (!source || !Size(source.get(), length) || length != info.bytes ||
            !Read(source.get(), 0, header, sizeof(header))) {
            repair.status = "IO_ERROR";
            return false;
        }
        if (std::memcmp(header, "FUJIFILMCCD-RAW ", 16)) return true;
        const std::uint64_t start = Big32(header + 100);
        const std::uint64_t declared = Big32(header + 104);
        if (start < 108 || start >= length ||
            info.rafCorrectedLength != length - start ||
            declared <= info.rafCorrectedLength) return true;
        std::wstring saved;
        if (!Copy(source.get(), 0, length, outputPrefix +
            L".raf_length.export.raf", saved)) {
            repair.status = "IO_ERROR";
            return false;
        }
        File patched = Open(saved, L"r+b");
        const std::uint32_t newLength =
            static_cast<std::uint32_t>(info.rafCorrectedLength);
        const unsigned char bytes[4] = {
            static_cast<unsigned char>((newLength >> 24) & 255),
            static_cast<unsigned char>((newLength >> 16) & 255),
            static_cast<unsigned char>((newLength >> 8) & 255),
            static_cast<unsigned char>(newLength & 255)
        };
        const bool wrote = patched && Seek(patched.get(), 104) &&
            std::fwrite(bytes, 1, sizeof(bytes), patched.get()) == sizeof(bytes) &&
            std::fflush(patched.get()) == 0;
        patched.reset();
        if (!wrote) {
            Delete(saved);
            repair.status = "IO_ERROR";
            return false;
        }
        File proof = Open(saved, L"rb");
        std::uint64_t checkedBytes = 0;
        Inspection after;
        if (proof && Size(proof.get(), checkedBytes))
            after = ParseRaf(proof.get(), 0, checkedBytes);
        proof.reset();
        if (!after.complete || after.format != "RAF" ||
            after.bytes != info.bytes || after.segments != info.segments ||
            after.invalidRafLength) {
            Delete(saved);
            repair.status = "UNVERIFIED";
            repair.detail = "RAF header-length correction failed validation";
            return true;
        }
        const std::string decoded = VerifyImage(saved, after.width, after.height);
        verification.Emit(info.format.c_str(), modernrepair::Phase::candidate, original.path, saved, decoded.c_str());
        repair.status = decoded == "DECODE_OK" ?
            "REPAIRED" : "REPAIRED_STRUCTURE_ONLY";
        repair.method = "TRIM_RAF_LENGTH_TO_SURVIVING_DATA";
        repair.outputPath = saved;
        repair.detail = decoded == "DECODE_OK" ?
            "RAF data length corrected; a RAW/preview frame decoded" :
            "RAF length corrected; missing sensor pixels were NOT reconstructed";
        return true;
    }
    // A NextIFD field can overlap a malformed SubIFD array or other metadata.
    // Zeroing that field may repair both references. Early bounds diagnostics
    // must not suppress a copy that the full structural proof can validate.
    if (!info.invalidNextIfd ||
        info.brokenNextPointerBytes == 0 ||
        info.brokenNextPointerOffset >= info.bytes ||
        info.brokenNextPointerBytes > info.bytes - info.brokenNextPointerOffset)
        return true;
    File source = Open(original.path, L"rb");
    std::uint64_t length = 0;
    if (!source || !Size(source.get(), length) || length != info.bytes) {
        repair.status = "IO_ERROR";
        return false;
    }
    std::wstring saved;
    if (!Copy(source.get(), 0, length, outputPrefix + L".ifd_link.export." +
        Wide(info.format), saved)) {
        repair.status = "IO_ERROR";
        return false;
    }
    File patched = Open(saved, L"r+b");
    unsigned char zero[8] = {};
    const bool wrote = patched && Seek(patched.get(), info.brokenNextPointerOffset) &&
        std::fwrite(zero, 1, info.brokenNextPointerBytes, patched.get()) ==
        info.brokenNextPointerBytes && std::fflush(patched.get()) == 0;
    patched.reset();
    if (!wrote) {
        Delete(saved);
        repair.status = "IO_ERROR";
        return false;
    }
    File proof = Open(saved, L"rb");
    std::uint64_t candidateBytes = 0;
    Inspection after;
    try {
        if (proof && Size(proof.get(), candidateBytes))
            after = ParseTiff(proof.get(), 0, candidateBytes);
    } catch (const std::exception& error) {
        proof.reset();
        Delete(saved);
        repair.status = "IO_ERROR";
        repair.detail = std::string("RAW repair traversal failed: ") + error.what();
        return false;
    }
    proof.reset();
    if (!after.complete || after.format != info.format ||
        after.width != info.width || after.height != info.height ||
        after.segments != info.segments) {
        Delete(saved);
        repair.status = "UNVERIFIED";
        repair.detail = "Repaired IFD structure could not be revalidated";
        return true;
    }
    const std::string check = VerifyImage(saved, after.width, after.height);
    verification.Emit(info.format.c_str(), modernrepair::Phase::candidate, original.path, saved, check.c_str());
    // Preview evidence alone cannot establish sensor decoding.
    // The validated IFD correction is useful even without decoded pixels.
    repair.status = check == "DECODE_OK" ? "REPAIRED" : "REPAIRED_STRUCTURE_ONLY";
    repair.method = "ZERO_DANGLING_NEXT_IFD";
    repair.outputPath = saved;
    repair.detail = check == "DECODE_OK" ?
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
        "Dangling NextIFD removed; pixels decoded" :
#else
        "Dangling NextIFD removed; WIC decoded first frame" :
#endif
        "Dangling NextIFD removed; directory structure verified without RAW codec";
    if (check == "DECODE_FAILED")
        repair.detail = "Dangling NextIFD removed; directory structure verified; pixel decoding failed";
    return true;
}

} // namespace modernraw
