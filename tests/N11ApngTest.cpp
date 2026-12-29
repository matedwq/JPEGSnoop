// Probe the production validation path. Export complete per-frame observations
// for byte comparison against independently composed Python fixtures.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_codecs/ApngPlayback.h"
#include "../source/native_codecs/upstream/png.hpp"
#include <optional>
#include "P51Report.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <utility>

namespace {
namespace fs = std::filesystem;
namespace app = jpegsnoop::app;
namespace nc = jpegsnoop::codecs;
using Bytes = std::vector<std::uint8_t>;
using View = std::span<const std::uint8_t>;

void check(bool condition, const char* why) {
    if (!condition) throw std::logic_error(why);
}

Bytes read(const fs::path& file) {
    std::ifstream input(file, std::ios::binary);
    check(input.good(), "missing input");
    return Bytes(std::istreambuf_iterator<char>(input), {});
}

class Capture final : public cpv::ApngFrameSink {
    std::optional<cpv::ApngCanvas> screen_;
    std::ofstream raw_;
    void word(std::uint32_t value) {
        for (int shift = 0; shift < 32; shift += 8)
            raw_.put(static_cast<char>((value >> shift) & 255u));
    }
    void write(View pixels) {
        raw_.write(reinterpret_cast<const char*>(pixels.data()), static_cast<std::streamsize>(pixels.size()));
    }
    void start(const cpv::Apng& a) {
        check(a.frames.empty() && a.poster.pixels.empty(), "streaming retained images");
        if (!screen_) {
            screen_.emplace(a.width, a.height);
            word(a.width); word(a.height); word(a.plays); word(a.default_is_frame ? 0u : 1u);
        }
    }
public:
    Bytes poster;
    std::vector<Bytes> canvases;
    explicit Capture(const fs::path& path) : raw_(path, std::ios::binary) {
        check(raw_.good(), "open APNG capture");
    }
    void on_poster(const cpv::Apng& a, const cpv::Image& image) override {
        check(!screen_ && !a.default_is_frame && image.width == a.width && image.height == a.height,
              "invalid poster");
        start(a);
        write(image.pixels);
        poster = image.pixels;
    }
    void on_frame(const cpv::Apng& a, const cpv::ApngFrame& f) override {
        start(a);
        check(a.default_is_frame == poster.empty(), "poster order");
        const auto& image = screen_->show(f);
        check(image.width == a.width && image.height == a.height, "wrong canvas dimensions");
        word(f.x); word(f.y); word(f.image.width); word(f.image.height);
        word(f.delay_num); word(f.delay_den);
        word(static_cast<unsigned>(f.dispose)); word(static_cast<unsigned>(f.blend));
        write(f.image.pixels);
        write(image.pixels);
        canvases.push_back(image.pixels);
    }
    void finish() {
        raw_.close();
        check(raw_.good(), "write frame capture");
    }
};

// Compare the aggregate API and the production play state with the streaming
// observations. Include the held final frame and a bounded prefix of long plays.
void playback(View file, const Capture& capture) {
    const auto a = cpv::decode_apng(file);
    check(a.poster.pixels == capture.poster && !a.frames.empty() && a.frames.size() == capture.canvases.size(),
          "different aggregate result");
    const auto count = static_cast<std::uint32_t>(a.frames.size());
    nc::detail::ApngPlayback player(a.width, a.height, count, a.plays);
    const auto reject = [&](std::uint32_t index) {
        const auto before = player.image().pixels;
        try { (void)player.show(index, a.frames.front()); }
        catch (const std::logic_error&) {
            check(before == player.image().pixels, "rejected advance changed visible frame");
            return;
        }
        throw std::logic_error("out of order or excess play accepted");
    };
    reject(1);
    for (unsigned pass = 1; pass <= 3; ++pass) {
        for (std::uint32_t index = 0; index < count; ++index) {
            check(!player.finished() && player.completed_plays() == pass - 1, "wrong play count");
            check(player.show(index, a.frames[index]).pixels == capture.canvases[index],
                  "playback canvas, order or reset");
        }
        check(player.completed_plays() == pass && player.finished() == (a.plays == pass),
              "wrong final play");
        if (player.finished()) {
            reject(0);
            check(player.image().pixels == capture.canvases.back(), "last frame not held");
            return;
        }
    }
    check(a.plays == 0 || a.plays > 3, "missed animation end");
}

void limits(View file, const nc::Result& result) {
    nc::Options exact;
    exact.limits = {file.size(), std::uint64_t(result.width) * result.height * 4,
        result.decoded_pixel_bytes, result.composited_pixel_bytes, result.coverage.expected_frames};
    check(nc::validate(file, exact).complete(), "exact budget rejected");
    for (unsigned i = 0; i < 5; ++i) {
        auto lower = exact;
        if (i == 0) --lower.limits.input_bytes;
        if (i == 1) --lower.limits.frame_bytes;
        if (i == 2) --lower.limits.retained_animation_bytes;
        if (i == 3) --lower.limits.composited_bytes;
        if (i == 4 && --lower.limits.frames == 0) continue;
        const auto r = nc::validate(file, lower);
        check(!r.decode_attempted && r.status == nc::Status::CODEC_UNAVAILABLE &&
              r.reason == nc::Reason::LIMIT_EXCEEDED, "reduced budget ignored");
    }
}

void probe(fs::path path, app::ImageValidation& service, std::ostream& log) {
    const auto file = read(path);
    unsigned calls = 0;
    const auto observed = service.Verify(app::Wide(path.c_str()), app::ValidationRoute::apng, [&] {
        ++calls;
        return "ORIGINAL";
    });
    const auto& r = observed.native.evidence;
    const bool complete = r.complete();
    check(observed.native.admitted && observed.route == app::ValidationRoute::apng &&
          (r.format == nc::Format::APNG || (!complete && r.format == nc::Format::PNG)), "wrong route");
    check(calls == (complete ? 0u : 1u) && observed.usedFallback == !complete &&
          observed.status == (complete ? "DECODE_OK" : "ORIGINAL"), "fallback count or outcome");
    check(observed.SelectedVerifier() == (complete ? app::VerifierPath::native :
          app::RouteInfo(observed.route).original), "wrong verifier");
    check(app::HasCompletePixelEvidence(r) == complete, "contradictory pixel evidence");
    using Policy = app::ImageValidation;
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
              r.format == nc::Format::APNG && header.coverage.expected_frames == r.coverage.expected_frames &&
              header.coverage.poster_present == r.coverage.poster_present && !header.coverage.poster_decoded &&
              r.coverage.container_extent_known && r.coverage.container_bytes <= file.size(), "preflight mismatch");
        const auto object = View(file).first(static_cast<std::size_t>(r.coverage.container_bytes));
        auto output = path;
        Capture capture(output.replace_extension(".frames"));
        bool finished = false;
        try {
            cpv::visit_apng(object, capture);
            finished = true;
        } catch (const cpv::PngRasterError&) {
            check(r.reason == nc::Reason::MALFORMED_STRUCTURE, "raster error misclassified");
        } catch (const std::runtime_error&) {
            check(r.reason == nc::Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "unexpected decoder error");
        }
        capture.finish();
        check(finished == (complete || r.reason == nc::Reason::PARTIAL_IMAGE_COVERAGE) &&
              capture.poster.empty() == !r.coverage.poster_decoded &&
              capture.canvases.size() == r.coverage.decoded_frames &&
              capture.canvases.size() == r.coverage.composited_frames, "partial frames lost");
        if (finished) playback(object, capture);
    } else {
        check(header.status == r.status && header.reason == r.reason, "preflight error mismatch");
    }
    std::size_t prefixes = 0;
    if (complete) {
        check(cpv::has_apng_control(file), "APNG not identified");
        limits(file, r);
        for (std::size_t n = file.size() <= 4096 ? 0 : file.size() - 1; n < file.size(); ++n) {
            const auto shortFile = nc::validate(View(file).first(n));
            check(!shortFile.complete() && !shortFile.decode_attempted, "truncated APNG admitted");
            ++prefixes;
        }
    }
    check(file == read(path), "input modified");
    log << "{\"name\":";
    p51::quoted(log, path.stem().string());
    log << ",\"fallback_calls\":" << calls << ",\"prefixes\":" << prefixes << ",\"result\":";
    p51::report(log, r);
    log << "}\n";
}

int run(const fs::path& root) {
    std::vector<fs::path> files;
    for (const auto& file : fs::directory_iterator(root))
        if (file.path().extension() == ".apng") files.push_back(file.path());
    check(!files.empty(), "empty fixture set");
    std::sort(files.begin(), files.end());
    app::ImageValidation service;
    std::ofstream log(root.parent_path() / "results.jsonl", std::ios::binary);
    for (const auto& path : files) {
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
