// Independent ISO BMFF HEIC/HEIF/AVIF forensic extraction.
// JPEGsnoop Modern 1.8.6.4.6.5; GPL-2.0-or-later.
#pragma once
#include "RepairVerification.h"
#include "UnifiedSignatureScanner.h"

#include <cstdint>
#include <string>
#include <vector>

namespace modernheif {

struct Inspection {
    std::string format;
    std::string majorBrand;
    std::string verdict;
    std::string detail;
    bool complete = false;
    bool exportRangeFallback = false;
    bool exportLimitReached = false; // bytes is a proven lower bound when set.
    bool damaged = false;
    bool hasImageData = false;
    bool brokenLastBoxSize = false;
    bool shortLastMdatSize = false;
    bool openEndedMdat = false;
    unsigned boxes = 0;
    unsigned metaBoxes = 0;
    unsigned itemExtents = 0;
    std::uint64_t bytes = 0;
    std::uint64_t sourceOffset = 0;
    std::uint64_t brokenSizeOffset = 0;
    unsigned brokenSizeBytes = 0;
    // Only for an open-ended last mdat: item references give a conservative
    // end of media without changing the size of the ORIGINAL extracted copy.
    std::uint64_t repairTargetEnd = 0;
    // Highest absolute item extent referenced by iloc. These are hints,
    // never trusted as arbitrary allocation or buffer sizes.
    std::uint64_t highestExtentStart = 0;
    std::uint64_t highestExtentEnd = 0;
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
    std::wstring reportPath;
    std::string error;
};

// Fixed-size, optional screen/test observations; never traversal limits.
struct Progress {
    const char* stage = "heif-scan";
    std::uint64_t inputBytes = 0, candidateOffset = 0, absoluteOffset = 0;
    std::uint64_t sourceRemaining = 0, readerLimit = 0;
    bool candidateActive = false, legacySpan = false, exportLimitReached = false;
    std::uint64_t exportLimitBytes = 0, exportSpanLowerBound = 0;
    std::uint64_t sourceReadCalls = 0, sourceReadBytes = 0, sourceReadFailures = 0;
    std::uint64_t sourceReadUs = 0, sourceReadMaxUs = 0, lastReadOffset = 0, lastReadBytes = 0;
    std::uint64_t candidatesSeen = 0, exportedFiles = 0, exportedBytes = 0;
    std::uint64_t rejectedCandidates = 0, sizeSkipped = 0;
    char boxType[5] = {};
    std::uint64_t boxRelative = 0, boxBytes = 0, boxIndex = 0;
    std::uint64_t brandsRead = 0, brandCount = 0, metaPass = 0;
    std::uint64_t ilocRelative = 0, ilocBytes = 0, itemIndex = 0, itemCount = 0;
    std::uint64_t extentIndex = 0, extentCount = 0, extentOffset = 0, extentBytes = 0;
    unsigned ilocVersion = 0, offsetWidth = 0, lengthWidth = 0, baseWidth = 0, indexWidth = 0;
    std::uint64_t zeroWidthExtents = 0, optionalReadFailures = 0;
    std::uint64_t arrayIndex = 0, arrayCount = 0;
};
using ProgressCallback = void (*)(const Progress&, void*);

struct RepairResult {
    std::string status = "NO_CHANGE";
    std::string method;
    std::string detail;
    std::wstring outputPath;
};

bool CarveFile(const std::wstring& input, const std::wstring& outputPrefix,
    const std::wstring& reportFile, const std::vector<std::string>& formats,
    bool deepCheck, Statistics& stats, std::vector<Recovered>* exported,
    const modernscan::Index* signatures = nullptr,
    std::uint64_t maxExportBytes = 0, std::uint64_t minExportBytes = 0,
    ProgressCallback progress = nullptr, void* progressContext = nullptr);

// WIC is tried first. If not usable, a bundled libheif codec is tried.
// backend receives "WIC", "LIBHEIF" or "NONE" for report diagnostics.
std::string VerifyImage(const std::wstring& path, std::string* backend = nullptr);

// Repair an invalid or open-ended last mdat size in a separate copy.
// An underestimated size requires an explicit iloc extent beyond the box;
// revalidate the reconstructed container and optionally decode with WIC.
bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
    RepairResult& result, std::uint64_t maxExportBytes = 0,
    std::uint64_t minExportBytes = 0,
    modernrepair::Observer verification = {});

} // namespace modernheif
