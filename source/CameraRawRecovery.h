// JPEGsnoop Modern 1.8.6.4.6.3 - independent camera RAW forensic carver.
// GPL-2.0-or-later; JPEG/PNG/WebP/TIFF/DNG decoder sources are unchanged.
#pragma once
#include "RepairVerification.h"
#include "UnifiedSignatureScanner.h"

#include <cstdint>
#include <string>
#include <vector>

namespace modernraw {

struct Inspection {
    std::string format;
    std::string verdict;
    std::string detail;
    bool complete = false;
    // No output is complete when this is true: bytes is only a proven lower
    // bound above the configured maximum, not a fully traversed stream length.
    bool exportLimitReached = false;
    bool exportRangeFallback = false;
    bool damaged = false;
    bool invalidNextIfd = false;
    bool invalidRafLength = false;
    bool hasRawData = false;
    unsigned width = 0;
    unsigned height = 0;
    unsigned ifds = 0;
    unsigned segments = 0;
    std::uint64_t bytes = 0;
    std::uint64_t sourceOffset = 0;
    std::uint64_t brokenNextPointerOffset = 0;
    unsigned brokenNextPointerBytes = 0;
    std::uint64_t rafCorrectedLength = 0;
};

struct Recovered {
    std::wstring path;
    Inspection inspection;
};

struct Statistics {
    std::uint64_t inputBytes = 0;
    std::uint64_t candidates = 0;
    std::uint64_t rejected = 0;
    std::uint64_t skippedSize = 0;
    std::uint64_t complete = 0;
    std::uint64_t partial = 0;
    std::uint64_t exportedBytes = 0;
    // Nonzero means some candidates failed storage/traversal. Later candidates
    // are still processed, but CarveFile reports failure instead of success.
    std::uint64_t traversalFailures = 0;
    std::wstring reportPath;
    std::string error;
};

struct RepairResult {
    std::string status = "NO_CHANGE";
    std::string method;
    std::string detail;
    std::wstring outputPath;
};

// Optional, fixed-size diagnostic snapshot. Offsets are absolute source
// positions; entry/array indices count work processed in the current IFD.
// Notifications are synchronous and must return promptly. Observer exceptions
// are ignored and cannot cancel recovery or change recovered bytes.
struct Progress {
    const char* stage = "scan";
    std::uint64_t inputBytes = 0;
    std::uint64_t candidateOffset = 0;
    std::uint64_t absoluteOffset = 0;
    std::uint64_t ifdOffset = 0;
    std::uint64_t entryIndex = 0, entryCount = 0;
    std::uint64_t arrayIndex = 0, arrayCount = 0;
    std::uint64_t visited = 0, pending = 0;
    std::uint64_t scratchReadBytes = 0, scratchWriteBytes = 0;
    std::uint64_t scratchRehashes = 0;
    std::uint64_t scratchDone = 0, scratchTotal = 0;
    bool candidateActive = false;
    bool legacySpan = false;
    bool exportLimitReached = false;
    std::uint64_t exportLimitBytes = 0, exportSpanLowerBound = 0;
};

using ProgressCallback = void (*)(const Progress&, void* context);

// Extract selected types from any source byte stream using 64-bit offsets.
// outputPrefix is <extraction-root>\\<source-number>_<source-name>.
// The module creates no directories; the batch caller prepares format folders.
// Traversal state spills to exact temporary storage when its RAM cache fills.
// A candidate storage failure does not stop later candidates; traversalFailures
// and error report it, and the final return value is false even if files survive.
bool CarveFile(const std::wstring& input, const std::wstring& outputPrefix,
    const std::wstring& reportFile, const std::vector<std::string>& selectedFormats,
    bool deepCheck, Statistics& stats, std::vector<Recovered>* exported,
    const modernscan::Index* signatures = nullptr,
    std::uint64_t maxExportBytes = 0, std::uint64_t minExportBytes = 0,
    ProgressCallback progress = nullptr, void* progressContext = nullptr);

// Report camera structure and available preview evidence separately.
// CODEC_UNAVAILABLE is distinct from an invalid file.
std::string VerifyImage(const std::wstring& path, unsigned width, unsigned height);

// Repair a proven dangling TIFF NextIFD pointer or truncated RAF raw-data
// length in a separate, revalidated copy. Never synthesize missing pixels.
bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
    RepairResult& result, std::uint64_t maxExportBytes = 0,
    std::uint64_t minExportBytes = 0,
    modernrepair::Observer verification = {});

} // namespace modernraw
