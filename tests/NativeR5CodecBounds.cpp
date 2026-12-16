// Test-only deterministic codec bounds and allocation-failure qualification.
// Uses actual native libraries, unchanged independently assembled P5 fixtures.
#include "../source/native_codecs/Validation.h"
#include "../source/native_codecs/tiff_pages/TiffPages.h"
#include "../source/native_codecs/psd/Psd.h"
#include "P51Fixtures.h"
#include "P53PsdFixtures.h"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <new>
#include <stdexcept>
#include <string>
#include <tuple>

namespace allocation {
struct State {
    bool active = false, exceeded = false;
    std::size_t calls = 0, denied = 0, failAt = 0, live = 0, peak = 0, largest = 0;
};
thread_local State state;
constexpr std::size_t Ceiling = 64 * 1024 * 1024;
struct Header { void* base; std::size_t size; bool counted; };
void* Get(std::size_t bytes, std::size_t alignment) {
    if (!bytes) bytes = 1;
    if (state.active) {
        ++state.calls;
        state.largest = (std::max)(state.largest, bytes);
        if (bytes > Ceiling || state.live > Ceiling - bytes) {
            state.exceeded = true; ++state.denied; throw std::bad_alloc();
        }
        if (state.failAt && state.calls == state.failAt) { ++state.denied; throw std::bad_alloc(); }
    }
    alignment = (std::max)(alignment, alignof(Header));
    if (bytes > (std::numeric_limits<std::size_t>::max)() - sizeof(Header) - alignment)
        throw std::bad_alloc();
    void* raw = std::malloc(bytes + sizeof(Header) + alignment);
    if (!raw) throw std::bad_alloc();
    const auto address = (reinterpret_cast<std::uintptr_t>(raw) + sizeof(Header) + alignment - 1) & ~(alignment - 1);
    auto* header = reinterpret_cast<Header*>(address) - 1;
    *header = {raw, bytes, state.active};
    if (state.active) {
        state.live += bytes;
        state.peak = (std::max)(state.peak, state.live);
    }
    return reinterpret_cast<void*>(address);
}
void Put(void* pointer) noexcept {
    if (!pointer) return;
    const auto* header = static_cast<Header*>(pointer) - 1;
    if (header->counted) state.live -= header->size;
    std::free(header->base);
}
}
void* operator new(std::size_t n) { return allocation::Get(n, alignof(std::max_align_t)); }
void* operator new[](std::size_t n) { return ::operator new(n); }
void operator delete(void* p) noexcept { allocation::Put(p); }
void operator delete[](void* p) noexcept { allocation::Put(p); }
void operator delete(void* p, std::size_t) noexcept { allocation::Put(p); }
void operator delete[](void* p, std::size_t) noexcept { allocation::Put(p); }
void* operator new(std::size_t n, std::align_val_t a) { return allocation::Get(n, static_cast<std::size_t>(a)); }
void* operator new[](std::size_t n, std::align_val_t a) { return ::operator new(n, a); }
void operator delete(void* p, std::align_val_t) noexcept { allocation::Put(p); }
void operator delete[](void* p, std::align_val_t) noexcept { allocation::Put(p); }
void operator delete(void* p, std::size_t, std::align_val_t) noexcept { allocation::Put(p); }
void operator delete[](void* p, std::size_t, std::align_val_t) noexcept { allocation::Put(p); }
void* operator new(std::size_t n, const std::nothrow_t&) noexcept { try { return ::operator new(n); } catch (...) { return nullptr; } }
void* operator new[](std::size_t n, const std::nothrow_t&) noexcept { return ::operator new(n, std::nothrow); }
void operator delete(void* p, const std::nothrow_t&) noexcept { allocation::Put(p); }
void operator delete[](void* p, const std::nothrow_t&) noexcept { allocation::Put(p); }
void* operator new(std::size_t n, std::align_val_t a, const std::nothrow_t&) noexcept { try { return ::operator new(n, a); } catch (...) { return nullptr; } }
void* operator new[](std::size_t n, std::align_val_t a, const std::nothrow_t&) noexcept { return ::operator new(n, a, std::nothrow); }
void operator delete(void* p, std::align_val_t, const std::nothrow_t&) noexcept { allocation::Put(p); }
void operator delete[](void* p, std::align_val_t, const std::nothrow_t&) noexcept { allocation::Put(p); }

namespace {
namespace codec = jpegsnoop::codecs;
using Bytes = p51::Bytes;
enum class Route { foundation, tiff, psd };
struct Seed { std::string name; Route route; Bytes bytes; };
struct Observation {
    codec::Status status;
    codec::Reason reason;
    bool attempted, complete;
    unsigned width, height;
    std::uint64_t pixels, digest;
    auto Values() const { return std::tuple(status, reason, attempted, complete, width, height, pixels, digest); }
};
void Require(bool okay, const char* message) {
    if (!okay) throw std::runtime_error(message);
}
std::uint64_t Digest(std::span<const std::uint8_t> bytes) {
    std::uint64_t value = 14695981039346656037ull;
    for (auto byte : bytes) value = (value ^ byte) * 1099511628211ull;
    return value;
}
Observation Decode(Route route, std::span<const std::uint8_t> bytes) {
    if (route == Route::psd) {
        codec::psd::Options options;
        options.limits = {codec::MiB, 4 * codec::MiB, 4 * codec::MiB, 65536, 128};
        const auto r = codec::psd::decode_merged(bytes, options);
        Require(!r.complete() || (r.merged_decoded && r.all_visual_content_covered), "incomplete PSD labelled complete");
        Require(r.planar_samples.size() <= options.limits.sample_bytes && r.bgra.size() <= options.limits.raster_bytes,
            "PSD returned buffer exceeds caller bounds");
        return {r.status, r.reason, r.decode_attempted, r.complete(), r.width, r.height, r.bgra.size(), r.bgra_digest};
    }
    codec::Result r;
    if (route == Route::tiff) {
        codec::tiff_pages::Options options;
        options.limits = {codec::MiB, 4 * codec::MiB, 8 * codec::MiB, 64, 128, 1024, 256};
        r = codec::tiff_pages::validate_all(bytes, options).summary;
    } else {
        codec::Options options;
        options.limits = {codec::MiB, 4 * codec::MiB, 8 * codec::MiB, 8 * codec::MiB, 64};
        r = codec::validate(bytes, options);
    }
    Require(r.decoded_pixel_bytes <= 8 * codec::MiB && r.composited_pixel_bytes <= 8 * codec::MiB,
        "returned raster work exceeds caller bounds");
    Require(!r.complete() || (r.coverage.frame_count_known && r.coverage.expected_frames &&
        r.coverage.decoded_frames == r.coverage.expected_frames &&
        r.coverage.composited_frames == r.coverage.expected_frames &&
        !r.coverage.untraversed_image_graph && !r.coverage.unexamined_trailing_bytes),
        "incomplete visual coverage labelled complete");
    return {r.status, r.reason, r.decode_attempted, r.complete(), r.width, r.height,
        r.decoded_pixel_bytes, r.canvas_digest};
}

struct Harness {
    std::ofstream events, corpus;
    std::size_t cases = 0, mutations = 0, failures = 0, dimensions = 0;
    std::size_t peak = 0, largest = 0;
    explicit Harness(const std::filesystem::path& root)
        : events(root / "events.jsonl", std::ios::binary), corpus(root / "inputs.bin", std::ios::binary) {
        Require(events.is_open() && corpus.is_open(), "cannot open bounded-codec evidence");
    }
    std::pair<Observation, allocation::State> Check(const Seed& seed, std::string_view kind,
            std::size_t index, const Bytes& bytes, std::size_t failAt = 0) {
        const auto before = Digest(bytes);
        // Record every complete input before executing. The Python owner hashes
        // this length-prefixed corpus with SHA256 and retains every event.
        const std::uint64_t length = bytes.size();
        for (unsigned i = 0; i < 8; ++i) corpus.put(static_cast<char>(length >> (i * 8)));
        corpus.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        corpus.flush();
        allocation::state = {};
        allocation::state.failAt = failAt;
        allocation::state.active = true;
        Observation result;
        try { result = Decode(seed.route, bytes); }
        catch (...) { allocation::state.active = false; throw; }
        allocation::state.active = false;
        const auto stats = allocation::state;
        peak = (std::max)(peak, stats.peak); largest = (std::max)(largest, stats.largest);
        events << "{\"seed\":\"" << seed.name << "\",\"kind\":\"" << kind << "\",\"index\":" << index
            << ",\"bytes\":" << bytes.size() << ",\"input_fnv1a\":" << before
            << ",\"status\":\"" << codec::name(result.status) << "\",\"reason\":\"" << codec::name(result.reason)
            << "\",\"width\":" << result.width << ",\"height\":" << result.height
            << ",\"attempted\":" << std::boolalpha << result.attempted << ",\"complete\":" << result.complete
            << ",\"pixel_bytes\":" << result.pixels << ",\"pixel_digest\":" << result.digest
            << ",\"allocation_calls\":" << stats.calls << ",\"allocation_failures\":" << stats.denied
            << ",\"allocation_peak\":" << stats.peak << ",\"allocation_largest\":" << stats.largest
            << ",\"allocation_live_after\":" << stats.live << ",\"ceiling_exceeded\":" << stats.exceeded << "}\n";
        events.flush(); ++cases;
        Require(before == Digest(bytes), "codec changed immutable input");
        Require(!stats.exceeded && stats.live == 0, "codec exceeded allocation ceiling or retained an allocation");
        if (failAt) Require(stats.denied == 1, "requested allocation-failure position was not exercised");
        return {result, stats};
    }
};

std::vector<Seed> Seeds() {
    std::vector<Seed> seeds{
        {"bmp", Route::foundation, p51::bmp()}, {"png", Route::foundation, p51::png()},
        {"apng-poster", Route::foundation, p51::png(true, true)},
        {"gif", Route::foundation, p51::gif()}, {"jpeg", Route::foundation, p51::jpeg()},
        {"jpeg-progressive", Route::foundation, p51::jpeg(true)},
        {"tiff-II-pages", Route::tiff, p51::tiff(2)},
        {"tiff-MM-pages", Route::tiff, p51::tiff(2, false, false)},
        {"bigtiff-II", Route::tiff, p51::tiff(2, true)},
        {"bigtiff-MM", Route::tiff, p51::tiff(2, true, false)},
        {"webp", Route::foundation, p51::webp()},
        {"webp-animation", Route::foundation, p51::webp(true)}};
    for (unsigned variant = 0; variant < 4; ++variant) {
        p53::Fixture f; f.version = variant >= 2 ? 2 : 1;
        f.compression = variant; f.depth = variant == 2 ? 16 : 8; f.build();
        seeds.push_back({"psd-psb-compression" + std::to_string(variant), Route::psd, std::move(f.bytes)});
    }
    return seeds;
}

std::vector<Seed> LargeDimensions() {
    auto seeds = Seeds();
    std::vector<Seed> large;
    auto add = [&](std::size_t index) -> Bytes& {
        large.push_back(seeds.at(index)); large.back().name += "-30000x30000"; return large.back().bytes;
    };
    auto& bmp = add(0); p51::set(bmp, 18, 30000, 4); p51::set(bmp, 22, 30000, 4);
    auto& png = add(1); p51::set(png, 16, 30000, 4, false); p51::set(png, 20, 30000, 4, false);
    Bytes crcbytes(png.begin() + 12, png.begin() + 29); p51::set(png, 29, p51::crc(crcbytes, 0), 4, false);
    auto& gif = add(3); p51::set(gif, 6, 30000, 2); p51::set(gif, 8, 30000, 2);
    auto& jpeg = add(4);
    for (std::size_t at = 0; at + 9 < jpeg.size(); ++at) if (jpeg[at] == 255 && jpeg[at + 1] == 192) {
        p51::set(jpeg, at + 5, 30000, 2, false); p51::set(jpeg, at + 7, 30000, 2, false); break;
    }
    auto& tiff = add(6); p51::set(tiff, 18, 30000, 4); p51::set(tiff, 30, 30000, 4);
    auto& webp = add(11);
    for (std::size_t at = 0; at + 18 <= webp.size(); ++at) if (webp[at] == 'V' && webp[at + 1] == 'P' &&
            webp[at + 2] == '8' && webp[at + 3] == 'X') {
        p51::set(webp, at + 12, 29999, 3); p51::set(webp, at + 15, 29999, 3); break;
    }
    for (std::size_t index : {12u, 14u}) {
        auto& psd = add(index); p53::set(psd, 14, 30000, 4); p53::set(psd, 18, 30000, 4);
    }
    return large;
}

std::uint32_t Next(std::uint32_t& state) {
    state ^= state << 13; state ^= state >> 17; state ^= state << 5; return state;
}
int Run(const std::filesystem::path& root) {
    Harness harness(root);
    auto seeds = Seeds();
    std::uint32_t random = 0x1869c0deu;
    for (const auto& seed : seeds) {
        const auto [baseline, stats] = harness.Check(seed, "baseline", 0, seed.bytes);
        Require(baseline.complete, "independent positive seed is not fully decoded");
        Require(stats.calls < 4096, "unexpected positive-seed allocation count");
        for (std::size_t fail = 1; fail <= stats.calls; ++fail) {
            const auto [observed, fault] = harness.Check(seed, "allocation-failure", fail, seed.bytes, fail);
            Require(!observed.complete || observed.Values() == baseline.Values(), "allocation recovery invented a different complete raster");
            ++harness.failures;
        }
        for (unsigned iteration = 0; iteration < 512; ++iteration) {
            Bytes bytes = seed.bytes;
            const auto choice = Next(random) % 4;
            const auto at = Next(random) % bytes.size();
            if (choice == 0) bytes[at] ^= static_cast<std::uint8_t>(1u << (Next(random) % 8));
            else if (choice == 1) bytes[at] = static_cast<std::uint8_t>(Next(random));
            else if (choice == 2) bytes.resize(at);
            else for (unsigned i = 0, n = 1 + Next(random) % 8; i < n; ++i)
                bytes.push_back(static_cast<std::uint8_t>(Next(random)));
            const auto first = harness.Check(seed, "mutation", iteration, bytes).first;
            const auto second = harness.Check(seed, "determinism-repeat", iteration, bytes).first;
            Require(first.Values() == second.Values(), "identical mutation produced nondeterministic evidence");
            ++harness.mutations;
        }
    }
    for (const auto& seed : LargeDimensions()) {
        const auto result = harness.Check(seed, "dimension-bound", 0, seed.bytes).first;
        Require(!result.complete && !result.attempted, "30k dimensions reached entropy/raster allocation");
        ++harness.dimensions;
    }
    std::ofstream summary(root / "summary.json", std::ios::binary);
    summary << "{\"status\":\"PASS_BOUNDED_CODEC_PROBES\",\"seeds\":" << seeds.size()
        << ",\"mutations\":" << harness.mutations << ",\"allocation_failure_positions\":" << harness.failures
        << ",\"dimension_bounds\":" << harness.dimensions << ",\"complete_calls\":" << harness.cases
        << ",\"observed_peak_allocated_bytes\":" << harness.peak << ",\"largest_allocation_bytes\":" << harness.largest
        << ",\"allocation_ceiling_bytes\":" << allocation::Ceiling
        << ",\"seed\":" << 0x1869c0deu << ",\"bounded_mutation_properties_only\":true}\n";
    Require(static_cast<bool>(summary), "cannot write bounded-codec summary");
    return 0;
}
}
#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try { Require(argc == 2, "owned output directory required"); return Run(argv[1]); }
    catch (const std::exception& error) { allocation::state.active = false; std::cerr << error.what() << '\n'; return 1; }
}
