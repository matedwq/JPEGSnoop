// N1.2. Capture the bounded native JPEG APIs directly, without a system codec.
#include "../source/native_codecs/BaselineJpeg.h"
#include "../source/native_codecs/CmykJpeg.h"
#include "../source/native_codecs/Jpeg.h"
#include "../source/native_codecs/ProgressiveJpeg.h"
#include "../source/native_app/ValidationEvidence.h"
#include "P51Fixtures.h"
#include "P51Report.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <sstream>
#include <stdexcept>

namespace {
namespace fs = std::filesystem;
namespace nc = jpegsnoop::codecs;
using View = std::span<const std::uint8_t>;

void check(bool condition, const char* why) {
    if (!condition) throw std::logic_error(why);
}

std::string report(const nc::Result& result) {
    std::ostringstream stream;
    p51::report(stream, result);
    return stream.str();
}

template<auto decode, class Image>
void budgets(View file, const Image& image) {
    nc::Options exact;
    exact.limits.input_bytes = file.size();
    exact.limits.frame_bytes = exact.limits.composited_bytes = image.pixels.size();
    const auto equal = decode(file, exact);
    check(equal.pixels == image.pixels && report(equal.evidence) == report(image.evidence), "exact budget");
    if constexpr (requires { image.scans; }) check(equal.scans == image.scans, "bounded scan count");
    for (unsigned i = 0; i < 3; ++i) {
        auto lower = exact;
        if (i == 0) --lower.limits.input_bytes;
        if (i == 1) --lower.limits.frame_bytes;
        if (i == 2) --lower.limits.composited_bytes;
        const auto rejected = decode(file, lower);
        if constexpr (requires { image.scans; }) check(!rejected.scans, "short budget exposed scans");
        check(rejected.evidence.status == nc::Status::CODEC_UNAVAILABLE &&
              rejected.evidence.reason == nc::Reason::LIMIT_EXCEEDED && !rejected.evidence.decode_attempted &&
              rejected.pixels.empty(), "short budget");
    }
}

void profiles() {
    // The general validator retains its wider coverage. These inputs must
    // never be decoded through a mismatched process-specific entry point.
    auto extended = p51::jpeg();
    extended[72] = 193;
    for (const auto& sample : {extended, p51::jpeg(), p51::jpeg(true)}) {
        const auto decoded = nc::decode_jpeg(sample);
        check(decoded.evidence.complete() && decoded.scans && !decoded.pixels.empty(), "JPEG profile");
    }
    const auto other = nc::decode_jpeg(p51::png());
    check(!other.evidence.decode_attempted && other.pixels.empty() && !other.scans &&
          other.evidence.reason == nc::Reason::UNSUPPORTED_VARIANT, "JPEG profile isolation");
    for (const auto& sample : {extended, p51::jpeg(true), p51::png()}) {
        check(nc::validate(sample).complete(), "existing profile");
        const auto result = nc::decode_baseline_jpeg(sample);
        check(!result.evidence.decode_attempted && result.pixels.empty() &&
              result.evidence.status == nc::Status::CODEC_UNAVAILABLE &&
              result.evidence.reason == nc::Reason::UNSUPPORTED_VARIANT, "baseline profile isolation");
    }
    for (const auto& sample : {extended, p51::jpeg(), p51::png()}) {
        check(nc::validate(sample).complete(), "existing profile");
        const auto result = nc::decode_progressive_jpeg(sample);
        check(!result.evidence.decode_attempted && result.pixels.empty() && !result.scans &&
              result.evidence.status == nc::Status::CODEC_UNAVAILABLE &&
              result.evidence.reason == nc::Reason::UNSUPPORTED_VARIANT, "progressive profile isolation");
    }
    for (const auto& sample : {extended, p51::jpeg(), p51::jpeg(true), p51::png()}) {
        const auto result = nc::decode_cmyk_jpeg(sample);
        check(!result.evidence.decode_attempted && result.pixels.empty() && !result.scans &&
              result.evidence.status == nc::Status::CODEC_UNAVAILABLE &&
              result.evidence.reason == nc::Reason::UNSUPPORTED_VARIANT, "four-component profile isolation");
    }
}

template<auto decode>
void probe(fs::path path, std::ostream& out) {
    std::ifstream in(path, std::ios::binary);
    check(in.good(), "missing fixture");
    const std::vector<std::uint8_t> bytes(std::istreambuf_iterator<char>(in), {});
    const View file(bytes);
    const auto image = decode(file, {});
    const auto& r = image.evidence;
    check(r.format == nc::Format::JPEG && report(nc::validate(file)) == report(r), "validator disagreement");
    const auto general = nc::decode_jpeg(file);
    check(report(general.evidence) == report(r) && general.pixels == image.pixels, "general JPEG API");
    if constexpr (requires { image.scans; }) check(general.scans == image.scans, "general scan count");
    check(jpegsnoop::app::HasCompletePixelEvidence(r) == r.complete(), "coverage gate");
    check(r.complete() == !image.pixels.empty(), "partial raster escaped");
    nc::Options structure;
    structure.decode_pixels = false;
    const auto inspected = decode(file, structure);
    if constexpr (requires { image.scans; }) {
        check(!inspected.scans && r.complete() == (image.scans > 0), "scan count escaped");
    }
    const auto& header = inspected.evidence;
    check(!header.decode_attempted && !header.complete() && inspected.pixels.empty() &&
          !header.decoded_pixel_bytes && !header.composited_pixel_bytes, "structure decoded pixels");
    if (r.decode_attempted) {
        check(header.status == nc::Status::STRUCTURE_ONLY && header.reason == nc::Reason::STRUCTURE_REQUESTED &&
              header.width == r.width && header.height == r.height && header.coverage.expected_frames == 1 &&
              header.coverage.container_bytes == r.coverage.container_bytes, "preflight disagreement");
    } else {
        check(report(header) == report(r), "preflight error disagreement");
    }
    std::size_t prefixes = 0;
    const auto name = path.stem().string();
    if (r.complete()) {
        if (path.extension() == ".extended" && !name.starts_with("dnl-")) {
            const auto baseline = nc::decode_baseline_jpeg(file);
            const auto progressive = nc::decode_progressive_jpeg(file);
            const auto cmyk = nc::decode_cmyk_jpeg(file);
            for (const auto* other : {&baseline.evidence, &progressive.evidence, &cmyk.evidence})
                check(!other->decode_attempted && other->status == nc::Status::CODEC_UNAVAILABLE &&
                      other->reason == nc::Reason::UNSUPPORTED_VARIANT, "extended profile isolation");
            check(baseline.pixels.empty() && progressive.pixels.empty() && cmyk.pixels.empty() &&
                  !progressive.scans && !cmyk.scans, "extended raster escaped");
        }
        if (path.extension() == ".cmyk") {
            const auto baseline = nc::decode_baseline_jpeg(file);
            const auto progressive = nc::decode_progressive_jpeg(file);
            for (const auto* other : {&baseline.evidence, &progressive.evidence})
                check(!other->decode_attempted && other->status == nc::Status::CODEC_UNAVAILABLE &&
                      other->reason == nc::Reason::UNSUPPORTED_VARIANT, "CMYK profile isolation");
            check(baseline.pixels.empty() && progressive.pixels.empty() && !progressive.scans, "CMYK raster escaped");
        }
        budgets<decode>(file, image);
        for (std::size_t n = file.size() <= 2048 ? 0 : file.size() - 1; n < file.size(); ++n) {
            const auto truncated = decode(file.first(n), {});
            if constexpr (requires { image.scans; }) check(!truncated.scans, "truncated scan count");
            check(!truncated.evidence.complete() && truncated.pixels.empty() &&
                  !truncated.evidence.coverage.decoded_frames, "accepted truncation");
            ++prefixes;
        }
        std::ofstream raw(path.replace_extension(".bgra"), std::ios::binary);
        raw.write(reinterpret_cast<const char*>(image.pixels.data()),
                  static_cast<std::streamsize>(image.pixels.size()));
        raw.close();
        check(raw.good(), "raster write failure");
    }
    out << "{\"name\":";
    p51::quoted(out, name);
    if constexpr (requires { image.scans; }) out << ",\"scans\":" << image.scans;
    out << ",\"prefixes\":" << prefixes << ",\"result\":" << report(r) << "}\n";
}

int run(const fs::path& root) {
    profiles();
    std::vector<fs::path> paths;
    for (const auto& f : fs::directory_iterator(root))
        if (f.path().extension() == ".jpeg" || f.path().extension() == ".progressive" ||
            f.path().extension() == ".cmyk" || f.path().extension() == ".extended") paths.push_back(f.path());
    check(!paths.empty(), "empty fixture set");
    std::sort(paths.begin(), paths.end());
    std::ofstream log(root.parent_path() / "results.jsonl", std::ios::binary);
    for (const auto& path : paths) {
        try {
            if (path.extension() == ".jpeg") probe<nc::decode_baseline_jpeg>(path, log);
            else if (path.extension() == ".extended") probe<nc::decode_jpeg>(path, log);
            else if (path.extension() == ".cmyk") probe<nc::decode_cmyk_jpeg>(path, log);
            else probe<nc::decode_progressive_jpeg>(path, log);
        }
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
