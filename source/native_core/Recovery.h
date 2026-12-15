// JPEGsnoop native recovery orchestration foundation. GPL-2.0-or-later.
#pragma once

#include "ReadOnlyInput.h"

#include <atomic>
#include <cstdint>
#include <optional>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>

namespace jpegsnoop::core {

enum class Format : std::uint32_t {
    jpeg = 1, png = 2, apng = 4, tiff = 8, dng = 16
};
constexpr std::uint32_t AllFormats = 31;
constexpr std::uint32_t Select(Format format) noexcept {
    return static_cast<std::uint32_t>(format);
}

struct RecoveryOptions {
    std::uint32_t formats = AllFormats;
    std::uint64_t minimumBytes = 2048;
    std::uint64_t maximumBytes = 200ULL * 1024 * 1024;
    bool sharedSignatureIndex = true;
    // Existing PNG/TIFF WIC checks only. This does not promise JPEG pixel
    // validation or all APNG frames, and does not implement a new codec.
    bool deepCheck = false;
};

struct ExportPlan {
    std::wstring directory;
    // A filename stem, never a relative or absolute path. Production carvers
    // retain their original export/report naming and exclusive publication.
    std::wstring stem;
};

enum class Stage { input, signatures, jpeg, png, tiff, finished };
enum class EventKind { started, completed, warning, stopped };
enum class Completion { completed, cancelled, invalid_request, input_error,
                        output_error, recovery_error, worker_busy };
enum class Structure { not_reported, complete, partial };

struct ExportRecord {
    Format format = Format::jpeg;
    std::wstring path;
    std::uint64_t bytes = 0;
    // Some unchanged APIs do not return source offsets. Leave those unknown;
    // never infer offsets or structural completion from a generated filename.
    std::optional<ByteRange> sourceRange;
    Structure structure = Structure::not_reported;
};

struct StageResult {
    Stage stage = Stage::input;
    bool succeeded = false;
    std::uint64_t candidates = 0;
    std::uint64_t complete = 0;
    std::uint64_t partial = 0;
    std::uint64_t skippedSize = 0;
    std::wstring reportPath;
    std::wstring diagnostic;
};

struct LogEvent {
    EventKind kind = EventKind::started;
    Stage stage = Stage::input;
    std::uint64_t inputBytes = 0;
    std::uint64_t exports = 0;
    std::wstring_view detail;
};

// Observers are synchronous, nonthrowing and informational. Records/views are
// valid for that callback only. Concurrent callers must synchronize shared
// observer state. Cancellation uses stop_token, not an exception from a sink.
struct Observer {
    void* context = nullptr;
    void (*log)(void*, const LogEvent&) noexcept = nullptr;
    void (*exported)(void*, const ExportRecord&) noexcept = nullptr;
};

namespace detail { struct WorkerLease; }

// Admission budget, not a second thread pool. RunFile executes synchronously
// on its caller and occupies one slot, including that caller. No hidden child
// workers or GUI globals. Oversubscription reports worker_busy without waiting.
class WorkerBudget final {
public:
    explicit WorkerBudget(unsigned maximum = 1) noexcept : maximum_(maximum) {}
    bool Valid() const noexcept { return maximum_ >= 1 && maximum_ <= 128; }
    unsigned Maximum() const noexcept { return maximum_; }
    unsigned Active() const noexcept { return active_.load(); }
    unsigned Peak() const noexcept { return peak_.load(); }
    WorkerBudget(const WorkerBudget&) = delete;
    WorkerBudget& operator=(const WorkerBudget&) = delete;
private:
    friend struct detail::WorkerLease;
    bool Acquire() noexcept;
    void Release() noexcept { active_.fetch_sub(1); }
    const unsigned maximum_;
    std::atomic<unsigned> active_{0};
    std::atomic<unsigned> peak_{0};
};

struct RecoveryResult {
    Completion completion = Completion::invalid_request;
    IoError inputError = IoError::none;
    std::uint64_t inputBytes = 0;
    std::wstring diagnostic;
    std::vector<StageResult> stages;
    std::vector<ExportRecord> exports;
};

// A bounded P3.1 foundation, not the old/new JPEG Batch replacement. Runs
// unchanged modern JPEG, PNG/APNG and TIFF/DNG sources. Stop is observed before
// filesystem effects and between scanner/carver calls; those existing calls
// do not expose interruption. Completed exports/reports survive cancellation.
// Allocation exceptions propagate; the worker lease still releases its slot.
RecoveryResult RunFile(const InputFile& input, const RecoveryOptions& options,
                       const ExportPlan& destination, WorkerBudget& workers,
                       std::stop_token stop = {}, Observer observer = {});

const char* Name(Completion value) noexcept;
const char* Name(Stage value) noexcept;
const char* Name(Format value) noexcept;

} // namespace jpegsnoop::core
