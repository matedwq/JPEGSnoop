// Independent, byte-preserving video carving. GPL-2.0-or-later.
#pragma once
#define JPEGSNOOP_VIDEO_SUPPORT 1
#include <cstdint>
#include <cstdio>
#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace modernvideo {
enum Codec : unsigned {
    AVC = 1, HEVC = 2, AV1 = 4, VP9 = 8, VP8 = 16, MPEG2 = 32,
    MPEG4 = 64, VC1 = 128, MJPEG = 256, Other = 512
};
constexpr std::uint64_t DefaultMinimum = 2048;
constexpr std::uint64_t DefaultMaximum = 20ULL * 1024 * 1024 * 1024;
struct Inspection {
    std::string format;
    unsigned codecs = 0;
    std::uint64_t sourceOffset = 0, bytes = 0, units = 0;
    bool complete = false;
    bool trustedSpan = false;
    bool elementary = false;
};
struct Recovered {
    std::wstring path;
    Inspection inspection;
    std::uint64_t group = 0, part = 0, parts = 0, partOffset = 0, bytes = 0;
    bool reused = false;
};
struct Statistics {
    std::uint64_t inputBytes = 0, candidates = 0, rejected = 0, skippedSize = 0;
    std::uint64_t streams = 0, parts = 0, reused = 0, exportedBytes = 0;
    std::string error;
};
struct Progress {
    const char* stage;
    const char* format;
    std::uint64_t candidate, position, total, part;
};
using ProgressCallback = void (*)(const Progress&, void*);
using Observer = std::function<bool(const Recovered&)>;

// A bounded recent cache. Samples only choose a candidate: every reused file
// is compared byte-for-byte. A collision/eviction causes an ordinary new copy.
class ExactIndex {
    struct Impl;
    std::unique_ptr<Impl> impl_;
public:
    ExactIndex();
    ~ExactIndex();
    bool Copy(FILE*, std::uint64_t, std::uint64_t, const std::wstring&,
        std::wstring&, bool&, const std::function<void(std::uint64_t)>& = {});
};

unsigned SelectedCodecs(const std::vector<std::string>&);
std::string CodecNames(unsigned);
// Plan a contiguous part without leaving a final fragment below the minimum.
// Returns false when no partition satisfies both limits.
bool NextPartSize(std::uint64_t remaining, std::uint64_t maximum,
    std::uint64_t minimum, std::uint64_t& bytes);
bool CarveFile(const std::wstring& input, const std::wstring& outputPrefix,
    const std::vector<std::string>& formats, Statistics&,
    std::uint64_t maximum = DefaultMaximum, std::uint64_t minimum = DefaultMinimum,
    const Observer& observer = Observer(), ExactIndex* exact = nullptr,
    ProgressCallback progress = nullptr, void* context = nullptr);
} // namespace modernvideo
