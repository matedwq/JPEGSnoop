// JPEGsnoop native recovery orchestration foundation. GPL-2.0-or-later.
#include "Recovery.h"
#include "../JpegCarver.h"
#include "../PngRecovery.h"
#include "../TiffDngRecovery.h"
#include "../UnifiedSignatureScanner.h"
#include "../SafeExport.h"

#include <filesystem>
#include <system_error>
#include <utility>

namespace jpegsnoop::core {
namespace detail {
struct WorkerLease final {
    WorkerBudget& budget;
    bool acquired;
    explicit WorkerLease(WorkerBudget& value) noexcept
        : budget(value), acquired(value.Acquire()) {}
    ~WorkerLease() noexcept { if (acquired) budget.Release(); }
    WorkerLease(const WorkerLease&) = delete;
    WorkerLease& operator=(const WorkerLease&) = delete;
};
} // namespace detail

bool WorkerBudget::Acquire() noexcept {
    if (!Valid()) return false;
    unsigned observed = active_.load();
    while (observed < maximum_) {
        if (active_.compare_exchange_weak(observed, observed + 1)) {
            const unsigned now = observed + 1;
            unsigned previousPeak = peak_.load();
            while (previousPeak < now &&
                   !peak_.compare_exchange_weak(previousPeak, now)) {}
            return true;
        }
    }
    return false;
}

namespace {
namespace fs = std::filesystem;

std::wstring Widen(const std::string& text) {
    return {text.begin(), text.end()};
}

fs::path FilePath(const std::wstring& text) {
#ifdef _WIN32
    return fs::path(text);
#else
    // Production portable carvers use byte-widened POSIX paths too. Native
    // Windows uses real UTF-16 end to end, including the standalone wmain CLI.
    return fs::path(std::string(text.begin(), text.end()));
#endif
}

std::wstring NativePath(const fs::path& path) {
#ifdef _WIN32
    return safeexport::detail::NativePath(path.wstring());
#else
    return Widen(path.string());
#endif
}

bool ValidText(const std::wstring& text) noexcept {
    return !text.empty() && text.find(L'\0') == std::wstring::npos;
}

bool ValidStem(const std::wstring& stem) noexcept {
    if (!ValidText(stem) || stem == L"." || stem == L".." ||
        stem.back() == L'.' || stem.back() == L' ') return false;
    for (const wchar_t value : stem) {
        if (static_cast<std::uint32_t>(value) < 32) return false;
        if (std::wstring_view(L"<>:\"/\\|?*").find(value) != std::wstring_view::npos)
            return false;
    }
    return true;
}

bool Wants(const RecoveryOptions& options, Format format) noexcept {
    return (options.formats & Select(format)) != 0;
}

void Notify(const Observer& observer, EventKind kind, Stage stage,
            const RecoveryResult& result, std::wstring_view detail = {}) noexcept {
    if (observer.log) observer.log(observer.context,
        LogEvent{kind, stage, result.inputBytes,
                 static_cast<std::uint64_t>(result.exports.size()), detail});
}

bool StopRequested(std::stop_token stop, const Observer& observer,
                   Stage stage, RecoveryResult& result) noexcept {
    if (!stop.stop_requested()) return false;
    result.completion = Completion::cancelled;
    Notify(observer, EventKind::stopped, stage, result);
    return true;
}

bool EnsureDirectory(const fs::path& directory, std::wstring& error) {
    std::error_code code;
    fs::create_directories(directory, code);
    if (!code && fs::is_directory(directory, code) && !code) return true;
    error = L"Cannot prepare export directory: " + NativePath(directory);
    return false;
}

bool AddExport(RecoveryResult& result, const Observer& observer,
               ExportRecord record) {
    ReadOnlyInput exported;
    IoError error = IoError::none;
    if (!exported.Open({record.path, {}}, error)) {
        result.diagnostic = L"Cannot reopen a committed export: " + record.path;
        return false;
    }
    const std::uint64_t actual = exported.Size();
    if ((record.bytes != 0 && record.bytes != actual) ||
        (record.sourceRange && (!record.sourceRange->Fits(result.inputBytes) ||
                              record.sourceRange->bytes != actual))) {
        result.diagnostic = L"Export range does not match its committed bytes: " + record.path;
        return false;
    }
    record.bytes = actual;
    result.exports.push_back(std::move(record));
    if (observer.exported) observer.exported(observer.context, result.exports.back());
    return true;
}
} // namespace

RecoveryResult RunFile(const InputFile& input, const RecoveryOptions& options,
                       const ExportPlan& destination, WorkerBudget& workers,
                       std::stop_token stop, Observer observer) {
    RecoveryResult result;
    if (!workers.Valid() || options.formats == 0 ||
        (options.formats & ~AllFormats) != 0 ||
        (options.maximumBytes != 0 && options.minimumBytes > options.maximumBytes) ||
        !ValidText(input.path) || !ValidText(destination.directory) ||
        !ValidStem(destination.stem)) {
        result.diagnostic = L"Invalid input, selection, export bounds, destination or worker budget";
        return result;
    }
    if (StopRequested(stop, observer, Stage::input, result)) return result;
    detail::WorkerLease lease(workers);
    if (!lease.acquired) { result.completion = Completion::worker_busy; return result; }

    ReadOnlyInput source;
    if (!source.Open(input, result.inputError)) {
        result.completion = Completion::input_error;
        result.diagnostic = L"Cannot open the expected read-only input";
        Notify(observer, EventKind::warning, Stage::input, result, result.diagnostic);
        return result;
    }
    result.inputBytes = source.Size();
    Notify(observer, EventKind::started, Stage::input, result);
    if (StopRequested(stop, observer, Stage::input, result)) return result;

    std::error_code absoluteError;
    const fs::path absolute = fs::absolute(FilePath(destination.directory), absoluteError);
    if (absoluteError) {
        result.completion = Completion::output_error;
        result.diagnostic = L"Cannot resolve export directory";
        return result;
    }
    // Normalize long Windows paths before passing them to unchanged carvers,
    // which reopen the supplied strings rather than this reader's handle.
    const fs::path root = FilePath(NativePath(absolute));
    const fs::path reports = root / "reports";
    const fs::path leaf = FilePath(destination.stem);
    const auto prefix = [&](const char* directory) { return NativePath(root / directory / leaf); };
    const auto report = [&](const char* family) {
        return NativePath(reports / FilePath(destination.stem + L"." + Widen(family) + L".txt"));
    };

    modernscan::Index index;
    const modernscan::Index* signatures = nullptr;
    if (options.sharedSignatureIndex) {
        Notify(observer, EventKind::started, Stage::signatures, result);
        if (StopRequested(stop, observer, Stage::signatures, result)) return result;
        modernscan::Statistics stats;
        StageResult scan;
        scan.stage = Stage::signatures;
        scan.succeeded = modernscan::ScanFile(source.Path(), index, stats);
        scan.diagnostic = Widen(stats.error);
        // The optional index is an optimization. A read error is visible;
        // exhaustive carvers remain eligible, as in their existing APIs.
        if (scan.succeeded && index.inputBytes == result.inputBytes) signatures = &index;
        else {
            scan.succeeded = false;
            if (scan.diagnostic.empty()) scan.diagnostic = L"Input size changed while indexing";
            Notify(observer, EventKind::warning, Stage::signatures, result, scan.diagnostic);
        }
        result.stages.push_back(std::move(scan));
        Notify(observer, EventKind::completed, Stage::signatures, result);
        if (StopRequested(stop, observer, Stage::signatures, result)) return result;
    }

    if (!EnsureDirectory(reports, result.diagnostic)) {
        result.completion = Completion::output_error;
        Notify(observer, EventKind::warning, Stage::input, result, result.diagnostic);
        return result;
    }
    bool failed = false;
    const auto begin = [&](Stage stage, const char* directory) {
        Notify(observer, EventKind::started, stage, result);
        if (StopRequested(stop, observer, stage, result)) return false;
        if (!EnsureDirectory(root / directory, result.diagnostic)) {
            result.completion = Completion::output_error;
            return false;
        }
        return true;
    };
    const auto finish = [&](StageResult stage) {
        if (!stage.succeeded) {
            failed = true;
            Notify(observer, EventKind::warning, stage.stage, result, stage.diagnostic);
        } else if (!stage.diagnostic.empty()) {
            Notify(observer, EventKind::warning, stage.stage, result, stage.diagnostic);
        }
        const Stage id = stage.stage;
        result.stages.push_back(std::move(stage));
        Notify(observer, EventKind::completed, id, result);
        return !StopRequested(stop, observer, id, result);
    };

    if (Wants(options, Format::jpeg)) {
        if (!begin(Stage::jpeg, "JPG")) return result;
        modernjpeg::Statistics stats;
        std::vector<std::wstring> paths;
        StageResult stage;
        stage.stage = Stage::jpeg;
        stage.succeeded = modernjpeg::RecoverFile(source.Path(), prefix("JPG"), report("jpeg"),
            stats, &paths, signatures, options.maximumBytes, options.minimumBytes);
        stage.candidates = stats.candidates;
        stage.complete = stats.recovered;
        stage.partial = stats.incomplete;
        stage.skippedSize = stats.skippedSize + stats.boundedSkippedSize;
        stage.reportPath = std::move(stats.reportPath);
        stage.diagnostic = stats.error;
        if (!stats.reportError.empty()) {
            if (!stage.diagnostic.empty()) stage.diagnostic += L"; ";
            stage.diagnostic += stats.reportError;
        }
        for (auto& path : paths) {
            ExportRecord entry;
            entry.format = Format::jpeg;
            entry.path = std::move(path);
            if (!AddExport(result, observer, std::move(entry))) stage.succeeded = false;
        }
        if (!finish(std::move(stage))) return result;
    }
    if (Wants(options, Format::png) || Wants(options, Format::apng)) {
        if (!begin(Stage::png, "PNG")) return result;
        modernpng::Statistics stats;
        std::vector<modernpng::Recovered> recovered;
        StageResult stage;
        stage.stage = Stage::png;
        stage.succeeded = modernpng::CarveFile(source.Path(), prefix("PNG"), report("png"),
            Wants(options, Format::png), Wants(options, Format::apng), options.deepCheck,
            stats, &recovered, signatures, options.maximumBytes, options.minimumBytes);
        stage.candidates = stats.candidates;
        stage.complete = stats.recovered;
        stage.partial = stats.partial;
        stage.skippedSize = stats.skippedSize;
        stage.reportPath = std::move(stats.reportPath);
        stage.diagnostic = Widen(stats.error);
        for (auto& item : recovered) {
            ExportRecord entry;
            entry.format = item.inspection.animated ? Format::apng : Format::png;
            entry.path = std::move(item.path);
            entry.bytes = item.inspection.bytes;
            entry.structure = item.inspection.complete ? Structure::complete : Structure::partial;
            if (!AddExport(result, observer, std::move(entry))) stage.succeeded = false;
        }
        if (!finish(std::move(stage))) return result;
    }
    if (Wants(options, Format::tiff) || Wants(options, Format::dng)) {
        if (!begin(Stage::tiff, "TIFF")) return result;
        if (!EnsureDirectory(root / "DNG", result.diagnostic)) {
            result.completion = Completion::output_error;
            return result;
        }
        moderntiff::Statistics stats;
        std::vector<moderntiff::Recovered> recovered;
        StageResult stage;
        stage.stage = Stage::tiff;
        stage.succeeded = moderntiff::CarveFile(source.Path(), prefix("TIFF"), prefix("DNG"),
            report("tiff"), Wants(options, Format::tiff), Wants(options, Format::dng),
            options.deepCheck, stats, &recovered, signatures,
            options.maximumBytes, options.minimumBytes);
        stage.candidates = stats.candidates;
        stage.complete = stats.recovered;
        stage.partial = stats.partial;
        stage.skippedSize = stats.skippedSize;
        stage.reportPath = std::move(stats.reportPath);
        stage.diagnostic = Widen(stats.error);
        for (auto& item : recovered) {
            ExportRecord entry;
            entry.format = item.inspection.dng ? Format::dng : Format::tiff;
            entry.path = std::move(item.path);
            entry.sourceRange = ByteRange{item.inspection.sourceOffset, item.inspection.bytes};
            entry.structure = item.inspection.complete ? Structure::complete : Structure::partial;
            if (!AddExport(result, observer, std::move(entry))) stage.succeeded = false;
        }
        if (!finish(std::move(stage))) return result;
    }
    result.completion = failed ? Completion::recovery_error : Completion::completed;
    Notify(observer, EventKind::completed, Stage::finished, result);
    return result;
}

const char* Name(Completion value) noexcept {
    switch (value) {
    case Completion::completed: return "completed";
    case Completion::cancelled: return "cancelled";
    case Completion::invalid_request: return "invalid_request";
    case Completion::input_error: return "input_error";
    case Completion::output_error: return "output_error";
    case Completion::recovery_error: return "recovery_error";
    case Completion::worker_busy: return "worker_busy";
    }
    return "unknown";
}
const char* Name(Stage value) noexcept {
    switch (value) {
    case Stage::input: return "input";
    case Stage::signatures: return "signatures";
    case Stage::jpeg: return "jpeg";
    case Stage::png: return "png";
    case Stage::tiff: return "tiff";
    case Stage::finished: return "finished";
    }
    return "unknown";
}
const char* Name(Format value) noexcept {
    switch (value) {
    case Format::jpeg: return "jpeg";
    case Format::png: return "png";
    case Format::apng: return "apng";
    case Format::tiff: return "tiff";
    case Format::dng: return "dng";
    }
    return "unknown";
}

} // namespace jpegsnoop::core
