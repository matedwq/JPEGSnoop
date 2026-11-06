// Independent ISO BMFF HEIC/HEIF/AVIF forensic extraction.
// JPEGsnoop Modern 1.8.6.4.6.5; GPL-2.0-or-later.
#pragma once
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
    std::uint64_t maxExportBytes = 0, std::uint64_t minExportBytes = 0);

// WIC is tried first. If not usable, a bundled libheif codec is tried.
// backend receives "WIC", "LIBHEIF" or "NONE" for report diagnostics.
std::string VerifyImage(const std::wstring& path, std::string* backend = nullptr);

// Repair an invalid or open-ended last mdat size in a separate copy.
// An underestimated size requires an explicit iloc extent beyond the box;
// revalidate the reconstructed container and optionally decode with WIC.
bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
    RepairResult& result, std::uint64_t maxExportBytes = 0,
    std::uint64_t minExportBytes = 0);

} // namespace modernheif
