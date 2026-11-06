// Shared HEIC/RAW/JPEG/PNG/WebP/TIFF/extra-format signature discovery.
// No format validation or photo rewriting happens in this module.
#include "UnifiedSignatureScanner.h"

#include <algorithm>
#include <chrono>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <limits>
#include <memory>

namespace modernscan {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;
constexpr std::size_t kStep = 1024 * 1024;
constexpr std::size_t kLookahead = 31;
constexpr std::size_t kCapPerFamily = 1000000;
// One MiB of bits covers 8 TiB of input; keep worker-local index memory
// bounded even on systems using the full 128-worker setting.
constexpr std::uint64_t kMaxBlockBitmapBytes = 1ULL * 1024 * 1024;

File Open(const std::wstring& path)
{
    FILE* stream = nullptr;
#ifdef _WIN32
    if (_wfopen_s(&stream, path.c_str(), L"rb")) stream = nullptr;
#else
    stream = std::fopen(std::string(path.begin(), path.end()).c_str(), "rb");
#endif
    return File(stream, &std::fclose);
}

bool Size(FILE* file, std::uint64_t& length)
{
#ifdef _WIN32
    if (_fseeki64(file, 0, SEEK_END)) return false;
    const __int64 pos = _ftelli64(file);
    if (pos < 0) return false;
    length = static_cast<std::uint64_t>(pos);
    return _fseeki64(file, 0, SEEK_SET) == 0;
#else
    if (fseeko(file, 0, SEEK_END)) return false;
    const off_t pos = ftello(file);
    if (pos < 0) return false;
    length = static_cast<std::uint64_t>(pos);
    return fseeko(file, 0, SEEK_SET) == 0;
#endif
}

bool Seek(FILE* file, std::uint64_t position)
{
    if (position > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
        return false;
#ifdef _WIN32
    return _fseeki64(file, static_cast<__int64>(position), SEEK_SET) == 0;
#else
    return fseeko(file, static_cast<off_t>(position), SEEK_SET) == 0;
#endif
}

void Add(Index& index, Family family, std::uint64_t offset)
{
    const unsigned f = static_cast<unsigned>(family);
    if (index.saturated[f]) return;
    auto& hits = index.offsets[f];
    if (hits.size() == kCapPerFamily) {
        hits.clear();
        index.blockBits[f].clear();
        index.saturated[f] = true;
        index.occupiedBlocks[f] = index.inputBytes / kStep +
            (index.inputBytes % kStep != 0 ? 1u : 0u);
    } else {
        // A sparse bitmap makes exact block queries constant-time without
        // accumulating one 64-bit offset per empty block. Extremely large
        // inputs retain the prior binary-search fallback instead.
        if (hits.empty() && index.inputBytes != 0) {
            const std::uint64_t blocks = index.inputBytes / kStep +
                (index.inputBytes % kStep != 0 ? 1u : 0u);
            const std::uint64_t bytes = blocks / 8 + (blocks % 8 != 0 ? 1u : 0u);
            if (bytes <= kMaxBlockBitmapBytes)
                index.blockBits[f].assign(static_cast<std::size_t>(bytes), 0);
        }
        if (hits.empty() || hits.back() / kStep != offset / kStep)
            ++index.occupiedBlocks[f];
        const std::uint64_t block = offset / kStep;
        if (!index.blockBits[f].empty())
            index.blockBits[f][static_cast<std::size_t>(block / 8)] |=
                static_cast<std::uint8_t>(1u << (block % 8));
        hits.push_back(offset);
    }
}

bool Starts(const unsigned char* p, std::size_t available,
    const char* signature, std::size_t length)
{
    return available >= length && std::memcmp(p, signature, length) == 0;
}

} // namespace

const char* Name(Family family)
{
    static const char* const labels[kFamilies] = {
        "JPEG", "PNG_APNG", "WEBP", "TIFF_DNG", "CAMERA_RAW", "HEIF_AVIF", "EXTRA"
    };
    const unsigned n = static_cast<unsigned>(family);
    return n < kFamilies ? labels[n] : "UNKNOWN";
}

bool ScanFile(const std::wstring& source, Index& output, Statistics& stats)
{
    output = Index();
    stats = Statistics();
    const auto started = std::chrono::steady_clock::now();
    File input = Open(source);
    if (!input || !Size(input.get(), output.inputBytes)) {
        stats.error = "Cannot open source or determine length";
        return false;
    }
    stats.inputBytes = output.inputBytes;
    std::vector<unsigned char> data(kStep + kLookahead);
    std::wstring lower = source;
    for (wchar_t& c : lower)
        if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c + 32);
    const bool standaloneJxl = lower.size() >= 4 &&
        lower.compare(lower.size() - 4, 4, L".jxl") == 0;

    for (std::uint64_t base = 0; base < output.inputBytes; base += kStep) {
        const std::size_t length = static_cast<std::size_t>(
            std::min<std::uint64_t>(data.size(), output.inputBytes - base));
        if (!Seek(input.get(), base) ||
            std::fread(data.data(), 1, length, input.get()) != length) {
            stats.error = "Source read failure during unified signature scan";
            return false;
        }
        stats.bytesRead += length;
        ++stats.scanBlocks;
        const std::size_t valid = static_cast<std::size_t>(
            std::min<std::uint64_t>(kStep, output.inputBytes - base));
        for (std::size_t i = 0; i < valid; ++i) {
            const unsigned char* p = data.data() + i;
            const std::size_t rest = length - i;
            const std::uint64_t at = base + i;
            const unsigned char b = p[0];
            if (b == 0xff) {
                if (rest >= 3 && p[1] == 0xd8 && p[2] == 0xff)
                    Add(output, Family::Jpeg, at);
                if (rest >= 4 && p[1] == 0x4f && p[2] == 0xff && p[3] == 0x51)
                    Add(output, Family::Extra, at);
                if (at == 0 && standaloneJxl && rest >= 2 && p[1] == 0x0a)
                    Add(output, Family::Extra, at);
            } else if (b == 0x89 && rest >= 8 &&
                std::memcmp(p, "\x89PNG\r\n\x1a\n", 8) == 0) {
                Add(output, Family::Png, at);
            } else if (b == 'R' && rest >= 12 &&
                Starts(p, rest, "RIFF", 4) &&
                std::memcmp(p + 8, "WEBP", 4) == 0) {
                Add(output, Family::Webp, at);
            } else if (b == 'I' && rest >= 4 && p[1] == 'I') {
                if ((p[2] == 42 || p[2] == 43) && p[3] == 0)
                    Add(output, Family::Tiff, at);
                if (((p[2] == 42 || p[2] == 43 || p[2] == 85) && p[3] == 0) ||
                    (p[2] == 'R' && p[3] == 'O') ||
                    (p[2] == 'S' && p[3] == 'R'))
                    Add(output, Family::Raw, at);
            } else if (b == 'M' && rest >= 4 && p[1] == 'M') {
                if (p[2] == 0 && (p[3] == 42 || p[3] == 43))
                    Add(output, Family::Tiff, at);
                if ((p[2] == 0 && (p[3] == 42 || p[3] == 43 || p[3] == 'O')) ||
                    ((p[2] == 'O' || p[2] == 'S') && p[3] == 'R'))
                    Add(output, Family::Raw, at);
            } else if (b == 'F' && Starts(p, rest, "FUJIFILMCCD-RAW ", 16)) {
                Add(output, Family::Raw, at);
            }
            if (rest >= 12 && p[4] == 'f' &&
                std::memcmp(p + 4, "ftyp", 4) == 0) {
                Add(output, Family::Heif, at);
                if (rest >= 24 && std::memcmp(p + 8, "crx ", 4) == 0)
                    Add(output, Family::Raw, at);
            }
            if ((b == 'G' && Starts(p, rest, "GIF8", 4)) ||
                (b == 'B' && rest >= 2 && p[1] == 'M') ||
                (b == '8' && Starts(p, rest, "8BPS", 4)) ||
                (b == 0 && rest >= 8 && p[3] == 12 &&
                    (std::memcmp(p + 4, "jP  ", 4) == 0 ||
                     std::memcmp(p + 4, "JXL ", 4) == 0))) {
                Add(output, Family::Extra, at);
            }
        }
    }
    stats.scanMs = std::chrono::duration<double, std::milli>(
        std::chrono::steady_clock::now() - started).count();
    return true;
}

} // namespace modernscan
