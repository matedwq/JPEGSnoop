// Independent JPEG XL, JPEG 2000, GIF, BMP and Photoshop recovery.
// JPEGsnoop Modern 1.8.6.4.6.6, GPL-2.0-or-later.
#pragma once
#include "RepairVerification.h"
#include "UnifiedSignatureScanner.h"

#include <cstdint>
#include <cstdio>
#include <functional>
#include <string>
#include <vector>

namespace safeexport { class ExactContentIndex; }

namespace jpegsnoop::app::admission { class RasterMemo; }

namespace modernextra {

struct Inspection {
    std::string format;
    std::string verdict;
    std::string detail;
    std::uint64_t sourceOffset = 0;
    std::uint64_t bytes = 0;
    std::uint64_t patchAt = 0;
    std::uint64_t patchValue = 0;
    unsigned patchBytes = 0;
    unsigned boxes = 0;
    bool complete = false;
    bool repairable = false;
    bool appendGifTrailer = false;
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
    std::uint64_t duplicates = 0;
    std::wstring reportPath;
    std::string error;
};

struct RepairResult {
    std::string status = "NO_CHANGE";
    std::string method;
    std::string detail;
    std::wstring outputPath;
};

using ResourceVisitor = std::function<bool(std::FILE*,std::uint64_t,std::uint64_t)>;

bool CarveFile(const std::wstring& input, const std::wstring& outputPrefix,
    const std::wstring& reportFile, const std::vector<std::string>& formats,
    Statistics& stats, std::vector<Recovered>* exported,
    const modernscan::Index* signatures = nullptr,
    std::uint64_t maxExportBytes = 0, std::uint64_t minExportBytes = 0,
    safeexport::ExactContentIndex* exactIndex = nullptr,
    const ResourceVisitor& resource = {});

// Identify the actual family and validate the recovered image.
std::string VerifyImage(const std::wstring& path,
    jpegsnoop::app::admission::RasterMemo* repeated = nullptr);

// Only changes an unambiguous BMP size header or appends a missing GIF trailer.
// The original is always kept, and the copy must pass a structural recheck.
bool AttemptRepair(const Recovered& input, const std::wstring& outputPrefix,
    RepairResult& result, std::uint64_t maxExportBytes = 0,
    std::uint64_t minExportBytes = 0,
    modernrepair::Observer verification = {},
    modernrepair::Destination destination = nullptr);

} // namespace modernextra
