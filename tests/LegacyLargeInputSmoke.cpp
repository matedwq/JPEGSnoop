// Actual production helper tests, including an exhaustive sparse source beyond 4 GiB.
// g++ -std=c++17 -O2 -Isource tests/LegacyLargeInputSmoke.cpp -o /tmp/legacy_large_smoke
#include "LegacyLargeInput.h"

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <winioctl.h>
#include <io.h>
#endif

namespace fs = std::filesystem;
namespace legacy = modernjpeg::legacylarge;

static void Require(bool success, const char* message)
{
    if (!success) throw std::runtime_error(message);
}

class TemporaryDirectory {
public:
    fs::path path;
    TemporaryDirectory()
    {
        const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
        path = fs::temp_directory_path() / ("jpeg-legacy-large-" + std::to_string(stamp));
        Require(fs::create_directory(path), "Cannot create temporary test directory");
    }
    ~TemporaryDirectory()
    {
        std::error_code ignored;
        fs::remove_all(path, ignored);
    }
};

static bool Seek(FILE* stream, std::uint64_t at)
{
#ifdef _WIN32
    return _fseeki64(stream, static_cast<__int64>(at), SEEK_SET) == 0;
#else
    return fseeko(stream, static_cast<off_t>(at), SEEK_SET) == 0;
#endif
}

// On NTFS, explicitly mark the large fixture sparse before extending its size.
// If unsupported, skip only that fixture rather than allocating 4 GiB of disk space.
static bool WriteSignatures(const fs::path& path, std::uint64_t bytes,
    const std::vector<std::uint64_t>& offsets, bool requireSparse = false)
{
    FILE* stream = nullptr;
#ifdef _WIN32
    _wfopen_s(&stream, path.c_str(), L"wbx");
#else
    stream = std::fopen(path.c_str(), "wbx");
#endif
    Require(stream != nullptr, "Cannot create test source");
#ifdef _WIN32
    if (requireSparse) {
        const HANDLE handle = reinterpret_cast<HANDLE>(_get_osfhandle(_fileno(stream)));
        DWORD returned = 0;
        if (!DeviceIoControl(handle, FSCTL_SET_SPARSE, nullptr, 0, nullptr, 0, &returned, nullptr)) {
            std::fclose(stream);
            fs::remove(path);
            return false;
        }
    }
#else
    (void)requireSparse; // Seeking over a hole does not allocate its zero-filled blocks.
#endif
    bool ok = bytes != 0 && Seek(stream, bytes - 1) && std::fputc(0, stream) != EOF;
    const unsigned char signature[] = {0xFF, 0xD8, 0xFF};
    for (const std::uint64_t at : offsets) {
        ok = ok && at <= bytes && bytes - at >= sizeof(signature) && Seek(stream, at) &&
            std::fwrite(signature, 1, sizeof(signature), stream) == sizeof(signature);
    }
    if (std::fclose(stream) != 0) ok = false;
    Require(ok, "Cannot write sparse source signatures");
    return true;
}

static modernscan::Index MakeIndex(std::uint64_t bytes,
    const std::vector<std::uint64_t>& offsets)
{
    modernscan::Index index;
    index.inputBytes = bytes;
    index.offsets[static_cast<unsigned>(modernscan::Family::Jpeg)] = offsets;
    return index;
}

static legacy::Statistics CheckOffsets(const fs::path& source,
    const std::vector<std::uint64_t>& expected, const modernscan::Index* index = nullptr)
{
    legacy::Statistics stats;
    std::vector<std::uint64_t> found;
    const bool ok = legacy::ForEachCandidateOffset(source.wstring(), [&](std::uint64_t at) {
        found.push_back(at);
        return true;
    }, stats, index);
    Require(ok && stats.error.empty() && !stats.stopped, "Enumeration failed");
    Require(found == expected, "Candidate offsets changed, were duplicated, or were lost");
    Require(stats.candidates == expected.size(), "Candidate count differs from callback instances");
    Require(stats.inputBytes == fs::file_size(source), "Source size lost 64-bit precision");
    return stats;
}

int main()
{
    try {
        const std::uint64_t ceiling = (std::numeric_limits<std::uint32_t>::max)();
        const std::uint64_t maximum = (std::numeric_limits<std::uint64_t>::max)();
        const std::uint64_t exportLimit = 200ULL * 1024 * 1024;
        Require(legacy::BoundedSpanBytes(0, 0) == 0, "Empty span changed");
        Require(legacy::BoundedSpanBytes(2048, 0) == 2048, "Small unlimited span changed");
        // max=0 removes the export filter; this legacy reader's window still has a 32-bit ceiling.
        Require(legacy::BoundedSpanBytes(maximum, 0) == ceiling, "Unlimited legacy ceiling changed");
        Require(legacy::BoundedSpanBytes(exportLimit + 100, exportLimit) == exportLimit + 1,
            "Bounded window lost the extra byte needed to distinguish an oversized span");
        Require(legacy::BoundedSpanBytes(5, 5) == 5 && legacy::BoundedSpanBytes(6, 5) == 6,
            "Exact export boundary or lookahead changed");
        Require(legacy::BoundedSpanBytes(maximum, maximum) == ceiling,
            "UINT64_MAX export limit overflowed");
        Require(legacy::BoundedSpanBytes(maximum, ceiling) == ceiling,
            "UINT32_MAX export limit exceeded reader range");

        TemporaryDirectory temporary;
        constexpr std::uint64_t block = 1024ULL * 1024;
        const fs::path smallSource = temporary.path / "boundary-nested.bin";
        const std::vector<std::uint64_t> smallOffsets = {7, 11, block - 1, block + 14, block + 18};
        WriteSignatures(smallSource, block + 40, smallOffsets);
        auto stats = CheckOffsets(smallSource, smallOffsets);
        Require(!stats.usedIndex && stats.bytesRead >= stats.inputBytes,
            "Full-stream path did not inspect the source");

        auto index = MakeIndex(fs::file_size(smallSource), smallOffsets);
        stats = CheckOffsets(smallSource, smallOffsets, &index);
        Require(stats.usedIndex && stats.bytesRead == 0, "Exact index did not avoid a second scan");

        auto wrongSize = index;
        ++wrongSize.inputBytes;
        wrongSize.offsets[static_cast<unsigned>(modernscan::Family::Jpeg)] = {1};
        stats = CheckOffsets(smallSource, smallOffsets, &wrongSize);
        Require(!stats.usedIndex, "Mismatched index incorrectly suppressed exhaustive search");

        auto saturated = index;
        saturated.saturated[static_cast<unsigned>(modernscan::Family::Jpeg)] = true;
        saturated.offsets[static_cast<unsigned>(modernscan::Family::Jpeg)].clear();
        stats = CheckOffsets(smallSource, smallOffsets, &saturated);
        Require(!stats.usedIndex, "Saturated index incorrectly suppressed exhaustive search");

        for (const modernscan::Index* candidateIndex :
            std::vector<const modernscan::Index*>{nullptr, &index}) {
            legacy::Statistics stopped;
            std::vector<std::uint64_t> first;
            const bool ok = legacy::ForEachCandidateOffset(smallSource.wstring(), [&](std::uint64_t at) {
                first.push_back(at);
                return false;
            }, stopped, candidateIndex);
            Require(ok && stopped.stopped && stopped.candidates == 1 && first ==
                std::vector<std::uint64_t>{smallOffsets.front()}, "Callback stop changed its contract");
        }

        legacy::Statistics absent;
        Require(!legacy::ForEachCandidateOffset((temporary.path / "absent.bin").wstring(),
            [](std::uint64_t) { return true; }, absent), "Absent source reported successful scan");
        Require(!absent.error.empty(), "Absent source lacks an error");

        const fs::path large = temporary.path / "beyond-4g.bin";
        constexpr std::uint64_t fourGiB = 4ULL * 1024 * 1024 * 1024;
        const std::vector<std::uint64_t> largeOffsets = {
            fourGiB - 1, fourGiB + 137, fourGiB + 141, fourGiB + block - 1
        };
        if (WriteSignatures(large, fourGiB + block + 17, largeOffsets, true)) {
            // One actual full scan protects offsets crossing both 1-MiB and 32-bit boundaries.
            stats = CheckOffsets(large, largeOffsets);
            Require(!stats.usedIndex && stats.bytesRead >= stats.inputBytes,
                "Large fallback did not scan beyond 4 GiB");
            auto largeIndex = MakeIndex(fs::file_size(large), largeOffsets);
            stats = CheckOffsets(large, largeOffsets, &largeIndex);
            Require(stats.usedIndex && stats.bytesRead == 0, "Large index path rescanned the input");
            std::cout << "Sparse >4-GiB exhaustive and indexed scans passed\n";
        } else {
            std::cout << "SKIP >4-GiB fixture: filesystem did not permit sparse creation\n";
        }
        std::cout << "Legacy large-input helpers passed: nested/boundary offsets, fallback, stop, bounded spans\n";
        return 0;
    } catch (const std::exception& failure) {
        std::cerr << failure.what() << '\n';
        return 1;
    }
}
