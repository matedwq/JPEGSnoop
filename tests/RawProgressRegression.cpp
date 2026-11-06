// Optional RAW progress is observational. Build this test with C++17 for
// filesystem; CameraRawRecovery.cpp itself remains compatible with C++14.
#include "../source/CameraRawRecovery.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <memory>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#else
#include <unistd.h>
#endif

namespace fs = std::filesystem;
using Bytes = std::vector<unsigned char>;

static void Require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

static void Put16(Bytes& bytes, std::uint16_t value) {
    bytes.push_back(static_cast<unsigned char>(value));
    bytes.push_back(static_cast<unsigned char>(value >> 8));
}
static void Put32(Bytes& bytes, std::uint32_t value) {
    for (unsigned i = 0; i < 4; ++i)
        bytes.push_back(static_cast<unsigned char>(value >> (8 * i)));
}
static void Entry(Bytes& bytes, unsigned tag, unsigned type, unsigned count,
                  std::uint32_t value) {
    Put16(bytes, static_cast<std::uint16_t>(tag));
    Put16(bytes, static_cast<std::uint16_t>(type));
    Put32(bytes, count);
    Put32(bytes, value);
}

static Bytes Fixture() {
    // One real RAW root plus 5000 separately addressed IFDs forces ordinary
    // production-sized traversal stores onto disk. No reduced test RAM limit.
    constexpr std::uint32_t children = 5000;
    constexpr std::uint32_t rootEnd = 8 + 2 + 8 * 12 + 4;
    constexpr std::uint32_t vendorAt = rootEnd + children * 18;
    constexpr std::uint32_t linksAt = vendorAt + 8;
    constexpr std::uint32_t pixelsAt = linksAt + children * 4;
    Bytes bytes = {'I', 'I', 'R', 'O'};
    Put32(bytes, 8);
    Put16(bytes, 8);
    Entry(bytes, 256, 4, 1, 64);
    Entry(bytes, 257, 4, 1, 128);
    Entry(bytes, 259, 3, 1, 1);
    Entry(bytes, 262, 3, 1, 32803);
    Entry(bytes, 271, 2, 8, vendorAt);
    Entry(bytes, 273, 4, 1, pixelsAt);
    Entry(bytes, 279, 4, 1, 8192);
    Entry(bytes, 330, 4, children, linksAt);
    Put32(bytes, 0);
    Require(bytes.size() == rootEnd, "Root fixture size changed");
    for (std::uint32_t i = 0; i < children; ++i) {
        Put16(bytes, 1);
        Entry(bytes, 65000, 4, 1, i);
        Put32(bytes, 0);
    }
    Require(bytes.size() == vendorAt, "Child fixture size changed");
    const unsigned char maker[8] = {'O', 'L', 'Y', 'M', 'P', 'U', 'S', 0};
    bytes.insert(bytes.end(), maker, maker + 8);
    for (std::uint32_t i = 0; i < children; ++i) Put32(bytes, rootEnd + i * 18);
    Require(bytes.size() == pixelsAt, "Array fixture size changed");
    for (unsigned i = 0; i < 8192; ++i)
        bytes.push_back(static_cast<unsigned char>((i * 19 + 7) % 251));
    return bytes;
}

static Bytes ReadBytes(const fs::path& path) {
    std::ifstream file(path, std::ios::binary);
    Require(static_cast<bool>(file), "Cannot read test file");
    return Bytes(std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>());
}

struct TemporaryDirectory {
    fs::path path;
    TemporaryDirectory() {
#ifdef _WIN32
        const auto process = GetCurrentProcessId();
#else
        const auto process = getpid();
#endif
        const auto tick = std::chrono::steady_clock::now().time_since_epoch().count();
        path = fs::temp_directory_path() / ("jpegsnoop-raw-progress-" +
            std::to_string(process) + "-" + std::to_string(tick));
        Require(fs::create_directory(path), "Cannot create isolated test directory");
    }
    ~TemporaryDirectory() {
        std::error_code error;
        fs::remove_all(path, error);
    }
};

#ifdef _WIN32
class TemporaryEnvironment {
    std::wstring name_, previous_;
    bool existed_;
public:
    TemporaryEnvironment(const wchar_t* name, const std::wstring& value) : name_(name) {
        wchar_t* previous = nullptr;
        std::size_t length = 0;
        Require(_wdupenv_s(&previous, &length, name) == 0, "Cannot read scratch environment");
        std::unique_ptr<wchar_t, decltype(&std::free)> cleanup(previous, &std::free);
        existed_ = previous != nullptr;
        if (previous) previous_ = previous;
        Require(_wputenv_s(name, value.c_str()) == 0, "Cannot set isolated scratch directory");
    }
    ~TemporaryEnvironment() {
        _wputenv_s(name_.c_str(), existed_ ? previous_.c_str() : L"");
    }
};
#endif

static std::size_t OpenDescriptorCount() {
#ifndef _WIN32
    const fs::path directory("/proc/self/fd");
    if (fs::is_directory(directory)) {
        std::size_t count = 0;
        for (const auto& entry : fs::directory_iterator(directory)) {
            (void)entry;
            ++count;
        }
        return count;
    }
#endif
    return 0;
}

struct ProgressProbe {
    bool throwing = false;
    unsigned errors = 0;
    std::uint64_t calls = 0;
    bool entered = false, left = false;
    modernraw::Progress last;
    static void Observe(const modernraw::Progress& value, void* opaque) {
        auto& probe = *static_cast<ProgressProbe*>(opaque);
        ++probe.calls;
        // Record failures rather than throw assertions here: the production
        // observer deliberately catches exceptions, which must not hide a
        // failed test assertion. The explicit throwing mode is checked below.
        if (!value.stage || value.candidateOffset > value.inputBytes ||
            value.absoluteOffset > value.inputBytes || value.ifdOffset > value.inputBytes)
            probe.errors |= 1;
        if (value.entryIndex > value.entryCount || value.arrayIndex > value.arrayCount ||
            value.scratchDone > value.scratchTotal)
            probe.errors |= 2;
        if (value.scratchReadBytes < probe.last.scratchReadBytes ||
            value.scratchWriteBytes < probe.last.scratchWriteBytes ||
            value.scratchRehashes < probe.last.scratchRehashes)
            probe.errors |= 4;
        const std::string stage = value.stage ? value.stage : "";
        if (stage == "candidate-enter") probe.entered = true;
        if (stage == "candidate-leave") probe.left = true;
        probe.last = value;
        if (probe.throwing) throw std::runtime_error("Injected progress observer failure");
    }
};

static auto Metadata(const modernraw::Inspection& value) {
    return std::make_tuple(value.format, value.verdict, value.detail, value.complete,
        value.exportRangeFallback, value.damaged, value.invalidNextIfd,
        value.invalidRafLength, value.hasRawData, value.width, value.height,
        value.ifds, value.segments, value.bytes, value.sourceOffset,
        value.brokenNextPointerOffset, value.brokenNextPointerBytes,
        value.rafCorrectedLength);
}
static auto Statistics(const modernraw::Statistics& value) {
    return std::make_tuple(value.inputBytes, value.candidates, value.rejected,
        value.skippedSize, value.complete, value.partial, value.exportedBytes,
        value.traversalFailures, value.reportPath, value.error);
}

int main() {
    try {
        TemporaryDirectory temporary;
        const fs::path scratch = temporary.path / "scratch";
        fs::create_directory(scratch);
#ifdef _WIN32
        // GetTempPathW is observed directly by the production scratch helper.
        // Both overrides are restored before their parent directory is removed.
        TemporaryEnvironment temporaryTmp(L"TMP", scratch.wstring());
        TemporaryEnvironment temporaryTemp(L"TEMP", scratch.wstring());
#endif
        const Bytes fixture = Fixture();
        Require(fixture.size() >= 2048 && fixture.size() <= 200ULL * 1024 * 1024,
                "Fixture must use the unchanged production export range");
        const fs::path source = temporary.path / "input.orf";
        {
            std::ofstream file(source, std::ios::binary);
            file.write(reinterpret_cast<const char*>(fixture.data()),
                       static_cast<std::streamsize>(fixture.size()));
            file.close();
            Require(static_cast<bool>(file), "Cannot save fixture");
        }
        const std::size_t descriptors = OpenDescriptorCount();
        modernraw::Inspection referenceInspection;
        modernraw::Statistics referenceStatistics;
        for (unsigned mode = 0; mode < 3; ++mode) {
            const fs::path output = temporary.path / ("mode" + std::to_string(mode));
            fs::create_directories(output / "ORF");
            modernraw::Statistics stats;
            std::vector<modernraw::Recovered> files;
            ProgressProbe probe;
            probe.throwing = mode == 2;
            const bool okay = modernraw::CarveFile(source.wstring(), (output / "input").wstring(),
                L"", {"ORF"}, false, stats, &files, nullptr, 200ULL * 1024 * 1024, 2048,
                mode ? &ProgressProbe::Observe : nullptr, &probe);
            Require(okay, "Progress changed successful RAW recovery");
            Require(files.size() == 1 && files.front().inspection.ifds == 5001,
                    "Late valid IFDs were lost");
            Require(stats.candidates == 1 && stats.complete == 1 && stats.partial == 0,
                    "Fixture must contain exactly one complete RAW candidate");
            Require(ReadBytes(fs::path(files.front().path)) == fixture,
                    "Progress changed recovered source bytes");
            Require(ReadBytes(source) == fixture, "Progress changed input bytes");
            Require(OpenDescriptorCount() == descriptors, "Traversal left open descriptors");
            Require(fs::is_empty(scratch), "Traversal left private scratch files");
            unsigned outputFiles = 0;
            for (const auto& entry : fs::recursive_directory_iterator(output)) {
                if (!entry.is_regular_file()) continue;
                ++outputFiles;
                Require(entry.path() == fs::path(files.front().path),
                        "Progress created an extra report or output file");
            }
            Require(outputFiles == 1, "Progress changed output multiplicity");
            if (!mode) {
                Require(probe.calls == 0, "Null observer was invoked");
                referenceInspection = files.front().inspection;
                referenceStatistics = stats;
            } else {
                Require(probe.errors == 0, "Invalid or non-monotonic progress snapshot");
                Require(probe.calls >= 4 && probe.entered && probe.left,
                        "Candidate lifecycle notifications were lost");
                Require(probe.last.stage && std::string(probe.last.stage) == "scan-end" &&
                        !probe.last.candidateActive && probe.last.absoluteOffset == fixture.size(),
                        "Final scan-end does not describe the complete source");
                Require(probe.last.scratchReadBytes && probe.last.scratchWriteBytes &&
                        probe.last.scratchRehashes,
                        "The normal-sized traversal stores did not exercise disk spill metrics");
                Require(Metadata(files.front().inspection) == Metadata(referenceInspection),
                        "Observer changed RAW metadata");
                Require(Statistics(stats) == Statistics(referenceStatistics),
                        "Observer changed RAW counts, limits, errors or report destinations");
            }
        }
        std::puts("RAW optional progress: null/normal/throwing observer byte/metadata parity and scratch cleanup PASS");
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "RAW progress regression failed: %s\n", error.what());
        return 1;
    }
}
