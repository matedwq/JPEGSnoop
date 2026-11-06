// Bounded, live RAW diagnostics. Observations never control recovery.
// GPL-2.0-or-later.
#pragma once
#include "CameraRawRecovery.h"
#include "SafeExport.h"
#include <chrono>
#include <cstdio>
#include <ctime>
#include <iomanip>
#include <locale>
#include <sstream>
#include <string>
#ifdef _WIN32
#include <psapi.h>
#include <io.h>
#include <fcntl.h>
#pragma comment(lib, "psapi.lib")
#else
#include <unistd.h>
#endif

namespace rawdiagnostic {

inline std::string Quote(const std::string& text) {
    std::string out = "\"";
    const char* hex = "0123456789abcdef";
    for (unsigned char c : text) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c < 32) { out += "\\u00"; out += hex[c >> 4]; out += hex[c & 15]; }
        else out += static_cast<char>(c);
    }
    return out + '"';
}

struct Options {
    std::string build, source, batchFormats, executable;
    std::uint64_t inputBytes = 0, minimum = 0, maximum = 0;
    unsigned workers = 0;
    bool repair = false, indexed = false;
    std::uint64_t partBytes = 4ULL * 1024 * 1024;
    unsigned intervalMs = 100;
};

// Two exclusively created files form a rotating tail, at most 8 MiB by default.
// Each retained part has its own complete header/generation. Every row is flushed
// so an interrupted run leaves valid complete JSON lines. No image is opened.
class Journal {
    FILE* files_[2] = {};
    std::wstring paths_[2];
    Options options_;
    unsigned current_ = 0;
    std::uint64_t used_ = 0, generation_ = 0, sequence_ = 0, observations_ = 0;
    bool failed_ = false, finished_ = false, firstLarge_ = false, firstHeader_ = false, firstProof_ = false;
    std::chrono::steady_clock::time_point start_, last_;
    modernraw::Progress lastProgress_;
    std::string header_;

    static std::ostringstream Stream() {
        std::ostringstream out; out.imbue(std::locale::classic()); return out;
    }
    void Fail() noexcept {
        failed_ = true;
        for (auto& file : files_) { if (file) std::fclose(file); file = nullptr; }
    }
    static FILE* OpenNew(const std::wstring& wanted, std::wstring& actual) {
        const std::wstring fitted = safeexport::detail::FitComponentName(wanted);
        const auto dot = fitted.find_last_of(L'.');
        for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
            std::wstring path = fitted;
            if (attempt) path.insert(dot == std::wstring::npos ? path.size() : dot,
                L".run" + std::to_wstring(attempt));
            int error = 0;
#ifdef _WIN32
            // Explicit sharing is required for collecting a live journal.
            // Secure CRT fopen sharing defaults can deny a concurrent reader.
            const auto native = safeexport::detail::NativePath(path);
            HANDLE handle = CreateFileW(native.c_str(), GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (handle == INVALID_HANDLE_VALUE) {
                const DWORD reason = GetLastError();
                error = reason == ERROR_FILE_EXISTS || reason == ERROR_ALREADY_EXISTS ? EEXIST : EACCES;
            } else {
                const int descriptor = _open_osfhandle(reinterpret_cast<std::intptr_t>(handle), _O_WRONLY | _O_BINARY);
                if (descriptor < 0) { CloseHandle(handle); return nullptr; }
                FILE* file = _fdopen(descriptor, "wb");
                if (!file) { _close(descriptor); return nullptr; }
                actual = path; return file;
            }
#else
            auto file = safeexport::detail::OpenNew(path, error);
            if (file) { actual = path; return file.release(); }
#endif
            if (error != EEXIST) return nullptr;
        }
        return nullptr;
    }
    bool Raw(const std::string& row) {
        if (std::fwrite(row.data(), 1, row.size(), files_[current_]) != row.size() ||
            std::fflush(files_[current_])) { Fail(); return false; }
        used_ += row.size(); return true;
    }
    bool Part(bool reset) {
        if (reset) {
            FILE* file = files_[current_];
            if (std::fflush(file) || std::fseek(file, 0, SEEK_SET)) { Fail(); return false; }
#ifdef _WIN32
            if (_chsize_s(_fileno(file), 0)) { Fail(); return false; }
#else
            if (ftruncate(fileno(file), 0)) { Fail(); return false; }
#endif
        }
        used_ = 0;
        auto row = Stream();
        row << "{\"event\":\"part\",\"generation\":" << generation_
            << ",\"next_sequence\":" << sequence_ + 1 << ",\"part\":" << current_ << "}\n";
        return Raw(header_) && Raw(row.str());
    }
    void Write(std::string row) {
        if (!files_[0] || failed_) return;
        row += '\n';
        if (row.size() + header_.size() + 256 > options_.partBytes) { Fail(); return; }
        if (used_ + row.size() > options_.partBytes) {
            current_ ^= 1u; ++generation_;
            if (!Part(true)) return;
        }
        Raw(row);
    }
    void Process(std::ostringstream& row) {
#ifdef _WIN32
        PROCESS_MEMORY_COUNTERS_EX memory = {};
        memory.cb = sizeof(memory);
        if (GetProcessMemoryInfo(GetCurrentProcess(),
            reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&memory), sizeof(memory))) {
            row << ",\"process_private_bytes\":" << memory.PrivateUsage
                << ",\"process_working_set\":" << memory.WorkingSetSize
                << ",\"process_peak_working_set\":" << memory.PeakWorkingSetSize;
        }
        FILETIME created = {}, ended = {}, kernel = {}, user = {};
        if (GetProcessTimes(GetCurrentProcess(), &created, &ended, &kernel, &user)) {
            const std::uint64_t k = (static_cast<std::uint64_t>(kernel.dwHighDateTime) << 32) | kernel.dwLowDateTime;
            const std::uint64_t u = (static_cast<std::uint64_t>(user.dwHighDateTime) << 32) | user.dwLowDateTime;
            row << ",\"process_kernel_us\":" << k / 10 << ",\"process_user_us\":" << u / 10;
        }
        if (GetThreadTimes(GetCurrentThread(), &created, &ended, &kernel, &user)) {
            const std::uint64_t k = (static_cast<std::uint64_t>(kernel.dwHighDateTime) << 32) | kernel.dwLowDateTime;
            const std::uint64_t u = (static_cast<std::uint64_t>(user.dwHighDateTime) << 32) | user.dwLowDateTime;
            row << ",\"worker_kernel_us\":" << k / 10 << ",\"worker_user_us\":" << u / 10;
        }
        IO_COUNTERS io = {};
        if (GetProcessIoCounters(GetCurrentProcess(), &io))
            row << ",\"process_read_bytes\":" << io.ReadTransferCount
                << ",\"process_write_bytes\":" << io.WriteTransferCount
                << ",\"process_read_operations\":" << io.ReadOperationCount
                << ",\"process_write_operations\":" << io.WriteOperationCount;
#else
        row << ",\"process_cpu_us\":" << static_cast<std::uint64_t>(
            static_cast<long double>(std::clock()) * 1000000 / CLOCKS_PER_SEC);
#endif
    }
    void Snapshot(const modernraw::Progress& p, const char* event) {
        auto row = Stream();
        const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - start_).count();
        row << "{\"event\":" << Quote(event) << ",\"seq\":" << ++sequence_
            << ",\"elapsed_ms\":" << elapsed << ",\"observations\":" << observations_
            << ",\"stage\":" << Quote(p.stage ? p.stage : "")
            << ",\"candidate_active\":" << p.candidateActive << ",\"legacy_pass\":" << p.legacySpan;
#define RAW_DIAG_FIELD(name, member) row << ",\"" name "\":" << p.member
        RAW_DIAG_FIELD("input_bytes", inputBytes); RAW_DIAG_FIELD("candidate_abs", candidateOffset);
        RAW_DIAG_FIELD("cursor_abs", absoluteOffset); RAW_DIAG_FIELD("ifd_abs", ifdOffset);
        row << ",\"ifd_rel\":" << (p.ifdOffset >= p.candidateOffset ? p.ifdOffset - p.candidateOffset : 0);
        RAW_DIAG_FIELD("source_remaining", sourceRemaining); RAW_DIAG_FIELD("reader_limit", readerLimit);
        RAW_DIAG_FIELD("first_ifd_rel", firstIfdRelative); RAW_DIAG_FIELD("tiff_magic", tiffMagic);
        RAW_DIAG_FIELD("little_endian", littleEndian); RAW_DIAG_FIELD("big_tiff", bigTiff);
        row << ",\"header_hex\":" << Quote(p.headerHex) << ",\"entry_hex\":" << Quote(p.entryHex);
        RAW_DIAG_FIELD("entry_abs", entryOffset); RAW_DIAG_FIELD("entry_index", entryIndex);
        RAW_DIAG_FIELD("entry_count", entryCount); RAW_DIAG_FIELD("tag", tag);
        RAW_DIAG_FIELD("value_type", valueType); RAW_DIAG_FIELD("value_unit", valueUnit);
        RAW_DIAG_FIELD("value_count", valueCount); RAW_DIAG_FIELD("value_offset_rel", valueOffsetRelative);
        RAW_DIAG_FIELD("value_bytes", valueBytes); RAW_DIAG_FIELD("value_inline", valueInline);
        RAW_DIAG_FIELD("array_index", arrayIndex); RAW_DIAG_FIELD("array_count", arrayCount);
        RAW_DIAG_FIELD("pending", pending); RAW_DIAG_FIELD("visited", visited);
        RAW_DIAG_FIELD("valid_ifds", validIfds); RAW_DIAG_FIELD("invalid_ifds", invalidIfds);
        RAW_DIAG_FIELD("arrays_invalid", arraysInvalid); RAW_DIAG_FIELD("arrays_repeated", arraysRepeated);
        RAW_DIAG_FIELD("pointers_read", pointersRead); RAW_DIAG_FIELD("pointers_zero", pointersZero); RAW_DIAG_FIELD("pointers_below_header", pointersBelowHeader);
        RAW_DIAG_FIELD("pointers_outside", pointersOutside); RAW_DIAG_FIELD("pointers_visited", pointersVisited);
        RAW_DIAG_FIELD("pointers_queued", pointersQueued); RAW_DIAG_FIELD("pointers_added", pointersAdded);
        RAW_DIAG_FIELD("far_probes", farProbes); RAW_DIAG_FIELD("far_valid", farValid);
        RAW_DIAG_FIELD("far_read_failures", farReadFailures);
        RAW_DIAG_FIELD("last_pointer_index", lastPointerIndex); RAW_DIAG_FIELD("last_pointer_value", lastPointerValue);
        RAW_DIAG_FIELD("last_pointer_action", lastPointerAction);
        row << ",\"first_pointers\":[";
        for (unsigned i = 0; i < p.firstPointerCount && i < 8; ++i) {
            if (i) row << ',';
            row << '[' << i << ',' << p.firstPointerValues[i] << ',' << p.firstPointerActions[i] << ']';
        }
        row << ']';
        RAW_DIAG_FIELD("span_lower_bound", exportSpanLowerBound); RAW_DIAG_FIELD("export_max", exportLimitBytes);
        RAW_DIAG_FIELD("export_limit_proven", exportLimitReached);
        RAW_DIAG_FIELD("source_read_calls", sourceReadCalls); RAW_DIAG_FIELD("source_read_bytes", sourceReadBytes);
        RAW_DIAG_FIELD("source_read_failures", sourceReadFailures); RAW_DIAG_FIELD("source_read_us", sourceReadUs);
        RAW_DIAG_FIELD("source_read_max_us", sourceReadMaxUs); RAW_DIAG_FIELD("last_read_abs", lastReadOffset);
        RAW_DIAG_FIELD("last_read_requested", lastReadBytes);
        RAW_DIAG_FIELD("scratch_read_bytes", scratchReadBytes); RAW_DIAG_FIELD("scratch_write_bytes", scratchWriteBytes);
        RAW_DIAG_FIELD("scratch_rehashes", scratchRehashes); RAW_DIAG_FIELD("scratch_slot", scratchSlot);
        RAW_DIAG_FIELD("scratch_done", scratchDone); RAW_DIAG_FIELD("scratch_total", scratchTotal);
        RAW_DIAG_FIELD("candidates_seen", candidatesSeen); RAW_DIAG_FIELD("exported_files", exportedFiles);
        RAW_DIAG_FIELD("exported_bytes", exportedBytes); RAW_DIAG_FIELD("rejected", rejectedCandidates);
        RAW_DIAG_FIELD("size_skipped", sizeSkipped); RAW_DIAG_FIELD("traversal_failures", traversalFailures);
#undef RAW_DIAG_FIELD
        row << ",\"stores\":[";
        for (unsigned i = 0; i < 4; ++i) {
            if (i) row << ',';
            row << "{\"slot\":" << i << ",\"read\":" << p.storeReadBytes[i]
                << ",\"write\":" << p.storeWriteBytes[i] << ",\"rehash\":" << p.storeRehashes[i] << '}';
        }
        row << ']'; Process(row); row << '}'; Write(row.str());
    }
public:
    Journal() = default;
    Journal(const Journal&) = delete;
    Journal& operator=(const Journal&) = delete;
    ~Journal() noexcept {
        for (auto file : files_) if (file) std::fclose(file);
    }
    bool Open(const std::wstring& desired, const Options& options) noexcept {
        if (files_[0] || failed_ || finished_) return false;
        try {
            options_ = options; start_ = std::chrono::steady_clock::now();
            if (options_.partBytes < 8192) { failed_ = true; return false; }
            files_[0] = OpenNew(desired, paths_[0]);
            if (!files_[0]) { Fail(); return false; }
            files_[1] = OpenNew(paths_[0] + L".tail.jsonl", paths_[1]);
            if (!files_[1]) { Fail(); return false; }
            auto h = Stream();
            h << "{\"event\":\"header\",\"format\":\"JPEGsnoop RAW diagnostics\",\"schema\":1,\"build\":" << Quote(options.build)
                << ",\"source\":" << Quote(options.source) << ",\"executable\":" << Quote(options.executable)
                << ",\"input_bytes\":" << options.inputBytes << ",\"min_bytes\":" << options.minimum
                << ",\"max_bytes\":" << options.maximum << ",\"repair\":" << options.repair
                << ",\"requested_workers\":" << options.workers << ",\"formats\":" << Quote(options.batchFormats)
                << ",\"indexed\":" << options.indexed << ",\"utc_unix_seconds\":" << std::time(nullptr)
                << ",\"compiled\":" << Quote(std::string(__DATE__) + " " + __TIME__)
                << ",\"part_limit_bytes\":" << options.partBytes << ",\"part_count\":2"
                << ",\"notes\":\"pointer actions:1=below-header,2=outside,3=visited,4=queued,5=added,6=size-proof; stores:0=pending,1=queued,2=visited,3=array-descriptors; pointer/IFD counters cover both passes of one candidate; source/scratch/process IO are logical operations, not physical NVMe traffic; process metrics include all workers; two rotating parts are a tail, not a complete history\"}\n";
            std::string header = h.str();
            header.resize(header.size() - 2);
            header += ",\"session\":\"" + std::to_string(start_.time_since_epoch().count()) + "\"";
#ifdef _WIN32
            header += ",\"pid\":" + std::to_string(GetCurrentProcessId()) +
                ",\"worker_tid\":" + std::to_string(GetCurrentThreadId());
#else
            header += ",\"pid\":" + std::to_string(getpid());
#endif
            header_ = header + "}\n";
            if (header_.size() + 256 >= options_.partBytes) { Fail(); return false; }
            current_ = 1; if (!Part(false)) return false;
            current_ = 0; return Part(false);
        } catch (...) { Fail(); return false; }
    }
    void Observe(const modernraw::Progress& progress) noexcept {
        if (!files_[0] || failed_) return;
        try {
            ++observations_; lastProgress_ = progress;
            const auto now = std::chrono::steady_clock::now();
            const bool firstLarge = !firstLarge_ && progress.arrayCount >= 500000;
            if (firstLarge) firstLarge_ = true;
            const bool firstHeader = !firstHeader_ && progress.headerHex[0];
            if (firstHeader) firstHeader_ = true;
            const bool firstProof = !firstProof_ && progress.exportLimitReached;
            if (firstProof) firstProof_ = true;
            if (!firstLarge && !firstHeader && !firstProof && last_.time_since_epoch().count() &&
                now - last_ < std::chrono::milliseconds(options_.intervalMs)) return;
            last_ = now; Snapshot(progress, "progress");
        } catch (...) { Fail(); }
    }
    void Finish(const modernraw::Statistics& stats) noexcept {
        if (!files_[0] || failed_ || finished_) return;
        try {
            finished_ = true;
            lastProgress_.candidatesSeen = stats.candidates;
            lastProgress_.exportedFiles = stats.complete + stats.partial;
            lastProgress_.exportedBytes = stats.exportedBytes;
            lastProgress_.rejectedCandidates = stats.rejected;
            lastProgress_.sizeSkipped = stats.skippedSize;
            lastProgress_.traversalFailures = stats.traversalFailures;
            Snapshot(lastProgress_, "carve-end");
            auto row = Stream(); row << "{\"event\":\"result\",\"seq\":" << ++sequence_
                << ",\"error\":" << Quote(stats.error) << '}'; Write(row.str());
        } catch (...) { Fail(); }
    }
    void Repair(const modernraw::Recovered& image, bool begin) noexcept {
        if (!files_[0] || failed_) return;
        try {
            const auto& info = image.inspection;
            auto row = Stream();
            row << "{\"event\":" << Quote(begin ? "repair-start" : "repair-end")
                << ",\"seq\":" << ++sequence_ << ",\"elapsed_ms\":"
                << std::chrono::duration_cast<std::chrono::milliseconds>(
                    std::chrono::steady_clock::now() - start_).count()
                << ",\"candidate_abs\":" << info.sourceOffset << ",\"bytes\":" << info.bytes
                << ",\"format\":" << Quote(info.format) << ",\"width\":" << info.width
                << ",\"height\":" << info.height;
            Process(row); row << '}'; Write(row.str());
        } catch (...) { Fail(); }
    }
    void StageEnd() noexcept {
        if (!files_[0] || failed_) return;
        try {
            auto row = Stream(); row << "{\"event\":\"raw-stage-end\",\"seq\":" << ++sequence_;
            Process(row); row << '}'; Write(row.str());
        } catch (...) { Fail(); }
    }
    bool Available() const noexcept { return files_[0] && !failed_; }
    bool Failed() const noexcept { return failed_; }
    const std::wstring& Path(unsigned part) const { return paths_[part ? 1 : 0]; }
};

} // namespace rawdiagnostic
