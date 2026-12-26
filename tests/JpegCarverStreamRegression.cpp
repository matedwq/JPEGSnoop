// Production-module resource and byte-parity regression. GPL-2.0-or-later.
// Compile this same file against either the original or corrected source tree:
//   g++ -std=c++17 -O2 -pthread -I source source/JpegCarver.cpp tests/JpegCarverStreamRegression.cpp -o stream-regression
// MSVC: /std:c++17 /O2 /MT /I source; link JpegAvx2.cpp (built /arch:AVX2)
// on AMD64. The ARM64 build does not need that translation unit.
//   stream-regression --out OUT --expect fixed|original
//       [--require-windows-pressure] [--reference ORIGINAL_OUT]
// Never changes the CRT stream limit. Original mode is a deterministic negative
// control, not product qualification; its 128-worker test is explicitly omitted.
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include "JpegCarver.h"

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <memory>
#include <mutex>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <utility>
#include <vector>

namespace fs = std::filesystem;
using Bytes = std::vector<unsigned char>;

static void Require(bool okay, const std::string& message)
{
    if (!okay) throw std::runtime_error(message);
}

static Bytes ReadBytes(const fs::path& path)
{
    std::ifstream input(path, std::ios::binary);
    Require(input.good(), "Cannot open " + path.string());
    Bytes result((std::istreambuf_iterator<char>(input)), std::istreambuf_iterator<char>());
    Require(!input.bad(), "Cannot read " + path.string());
    return result;
}

static void WriteBytes(const fs::path& path, const Bytes& data)
{
    std::ofstream output(path, std::ios::binary);
    output.write(reinterpret_cast<const char*>(data.data()),
        static_cast<std::streamsize>(data.size()));
    output.close();
    Require(!output.fail(), "Cannot write " + path.string());
}

static std::string ReadText(const fs::path& path)
{
    const Bytes data = ReadBytes(path);
    return std::string(data.begin(), data.end());
}

static void WriteText(const fs::path& path, const std::string& text)
{
    WriteBytes(path, Bytes(text.begin(), text.end()));
}

static std::string Json(const std::string& value)
{
    std::string result = "\"";
    static const char hex[] = "0123456789abcdef";
    for (char raw : value) {
        const unsigned char c = static_cast<unsigned char>(raw);
        if (c == '"' || c == '\\') { result += '\\'; result += static_cast<char>(c); }
        else if (c < 32) {
            result += "\\u00";
            result += hex[c >> 4]; result += hex[c & 15];
        } else result += static_cast<char>(c);
    }
    return result + '"';
}

static Bytes TinyJpeg()
{
    // The existing JpegRecoveryRegressionSmoke.py 1x1 JPEG, retained verbatim.
    const std::string encoded =
        "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAx"
        "NDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
        "MjIyMjIyMjL/wAARCAABAAEDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUF"
        "BAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVW"
        "V1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi"
        "4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAEC"
        "AxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVm"
        "Z2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq"
        "8vP09fb3+Pn6/9oADAMBAAIRAxEAPwC7RRRXunin/9k=";
    static const char alphabet[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    Bytes result;
    std::uint32_t accumulator = 0;
    unsigned bits = 0;
    for (char c : encoded) {
        if (c == '=') break;
        const char* digit = std::strchr(alphabet, c);
        Require(digit != nullptr, "Invalid embedded JPEG encoding");
        accumulator = (accumulator << 6) | static_cast<std::uint32_t>(digit - alphabet);
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            result.push_back(static_cast<unsigned char>((accumulator >> bits) & 255u));
        }
    }
    Require(result.size() > 100 && result.front() == 0xff && result.back() == 0xd9,
        "Invalid embedded JPEG");
    return result;
}

static void Append(Bytes& target, const Bytes& data)
{
    target.insert(target.end(), data.begin(), data.end());
}

static Bytes Padded(const Bytes& tiny, std::size_t size)
{
    Require(size >= tiny.size() + 4, "JPEG padding must fit a COM segment");
    Bytes result = {0xff, 0xd8};
    std::size_t remaining = size - tiny.size();
    while (remaining) {
        std::size_t segment = std::min<std::size_t>(remaining, 65537);
        const std::size_t tail = remaining - segment;
        if (tail && tail < 4) segment -= 4 - tail;
        Require(segment >= 4, "COM segment underflow");
        const std::size_t length = segment - 2;
        result.insert(result.end(), {0xff, 0xfe,
            static_cast<unsigned char>(length >> 8), static_cast<unsigned char>(length & 255)});
        result.insert(result.end(), segment - 4, 0x50);
        remaining -= segment;
    }
    result.insert(result.end(), tiny.begin() + 2, tiny.end());
    Require(result.size() == size, "Incorrect padded JPEG length");
    return result;
}

struct Fixture {
    std::string name;
    Bytes input;
    std::vector<Bytes> expected;
    std::uint64_t maximum = 0;
    std::uint64_t minimum = 0;
};

static std::vector<Fixture> Fixtures()
{
    const Bytes tiny = TinyJpeg();
    const Bytes large = Padded(tiny, 191995);
    std::vector<Fixture> fixtures;
    Bytes pair(8, 0x61);
    Append(pair, large); pair.insert(pair.end(), 5, 0x62); Append(pair, large);
    fixtures.push_back({"stream_pair", pair, {large, large}});

    Bytes boundary(1024u * 1024u - 1, 0x53);
    Append(boundary, tiny);
    fixtures.push_back({"scan_boundary", boundary, {tiny}});

    // COM ends at relative byte65535: the following marker crosses a parser
    // cache refill, while scanner and export copying move the same FILE cursor.
    const Bytes cache = Padded(tiny, tiny.size() + 65533);
    Bytes cacheInput(7, 0x42); Append(cacheInput, cache); Append(cacheInput, tiny);
    fixtures.push_back({"parser_boundary", cacheInput, {cache, tiny}});

    Bytes outer = {0xff, 0xd8, 0xff, 0xe1,
        static_cast<unsigned char>((tiny.size() + 2) >> 8),
        static_cast<unsigned char>((tiny.size() + 2) & 255)};
    Append(outer, tiny); outer.insert(outer.end(), tiny.begin() + 2, tiny.end());
    Bytes nested(5, 0x4e); Append(nested, outer);
    fixtures.push_back({"nested", nested, {outer, tiny}});

    Bytes many;
    std::vector<Bytes> copies;
    for (unsigned n = 0; n < 130; ++n) {
        Append(many, tiny); copies.push_back(tiny); many.push_back(0x5a);
    }
    fixtures.push_back({"cache_after_copies", many, copies});

    Bytes dubious(tiny.begin(), tiny.end() - 2);
    dubious.insert(dubious.end(), {0xff, 0xdb, 0x00, 0x02, 0x12, 0xff, 0xd9});
    const Bytes bounded(dubious.begin(), dubious.end() - 3);
    Bytes trailing = dubious; trailing.insert(trailing.end(), 1024u * 1024u + 37, 0x54);
    fixtures.push_back({"bounded", trailing, {dubious, bounded}});
    fixtures.push_back({"bounded_primary_excluded", dubious, {bounded},
        static_cast<std::uint64_t>(bounded.size()), 0});
    fixtures.push_back({"bounded_prefix_excluded", dubious, {dubious}, 0,
        static_cast<std::uint64_t>(bounded.size() + 1)});

    Bytes sizes = tiny; sizes.push_back(0x51); Append(sizes, large);
    fixtures.push_back({"size_window", sizes, {large},
        static_cast<std::uint64_t>(large.size()), static_cast<std::uint64_t>(tiny.size() + 1)});
    return fixtures;
}

static modernscan::Index IndexFor(const Fixture& fixture, bool saturated)
{
    modernscan::Index index;
    index.inputBytes = static_cast<std::uint64_t>(fixture.input.size());
    const unsigned jpeg = static_cast<unsigned>(modernscan::Family::Jpeg);
    index.saturated[jpeg] = saturated;
    if (!saturated) {
        for (std::size_t at = 0; at + 2 < fixture.input.size(); ++at)
            if (fixture.input[at] == 0xff && fixture.input[at + 1] == 0xd8 &&
                fixture.input[at + 2] == 0xff)
                index.offsets[jpeg].push_back(static_cast<std::uint64_t>(at));
    }
    return index;
}

struct Result {
    bool okay = false;
    modernjpeg::Statistics stats;
    std::vector<std::wstring> outputs;
};

static Result Recover(const Fixture& fixture, const fs::path& input,
    const fs::path& directory, const modernscan::Index* index = nullptr)
{
    Result result;
    result.okay = modernjpeg::RecoverFile(input.wstring(), (directory / "image").wstring(),
        (directory / "report.txt").wstring(), result.stats, &result.outputs,
        index, fixture.maximum, fixture.minimum);
    return result;
}

static std::vector<std::uint64_t> Counts(const modernjpeg::Statistics& s)
{
    return {s.inputBytes, s.candidates, s.rejected, s.skippedSize, s.recovered,
        s.incomplete, s.bounded, s.boundedSkippedSize, s.boundedFailed, s.maxWidth,
        s.maxHeight, s.dubious, s.exportedBytes};
}

static std::set<std::string> Files(const fs::path& directory)
{
    std::set<std::string> names;
    for (const auto& entry : fs::directory_iterator(directory)) {
        Require(entry.is_regular_file(), "Unexpected directory in " + directory.string());
        const std::string name = entry.path().filename().string();
        Require(name.find(".writing.") == std::string::npos, "Temporary export leaked: " + name);
        names.insert(name);
    }
    return names;
}

static std::string Check(const Fixture& fixture, const fs::path& input,
    const fs::path& directory, const Result& result)
{
    Require(result.okay && result.stats.error.empty() && result.stats.reportError.empty(),
        fixture.name + ": recovery or report failed");
    Require(result.outputs.size() == fixture.expected.size(), fixture.name + ": export count differs");
    std::set<std::wstring> unique;
    for (std::size_t n = 0; n < result.outputs.size(); ++n) {
        Require(unique.insert(result.outputs[n]).second, fixture.name + ": duplicate export path");
        Require(ReadBytes(result.outputs[n]) == fixture.expected[n], fixture.name + ": changed JPEG bytes");
    }
    Require(ReadBytes(input) == fixture.input, fixture.name + ": source changed");
    Require(Files(directory).size() == fixture.expected.size() + 1,
        fixture.name + ": unexpected or missing output file");
    const std::string report = ReadText(directory / "report.txt");
    Require(report.find("Candidates=") != std::string::npos, fixture.name + ": incomplete report");
    Require(report.find("WRITE_FAILED") == std::string::npos &&
        report.find("EXPORT_IO_FAILURE") == std::string::npos, fixture.name + ": report contains I/O failure");
    return report;
}

static void CompareReference(const fs::path& current, const fs::path& original)
{
    const auto names = Files(current);
    Require(names == Files(original), "Reference output names differ: " + current.string());
    for (const auto& name : names)
        Require(ReadBytes(current / name) == ReadBytes(original / name),
            "Original/corrected bytes differ: " + (current / name).string());
}

class StartGate {
public:
    void Wait() {
        std::unique_lock<std::mutex> lock(mutex_);
        ++ready_;
        changed_.notify_all();
        changed_.wait(lock, [&] { return released_; });
    }
    bool Release(unsigned count) {
        std::unique_lock<std::mutex> lock(mutex_);
        const bool all = changed_.wait_for(lock, std::chrono::seconds(30),
            [&] { return ready_ == count; });
        released_ = true;
        changed_.notify_all();
        return all;
    }
    void Cancel() {
        std::lock_guard<std::mutex> lock(mutex_);
        released_ = true;
        changed_.notify_all();
    }
private:
    std::mutex mutex_;
    std::condition_variable changed_;
    unsigned ready_ = 0;
    bool released_ = false;
};

static void Concurrent(const Fixture& fixture, const fs::path& input,
    const fs::path& root, const Result& baseline, const std::string& report)
{
    constexpr unsigned workers = 128;
    fs::create_directory(root);
    std::vector<fs::path> directories;
    for (unsigned n = 0; n < workers; ++n) {
        directories.push_back(root / std::to_string(n));
        Require(fs::create_directory(directories.back()), "Worker directory already exists");
    }
    StartGate gate;
    std::vector<Result> results(workers);
    std::vector<std::string> errors(workers);
    std::vector<std::thread::id> identities(workers);
    std::atomic<unsigned> completed(0);
    std::vector<std::thread> threads;
    threads.reserve(workers);
    try {
        for (unsigned n = 0; n < workers; ++n) {
            threads.emplace_back([&, n] {
                identities[n] = std::this_thread::get_id();
                gate.Wait();
                try { results[n] = Recover(fixture, input, directories[n]); }
                catch (const std::exception& error) { errors[n] = error.what(); }
                catch (...) { errors[n] = "Unknown worker exception"; }
                completed.fetch_add(1);
            });
        }
    } catch (...) {
        gate.Cancel();
        for (auto& thread : threads) thread.join();
        throw;
    }
    const bool allReady = gate.Release(workers);
    for (auto& thread : threads) thread.join();
    Require(allReady && completed.load() == workers, "Not all128 workers reached/completed the synchronized start");
    const std::set<std::thread::id> unique(identities.begin(), identities.end());
    Require(unique.size() == workers, "128 distinct worker threads were not observed");
    for (unsigned n = 0; n < workers; ++n) {
        Require(errors[n].empty(), "Worker exception: " + errors[n]);
        Require(Check(fixture, input, directories[n], results[n]) == report,
            "Concurrent report differs at worker " + std::to_string(n));
        Require(Counts(results[n].stats) == Counts(baseline.stats), "Concurrent counters differ");
    }
}

struct PressureResult {
    std::string status = "UNAVAILABLE_NON_WINDOWS";
    int crtLimit = 0;
    std::size_t reserved = 0;
    unsigned freeStreams = 0;
    int reservationError = 0;
};

static PressureResult Pressure(const Fixture& fixture, const fs::path& input,
    const fs::path& directory, const std::string& baselineReport, bool original, unsigned freeStreams)
{
    PressureResult proof;
#ifdef _WIN32
    Require(freeStreams == 2 || freeStreams == 3, "Invalid stream-pressure contract");
    Require(fs::create_directory(directory), "Pressure directory already exists");
    proof.crtLimit = _getmaxstdio();
    Require(proof.crtLimit == 512, "Pressure regression requires the unchanged default512 CRT limit");
    Result result;
    {
        using File = std::unique_ptr<FILE, int(*)(FILE*)>;
        std::vector<File> reserved;
        reserved.reserve(static_cast<std::size_t>(proof.crtLimit));
        for (;;) {
            errno = 0;
            FILE* file = std::fopen("NUL", "rb");
            if (!file) { proof.reservationError = errno; break; }
            reserved.emplace_back(file, &std::fclose);
            Require(reserved.size() <= static_cast<std::size_t>(proof.crtLimit),
                "Unexpected CRT stream capacity");
        }
        Require(proof.reservationError == EMFILE && reserved.size() >= freeStreams,
            "Could not establish CRT exhaustion via EMFILE");
        for (unsigned n = 0; n < freeStreams; ++n) reserved.pop_back();
        proof.reserved = reserved.size();
        proof.freeStreams = freeStreams;
        // No report/fixture inspection occurs while the remaining streams are
        // held. The production call gets exactly the declared free FILE slots.
        result = Recover(fixture, input, directory);
    }
    Require(_getmaxstdio() == proof.crtLimit, "The CRT stream limit changed");
    Require(ReadBytes(input) == fixture.input, "Pressure test changed source bytes");
    if (original) {
        Require(!result.okay && result.outputs.empty() && result.stats.recovered == 0 &&
            result.stats.incomplete == 0 && result.stats.candidates == 1 &&
            result.stats.error == L"Cannot write recovered JPEG" && result.stats.reportError.empty(),
            "Original four-stream negative control did not fail at first export");
        Require(Files(directory) == std::set<std::string>{"report.txt"},
            "Original negative control published or leaked an export");
        const auto body = baselineReport.find("EOI_FOUND_NOT_PIXEL_VERIFIED");
        Require(body != std::string::npos && ReadText(directory / "report.txt") == baselineReport.substr(0, body),
            "Original negative control was not a header-only report");
        proof.status = "PASS_ORIGINAL_FOUR_STREAM_NEGATIVE_CONTROL";
    } else if (freeStreams == 2) {
        Require(!result.okay && result.outputs.empty() && result.stats.candidates == 1 &&
            result.stats.recovered == 0 && result.stats.incomplete == 0 && result.stats.reportError.empty(),
            "Two-slot corrected control did not fail at first export");
        Require(result.stats.error.find(L"stage=create_temp") != std::wstring::npos &&
            result.stats.error.find(L"errno=" + std::to_wstring(EMFILE)) != std::wstring::npos,
            "Carver did not retain create_temp/EMFILE in its public error");
        const std::string report = ReadText(directory / "report.txt");
        Require(report.find("EXPORT_IO_FAILURE stage=create_temp errno=" + std::to_string(EMFILE)) != std::string::npos &&
            report.find("offset=8 requested=191995 actual=0") != std::string::npos &&
            report.find("EOI_FOUND_NOT_PIXEL_VERIFIED") == std::string::npos,
            "Carver report lost the original export failure operation or range");
        Require(Files(directory) == std::set<std::string>{"report.txt"},
            "Failed corrected export published or leaked a file");
        proof.status = "PASS_TWO_FREE_CRT_STREAMS_REPORT_EMFILE";
    } else {
        Require(Check(fixture, input, directory, result) == baselineReport,
            "Three-slot report differs from unpressured recovery");
        proof.status = "PASS_THREE_FREE_CRT_STREAMS";
    }
#else
    (void)fixture; (void)input; (void)directory; (void)baselineReport; (void)original; (void)freeStreams;
#endif
    return proof;
}

int main(int argc, char** argv)
{
    fs::path output, reference;
    bool original = false, expectationSet = false, requireWindows = false;
    bool ownsOutput = false;
    try {
        for (int n = 1; n < argc; ++n) {
            const std::string argument = argv[n];
            if (argument == "--require-windows-pressure") requireWindows = true;
            else if ((argument == "--out" || argument == "--expect" || argument == "--reference") && n + 1 < argc) {
                const std::string value = argv[++n];
                if (argument == "--out") output = fs::absolute(fs::u8path(value));
                else if (argument == "--reference") reference = fs::absolute(fs::u8path(value));
                else {
                    Require(value == "fixed" || value == "original", "--expect must be fixed or original");
                    original = value == "original"; expectationSet = true;
                }
            } else throw std::runtime_error("Unknown or incomplete argument: " + argument);
        }
        Require(!output.empty() && expectationSet,
            "Usage: --out DIR --expect fixed|original [--require-windows-pressure] [--reference ORIGINAL_OUT]");
#ifndef _WIN32
        Require(!requireWindows, "Windows CRT pressure is required but this is a portable host");
#else
        (void)requireWindows;
#endif
        Require(!fs::exists(output), "Output must be new; refusing stale evidence");
        fs::create_directories(output / "fixtures");
        ownsOutput = true;
        const auto fixtures = Fixtures();
        std::vector<Result> baseline;
        std::vector<std::string> reports;
        std::size_t recovered = 0;
        const std::vector<std::string> routes = {"full", "exact", "saturated"};
        for (const Fixture& fixture : fixtures) {
            const fs::path input = output / "fixtures" / (fixture.name + ".bin");
            WriteBytes(input, fixture.input);
            Result full;
            std::string fullReport;
            for (const std::string& route : routes) {
                const fs::path directory = output / "cases" / fixture.name / route;
                fs::create_directories(directory);
                const modernscan::Index index = IndexFor(fixture, route == "saturated");
                const Result result = Recover(fixture, input, directory, route == "full" ? nullptr : &index);
                const std::string report = Check(fixture, input, directory, result);
                if (route == "full") { full = result; fullReport = report; }
                else Require(report == fullReport && Counts(result.stats) == Counts(full.stats),
                    fixture.name + ": indexed/fallback output or report differs");
                if (!reference.empty()) CompareReference(directory, reference / "cases" / fixture.name / route);
                recovered += result.outputs.size();
            }
            baseline.push_back(std::move(full));
            reports.push_back(std::move(fullReport));
        }
        const Fixture& pair = fixtures.front();
        const fs::path pairInput = output / "fixtures" / (pair.name + ".bin");
        if (!original) Concurrent(pair, pairInput, output / "concurrent", baseline.front(), reports.front());
        const PressureResult pressure = Pressure(pair, pairInput, output / "pressure", reports.front(), original, 3);
        PressureResult diagnostics;
        if (original) diagnostics.status = "NOT_RUN_ORIGINAL_NEGATIVE_CONTROL";
        else diagnostics = Pressure(pair, pairInput, output / "pressure-failure", reports.front(), false, 2);
        std::ostringstream proof;
        proof << "{\n  \"schema\":\"JPEG-CARVER-STREAM-REGRESSION-1\",\n"
              << "  \"status\":\"PASS\",\n  \"expectation\":" << Json(original ? "original" : "fixed")
              << ",\n  \"fixture_count\":" << fixtures.size()
              << ",\n  \"route_count\":" << fixtures.size() * routes.size()
              << ",\n  \"case_export_count\":" << recovered
              << ",\n  \"reference_compared\":" << (reference.empty() ? "false" : "true")
              << ",\n  \"workers\":" << (original ? 0 : 128)
              << ",\n  \"worker_test\":" << Json(original ? "NOT_RUN_ORIGINAL_NEGATIVE_CONTROL" : "PASS_128_SYNCHRONIZED_WORKERS")
              << ",\n  \"pressure\":{\"status\":" << Json(pressure.status)
              << ",\"crt_limit\":" << pressure.crtLimit
              << ",\"reserved_streams\":" << pressure.reserved
              << ",\"free_streams\":" << pressure.freeStreams
              << ",\"reservation_errno\":" << pressure.reservationError << "},\n"
              << "  \"failure_diagnostics\":{\"status\":" << Json(diagnostics.status)
              << ",\"crt_limit\":" << diagnostics.crtLimit
              << ",\"reserved_streams\":" << diagnostics.reserved
              << ",\"free_streams\":" << diagnostics.freeStreams
              << ",\"reservation_errno\":" << diagnostics.reservationError << "},\n"
              << "  \"historical_failure_cause_confirmed\":false,\n  \"release_ready\":false\n}\n";
        WriteText(output / "result.json", proof.str());
        std::printf("PASS: fixtures=%llu routes=%llu exports=%llu workers=%u pressure=%s\n",
            static_cast<unsigned long long>(fixtures.size()),
            static_cast<unsigned long long>(fixtures.size() * routes.size()),
            static_cast<unsigned long long>(recovered), original ? 0u : 128u, pressure.status.c_str());
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL: %s\n", error.what());
        if (ownsOutput) {
            try { WriteText(output / "result.json", "{\"schema\":\"JPEG-CARVER-STREAM-REGRESSION-1\",\"status\":\"FAIL\",\"error\":" +
                Json(error.what()) + ",\"release_ready\":false}\n"); }
            catch (...) {}
        }
        return 1;
    }
}
