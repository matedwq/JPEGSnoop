// N1.2. Capture the bounded native SOF0 API directly, without a system codec.
#include "../source/native_codecs/BaselineJpeg.h"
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

void budgets(View file, const nc::BaselineJpeg& image) {
    nc::Options exact;
    exact.limits.input_bytes = file.size();
    exact.limits.frame_bytes = exact.limits.composited_bytes = image.pixels.size();
    const auto equal = nc::decode_baseline_jpeg(file, exact);
    check(equal.pixels == image.pixels && report(equal.evidence) == report(image.evidence), "exact budget");
    for (unsigned i = 0; i < 3; ++i) {
        auto lower = exact;
        if (i == 0) --lower.limits.input_bytes;
        if (i == 1) --lower.limits.frame_bytes;
        if (i == 2) --lower.limits.composited_bytes;
        const auto rejected = nc::decode_baseline_jpeg(file, lower);
        check(rejected.evidence.status == nc::Status::CODEC_UNAVAILABLE &&
              rejected.evidence.reason == nc::Reason::LIMIT_EXCEEDED && !rejected.evidence.decode_attempted &&
              rejected.pixels.empty(), "short budget");
    }
}

void profiles() {
    // The general validator retains its wider coverage. These inputs must
    // never be reported as Baseline or decoded through the new entry point.
    auto extended = p51::jpeg();
    extended[72] = 193;
    for (const auto& sample : {extended, p51::jpeg(true), p51::png()}) {
        check(nc::validate(sample).complete(), "existing profile");
        const auto result = nc::decode_baseline_jpeg(sample);
        check(!result.evidence.decode_attempted && result.pixels.empty() &&
              result.evidence.status == nc::Status::CODEC_UNAVAILABLE &&
              result.evidence.reason == nc::Reason::UNSUPPORTED_VARIANT, "baseline profile isolation");
    }
}

void probe(fs::path path, std::ostream& out) {
    std::ifstream in(path, std::ios::binary);
    check(in.good(), "missing fixture");
    const std::vector<std::uint8_t> bytes(std::istreambuf_iterator<char>(in), {});
    const View file(bytes);
    const auto image = nc::decode_baseline_jpeg(file);
    const auto& r = image.evidence;
    check(r.format == nc::Format::JPEG && report(nc::validate(file)) == report(r), "validator disagreement");
    check(jpegsnoop::app::HasCompletePixelEvidence(r) == r.complete(), "coverage gate");
    check(r.complete() == !image.pixels.empty(), "partial raster escaped");
    nc::Options structure;
    structure.decode_pixels = false;
    const auto inspected = nc::decode_baseline_jpeg(file, structure);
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
        budgets(file, image);
        for (std::size_t n = file.size() <= 2048 ? 0 : file.size() - 1; n < file.size(); ++n) {
            const auto truncated = nc::decode_baseline_jpeg(file.first(n));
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
    out << ",\"prefixes\":" << prefixes << ",\"result\":" << report(r) << "}\n";
}

int run(const fs::path& root) {
    profiles();
    std::vector<fs::path> paths;
    for (const auto& f : fs::directory_iterator(root))
        if (f.path().extension() == ".jpeg") paths.push_back(f.path());
    check(!paths.empty(), "empty fixture set");
    std::sort(paths.begin(), paths.end());
    std::ofstream log(root.parent_path() / "results.jsonl", std::ios::binary);
    for (const auto& path : paths) {
        try { probe(path, log); }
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
