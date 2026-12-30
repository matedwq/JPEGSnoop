// Native batch supervisor contract. GPL-2.0-or-later.
#pragma once
#include "Configuration.h"
#include "ImageValidation.h"
#include "../RepairVerification.h"
#include "../native_forensic/SignatureDatabase.h"
#include "../VideoRecovery.h"
#include <atomic>
#include <cstdint>
#include <string>

namespace jpegsnoop::app {
struct BatchRequest {
    std::wstring inputDirectory, logDirectory, extractDirectory;
    std::wstring formats = L"*";
    bool recurse = true;
    unsigned workers = 1;
    std::uint64_t minExportBytes = 2048;
    std::uint64_t maxExportBytes = 200ULL * 1024 * 1024;
    std::uint64_t videoMinBytes = modernvideo::DefaultMinimum;
    std::uint64_t videoMaxBytes = modernvideo::DefaultMaximum;
    bool autoRepair = false;
    bool repairExisting = false;
};

struct BatchProgress {
    unsigned current = 0, total = 0;
    std::wstring filename, activeStage;
    bool finishedFile = false, diagnostic = false;
};

// Called synchronously from processing threads. The frontend copies/post its
// own notice and never touches windows from here. The callback must not throw;
// it may be called concurrently, and no view/reference escapes its call.
// Optional synchronous diagnostics at actual verifier/repair return boundaries.
// Native evidence is borrowed only for service calls; null means no service
// was called. Backend is the original verifier's own token where available,
// not an inferred DLL or a complete internal decoder call trace.
enum class ValidationCallPhase { primary, repair_outcome };
struct ValidationCall {
    ValidationCallPhase phase;
    ValidationRoute route;
    VerifierPath verifier;
    std::wstring_view path;
    std::string_view status, backend;
    const NativeValidation* native = nullptr;
};
struct BatchObserver {
    void* context = nullptr;
    void (*progress)(void*, const BatchProgress&) noexcept = nullptr;
    void (*validation)(void*, std::wstring_view, const NativeValidation&) noexcept = nullptr;
    void (*validationCall)(void*, const ValidationCall&) noexcept = nullptr;
    modernrepair::Observer repairVerification{};
    void (*jpegCandidate)(void*, const modernjpeg::RepairResult&) noexcept = nullptr;
};

enum class BatchCompletion { completed, stopped, failed, invalid_request, platform_unavailable };
struct BatchResult {
    BatchCompletion completion = BatchCompletion::invalid_request;
    unsigned inputFiles = 0, completedFiles = 0, errors = 0, startedWorkers = 0;
    std::wstring error;
    ValidationStatistics validation;
    bool Succeeded() const noexcept { return completion == BatchCompletion::completed; }
};

// Synchronous owner: this caller is one of at most 128 processing workers.
// Stop retains completed outputs/reports and waits for the active unchanged
// stage before joining. The owning UI may call this on one background thread.
// Configuration is copied before workers start. The supplied signature table
// remains immutable until this call returns. Windows is the product platform;
// portable compilation validates boundaries but is not Windows decoder proof.
BatchResult RunBatch(const BatchRequest& request, const Configuration& configuration,
                     const forensic::SignatureDatabase& signatures,
                     const std::atomic<bool>* stopRequested = nullptr,
                     BatchObserver observer = {});
} // namespace jpegsnoop::app
