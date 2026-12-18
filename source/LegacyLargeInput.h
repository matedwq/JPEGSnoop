// Exhaustive 64-bit candidate enumeration for bounded legacy JPEG views.
// This helper neither parses images nor copies/rewrites the source.
// GPL-2.0-or-later.
#pragma once

#include "UnifiedSignatureScanner.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <limits>
#include <memory>
#include <string>
#include <vector>

namespace modernjpeg {
namespace legacylarge {

// Legacy offsets and lengths are 32-bit. The extra byte lets its existing
// export-size check reject an oversized candidate rather than mistake a view
// boundary for the end of an in-range image. With no configured maximum the
// UINT32_MAX legacy ceiling remains a documented limitation of this pass;
// native 64-bit recovery must still run independently.
inline std::uint64_t BoundedSpanBytes(std::uint64_t remaining,
    std::uint64_t maxExportBytes)
{
    const std::uint64_t ceiling = (std::numeric_limits<std::uint32_t>::max)();
    const std::uint64_t limit = !maxExportBytes || maxExportBytes >= ceiling ?
        ceiling : maxExportBytes + 1;
    return (std::min)(remaining, limit);
}

struct Statistics {
    std::uint64_t inputBytes = 0;
    std::uint64_t candidates = 0;
    std::uint64_t bytesRead = 0;
    bool usedIndex = false;
    bool stopped = false;
    std::string error;
};

namespace detail {
using File = std::unique_ptr<FILE, int(*)(FILE*)>;

inline File Open(const std::wstring& path)
{
    FILE* file = nullptr;
#ifdef _WIN32
    if (_wfopen_s(&file, path.c_str(), L"rb")) file = nullptr;
#else
    file = std::fopen(std::string(path.begin(), path.end()).c_str(), "rb");
#endif
    return File(file, &std::fclose);
}

inline bool Seek(FILE* file, std::uint64_t offset)
{
    if (offset > static_cast<std::uint64_t>((std::numeric_limits<std::int64_t>::max)()))
        return false;
#ifdef _WIN32
    return _fseeki64(file, static_cast<__int64>(offset), SEEK_SET) == 0;
#else
    return fseeko(file, static_cast<off_t>(offset), SEEK_SET) == 0;
#endif
}

inline bool Size(FILE* file, std::uint64_t& size)
{
#ifdef _WIN32
    if (_fseeki64(file, 0, SEEK_END)) return false;
    const __int64 position = _ftelli64(file);
#else
    if (fseeko(file, 0, SEEK_END)) return false;
    const off_t position = ftello(file);
#endif
    if (position < 0) return false;
    size = static_cast<std::uint64_t>(position);
    return Seek(file, 0);
}
} // namespace detail

// callback(offset) receives EVERY FFD8FF occurrence, including signatures
// inside another candidate and signatures across a scan-window boundary.
// callback false stops intentionally: return true, stats.stopped=true.
// Return false only for source I/O errors. The caller must use the absolute
// offset when journaling exports from its bounded, zero-based legacy view.
// A successful full shared index for this unchanged source can avoid another
// scan. Saturated, size-mismatched or malformed indices use the full scanner.
// Neither an accepted image nor a size bound skips later/nested candidates.
template<typename Callback>
bool ForEachCandidateOffset(const std::wstring& source, Callback callback,
    Statistics& stats, const modernscan::Index* signatures = nullptr)
{
    stats = Statistics();
    detail::File input = detail::Open(source);
    if (!input || !detail::Size(input.get(), stats.inputBytes)) {
        stats.error = "Cannot open source or determine 64-bit legacy input length";
        return false;
    }
    const unsigned family = static_cast<unsigned>(modernscan::Family::Jpeg);
    bool exactIndex = signatures && signatures->inputBytes == stats.inputBytes &&
        !signatures->saturated[family];
    if (exactIndex) {
        const auto& hits = signatures->offsets[family];
        for (std::size_t i = 0; i < hits.size(); ++i) {
            if (stats.inputBytes < 3 || hits[i] > stats.inputBytes - 3 ||
                (i && hits[i] <= hits[i - 1])) {
                exactIndex = false;
                break;
            }
        }
    }
    if (exactIndex) {
        stats.usedIndex = true;
        for (std::uint64_t offset : signatures->offsets[family]) {
            ++stats.candidates;
            if (!callback(offset)) { stats.stopped = true; break; }
        }
        return true;
    }

    const std::size_t step = 1024 * 1024;
    std::vector<unsigned char> buffer(step + 2);
    for (std::uint64_t base = 0; base < stats.inputBytes; base += step) {
        const std::size_t amount = static_cast<std::size_t>(
            (std::min<std::uint64_t>)(buffer.size(), stats.inputBytes - base));
        if (!detail::Seek(input.get(), base) ||
            std::fread(buffer.data(), 1, amount, input.get()) != amount) {
            stats.error = "Source read failure during exhaustive 64-bit legacy signature scan";
            return false;
        }
        stats.bytesRead += amount;
        const std::size_t valid = amount >= 3 ? (std::min)(step, amount - 2) : 0;
        std::size_t position = 0;
        while (position < valid) {
            const void* found = std::memchr(buffer.data() + position, 0xff, valid - position);
            if (!found) break;
            position = static_cast<const unsigned char*>(found) - buffer.data();
            if (buffer[position + 1] == 0xd8 && buffer[position + 2] == 0xff) {
                ++stats.candidates;
                if (!callback(base + position)) {
                    stats.stopped = true;
                    return true;
                }
            }
            ++position;
        }
    }
    return true;
}

} // namespace legacylarge
} // namespace modernjpeg
