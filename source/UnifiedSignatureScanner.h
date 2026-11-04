// JPEGsnoop Modern 1.8.6.4.7.2 - shared, conservative forensic signatures.
// The index skips provably empty scan windows. Actual format validation is
// still performed by each unchanged parser; legacy JPEG always runs.
// GPL-2.0-or-later.
#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace modernscan {

enum class Family : unsigned {
    Jpeg, Png, Webp, Tiff, Raw, Heif, Extra, Count
};

constexpr unsigned kFamilies = static_cast<unsigned>(Family::Count);

struct Index {
    std::uint64_t inputBytes = 0;
    std::array<std::vector<std::uint64_t>, kFamilies> offsets;
    std::array<bool, kFamilies> saturated = {};
    std::array<std::uint64_t, kFamilies> occupiedBlocks = {};

    // If a family exceeds the index cap, its own old scanner is used over
    // every block. False negatives are never permitted for performance.
    bool MayContain(Family family, std::uint64_t start,
        std::uint64_t end) const {
        const unsigned f = static_cast<unsigned>(family);
        if (saturated[f]) return true;
        const auto& hits = offsets[f];
        const auto first = std::lower_bound(hits.begin(), hits.end(), start);
        return first != hits.end() && *first < end;
    }
    std::uint64_t Count(Family family) const {
        return static_cast<std::uint64_t>(offsets[static_cast<unsigned>(family)].size());
    }
};

struct Statistics {
    std::uint64_t inputBytes = 0;
    std::uint64_t bytesRead = 0;
    std::uint64_t scanBlocks = 0;
    double scanMs = 0;
    std::string error;
};

const char* Name(Family family);
bool ScanFile(const std::wstring& source, Index& output, Statistics& stats);

} // namespace modernscan
