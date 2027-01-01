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

// The block index and the full scanner must recognize every byte order
// admitted by the camera IFD parser. Both callers supply at least four
// bytes. Keep the two historical probe patterns as conservative candidates.
inline bool RawTiffHeader(const unsigned char* p) noexcept {
    if (p[0]=='I' && p[1]=='I')
        return ((p[2]==42 || p[2]==43 || p[2]==85) && p[3]==0) ||
               (p[2]=='R' && (p[3]=='O' || p[3]=='S')) ||
               (p[2]=='S' && p[3]=='R');
    if (p[0]=='M' && p[1]=='M')
        return (p[2]==0 && (p[3]==42 || p[3]==43 || p[3]==85 || p[3]=='O')) ||
               ((p[2]=='O' || p[2]=='S') && p[3]=='R');
    return false;
}

// A shared lead for unboxed Windows BITMAPINFOHEADER resources.
// The index and the direct scanner use identical lookahead at block edges.
inline bool DibLead(const unsigned char* p,std::size_t n) noexcept {
    return n>=16 && p[0]==40 && !p[1] && !p[2] && !p[3] &&
        !p[6] && !p[7] && (p[4] || p[5]) && p[12]==1 && !p[13] && !p[15] &&
        (p[14]==1 || p[14]==4 || p[14]==8 || p[14]==16 || p[14]==24 || p[14]==32);
}

enum class Family : unsigned {
    Jpeg, Png, Webp, Tiff, Raw, Heif, Extra, Count
};

constexpr unsigned kFamilies = static_cast<unsigned>(Family::Count);

struct Index {
    std::uint64_t inputBytes = 0;
    std::array<std::vector<std::uint64_t>, kFamilies> offsets;
    std::array<bool, kFamilies> saturated = {};
    std::array<std::uint64_t, kFamilies> occupiedBlocks = {};
    // Allocated only for families with hits. The bitmap is an exact 1-MiB
    // block lookup, while offsets remain authoritative for arbitrary ranges.
    std::array<std::vector<std::uint8_t>, kFamilies> blockBits;

    bool HasCandidates(Family family) const {
        const unsigned f = static_cast<unsigned>(family);
        return saturated[f] || !offsets[f].empty();
    }

    // If a family exceeds the index cap, its own old scanner is used over
    // every block. False negatives are never permitted for performance.
    bool MayContain(Family family, std::uint64_t start,
        std::uint64_t end) const {
        const unsigned f = static_cast<unsigned>(family);
        if (saturated[f]) return true;
        const auto& hits = offsets[f];
        if (hits.empty() || end <= start) return false;
        constexpr std::uint64_t block = 1024ULL * 1024;
        // All six auxiliary carvers query aligned, complete 1-MiB windows.
        // O(1) replaces a binary search for each window on large inputs.
        if (!blockBits[f].empty() && start % block == 0 &&
            end == std::min<std::uint64_t>(inputBytes, start + block)) {
            const std::uint64_t n = start / block;
            const std::uint64_t byte = n / 8;
            if (byte < blockBits[f].size())
                return (blockBits[f][static_cast<std::size_t>(byte)] &
                    static_cast<std::uint8_t>(1u << (n % 8))) != 0;
        }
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
