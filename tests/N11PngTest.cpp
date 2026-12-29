// N1.1 PNG. Observe the same service and codec as Batch. Save all bytes of
// successful rasters for independent comparison, including RGB under alpha 0.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_codecs/upstream/png.hpp"
#include "P51Report.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <vector>

namespace {
namespace fs = std::filesystem;
namespace app = jpegsnoop::app;
namespace nc = jpegsnoop::codecs;
using Bytes = std::vector<std::uint8_t>;
using View = std::span<const std::uint8_t>;

void check(bool condition, const char* why) {
    if (!condition) throw std::logic_error(why);
}

Bytes read(const fs::path& path) {
    std::ifstream in(path, std::ios::binary);
    check(in.good(), "missing fixture");
    return Bytes(std::istreambuf_iterator<char>(in), {});
}

void budgets(View file, const nc::Result& r) {
    nc::Options exact;
    exact.limits.input_bytes = file.size();
    exact.limits.frame_bytes = exact.limits.composited_bytes = std::uint64_t(r.width) * r.height * 4;
    const auto bounded = nc::validate(file, exact);
    check(bounded.complete() && bounded.rectangle_digest == r.rectangle_digest, "exact budget");
    for (unsigned i = 0; i < 3; ++i) {
        auto lower = exact;
        if (i == 0) --lower.limits.input_bytes;
        if (i == 1) --lower.limits.frame_bytes;
        if (i == 2) --lower.limits.composited_bytes;
        const auto rejected = nc::validate(file, lower);
        check(rejected.status == nc::Status::CODEC_UNAVAILABLE &&
              rejected.reason == nc::Reason::LIMIT_EXCEEDED && !rejected.decode_attempted, "short budget");
    }
}

void capture(fs::path path, View bytes, const nc::Result& r) {
    check(r.coverage.container_extent_known && r.coverage.container_bytes <= bytes.size(), "invalid extent");
    auto object = bytes.first(static_cast<std::size_t>(r.coverage.container_bytes));
    try {
        const auto image = cpv::decode_png(object);
        check(r.complete() || r.reason == nc::Reason::PARTIAL_IMAGE_COVERAGE, "unexpected raster");
        check(image.width == r.width && image.height == r.height &&
              image.pixels.size() == std::uint64_t(r.width) * r.height * 4, "raster dimensions");
        std::ofstream out(path.replace_extension(".bgra"), std::ios::binary);
        out.write(reinterpret_cast<const char*>(image.pixels.data()),
                  static_cast<std::streamsize>(image.pixels.size()));
        out.close();
        check(out.good(), "write raster");
    } catch (const cpv::PngRasterError& e) {
        check(r.reason == nc::Reason::MALFORMED_STRUCTURE &&
              std::string_view(r.diagnostic.data()) == e.what(), "misclassified PNG raster error");
    } catch (const std::runtime_error&) {
        check(r.reason == nc::Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "unexpected PNG decode error");
    }
}

void probe(const fs::path& path, app::ImageValidation& service, std::ostream& out) {
    using Policy = app::ImageValidation;
    const auto file = read(path);
    unsigned calls = 0;
    const auto observed = service.Verify(app::Wide(path.c_str()), app::ValidationFamily::png, [&] {
        ++calls;
        return "ORIGINAL";
    });
    const auto& r = observed.native.evidence;
    check(observed.native.admitted && r.format == nc::Format::PNG, "PNG route");
    check(app::HasCompletePixelEvidence(r) == r.complete(), "coverage gate");
    check(calls == (r.complete() ? 0u : 1u) && observed.usedFallback == !r.complete() &&
          observed.status == (r.complete() ? "DECODE_OK" : "ORIGINAL"), "fallback count or outcome");
    check(observed.SelectedVerifier() == (r.complete() ? app::VerifierPath::native :
          app::RouteInfo(observed.route).original), "verifier identity");

    nc::Options structure;
    structure.decode_pixels = false;
    structure.limits = {Policy::InputLimit, Policy::RasterLimit, Policy::RetainedAnimationLimit,
                        Policy::RasterWorkLimit, Policy::FrameLimit};
    const auto header = nc::validate(file, structure);
    check(!header.decode_attempted && !header.complete() && !header.decoded_pixel_bytes &&
          !header.composited_pixel_bytes && !header.coverage.decoded_frames &&
          !header.coverage.composited_frames, "structure request decoded pixels");
    if (r.decode_attempted) {
        check(header.status == nc::Status::STRUCTURE_ONLY && header.reason == nc::Reason::STRUCTURE_REQUESTED &&
              header.coverage.expected_frames == 1 && header.coverage.container_bytes == r.coverage.container_bytes,
              "preflight disagreement");
        capture(path, file, r);
    } else {
        check(header.status == r.status && header.reason == r.reason, "preflight error disagreement");
    }
    std::size_t prefixes = 0;
    if (r.complete()) {
        budgets(file, r);
        for (std::size_t n = file.size() <= 2048 ? 0 : file.size() - 1; n < file.size(); ++n) {
            const auto truncated = nc::validate(View(file).first(n));
            check(!truncated.complete() && !truncated.decode_attempted, "truncated PNG admitted");
            ++prefixes;
        }
    }
    check(file == read(path), "input changed");
    // The codec's larger raster cap lets tests isolate the separate filtered
    // byte limit without actually inflating a large image.
    structure.limits = {};
    const auto library = nc::validate(file, structure);
    check(!library.decode_attempted && !library.complete(), "library header request decoded pixels");
    out << "{\"name\":";
    p51::quoted(out, path.stem().string());
    out << ",\"fallback_calls\":" << calls << ",\"prefixes\":" << prefixes << ",\"library_preflight\":";
    p51::quoted(out, nc::name(library.reason));
    out << ",\"result\":";
    p51::report(out, r);
    out << "}\n";
}

int run(const fs::path& root) {
    std::vector<fs::path> paths;
    for (const auto& file : fs::directory_iterator(root))
        if (file.path().extension() == ".png") paths.push_back(file.path());
    check(!paths.empty(), "empty fixture set");
    std::sort(paths.begin(), paths.end());
    app::ImageValidation service;
    std::ofstream log(root.parent_path() / "results.jsonl", std::ios::binary);
    for (const auto& path : paths) {
        try { probe(path, service, log); }
        catch (...) { std::cerr << "fixture " << path << '\n'; throw; }
    }
    log.close();
    check(log.good(), "result write failure");
    return 0;
}
}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
        check(argc == 2, "expected a fixture directory");
        return run(fs::absolute(argv[1]));
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
