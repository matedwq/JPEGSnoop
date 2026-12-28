// Probe the production validation path. Export complete per-frame observations
// for byte comparison against independently composed Python fixtures.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_codecs/upstream/gif_playback.hpp"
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

class Capture final : public cpv::GifFrameSink {
    std::optional<cpv::GifCanvas> screen_;
    std::ofstream raw_;
    void word(std::uint32_t value) {
        for (int shift = 0; shift < 32; shift += 8)
            raw_.put(static_cast<char>((value >> shift) & 255u));
    }
    void write(View pixels) {
        raw_.write(reinterpret_cast<const char*>(pixels.data()), static_cast<std::streamsize>(pixels.size()));
    }
public:
    std::vector<Bytes> canvases;
    explicit Capture(const fs::path& path) : raw_(path, std::ios::binary) {
        check(raw_.good(), "open frame capture");
    }
    void on_frame(const cpv::Gif& g) override {
        check(g.frames.size() == 1, "expected a single borrowed frame");
        const auto& f = g.frames.front();
        if (!screen_) screen_.emplace(g);
        const auto& image = screen_->show(f);
        check(image.width == g.width && image.height == g.height, "wrong canvas dimensions");
        word(g.width); word(g.height); word(f.x); word(f.y);
        word(f.image.width); word(f.image.height); word(f.delay_cs);
        word(static_cast<unsigned>(f.dispose)); word(f.user_input ? 1u : 0u);
        word(f.transparent_index ? *f.transparent_index : UINT32_MAX);
        word(g.loop_count ? *g.loop_count : UINT32_MAX);
        word(g.background.has_value() ? 1u : 0u);
        write(g.background.value_or(std::array<std::uint8_t, 4>{}));
        write(f.image.pixels);
        write(image.pixels);
        canvases.push_back(image.pixels);
    }
    void finish() {
        raw_.close();
        check(raw_.good(), "write frame capture");
    }
};

void playback(View file, const std::vector<Bytes>& shown) {
    auto decoded = cpv::decode_gif(file);
    check(!shown.empty() && decoded.frames.size() == shown.size(), "aggregate count");
    const auto repeats = decoded.loop_count;
    std::vector<unsigned> delays;
    for (const auto& frame : decoded.frames)
        delays.push_back(frame.delay_cs < 2 ? 100u : 10u * frame.delay_cs);
    cpv::GifPlayback player(std::move(decoded));
    const bool single = shown.size() == 1;
    for (unsigned pass = 0; pass < 3; ++pass) {
        for (std::size_t i = 0; i < shown.size(); ++i) {
            check(player.index() == i && player.image().pixels == shown[i] &&
                  player.delay_ms() == delays[i] && player.completed_plays() == pass &&
                  player.finished() == single, "wrong playback frame, timing or loop reset");
            const bool end = single || (i + 1 == shown.size() &&
                (!repeats || (*repeats && pass == *repeats)));
            if (end) {
                check(!player.advance() && player.finished() && !player.advance() &&
                      player.completed_plays() == (single ? 0u : pass + 1) &&
                      player.image().pixels == shown.back(), "wrong final frame");
                return;
            }
            check(player.advance(), "early animation end");
        }
    }
    check(repeats && (*repeats == 0 || *repeats >= 3) && player.index() == 0 &&
          player.completed_plays() == 3 && player.image().pixels == shown.front() &&
          !player.finished(), "bounded loop check");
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
    const auto observed = service.Verify(app::Wide(path.c_str()), app::ValidationFamily::gif, [&] {
        ++calls;
        return "ORIGINAL";
    });
    const auto& r = observed.native.evidence;
    const bool complete = r.complete();
    check(observed.native.admitted && r.format == nc::Format::GIF, "wrong route");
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
              header.coverage.expected_frames == r.coverage.expected_frames &&
              r.coverage.container_extent_known && r.coverage.container_bytes <= file.size(), "preflight mismatch");
        const auto object = View(file).first(static_cast<std::size_t>(r.coverage.container_bytes));
        auto output = path;
        Capture capture(output.replace_extension(".frames"));
        bool finished = false;
        try {
            cpv::visit_gif(object, capture);
            finished = true;
        } catch (const cpv::GifDataAfterEnd&) {
            check(r.reason == nc::Reason::MALFORMED_STRUCTURE, "excess data misclassified");
        } catch (const std::runtime_error&) {
            check(r.reason == nc::Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "unexpected decoder error");
        }
        capture.finish();
        check(finished == (complete || r.reason == nc::Reason::PARTIAL_IMAGE_COVERAGE) &&
              capture.canvases.size() == r.coverage.decoded_frames &&
              capture.canvases.size() == r.coverage.composited_frames, "partial frames lost");
        if (finished) playback(object, capture.canvases);
    } else {
        check(header.status == r.status && header.reason == r.reason, "preflight error mismatch");
    }
    std::size_t prefixes = 0;
    if (complete) {
        limits(file, r);
        for (std::size_t n = file.size() <= 2048 ? 0 : file.size() - 1; n < file.size(); ++n) {
            const auto shortFile = nc::validate(View(file).first(n));
            check(!shortFile.complete() && !shortFile.decode_attempted, "truncated GIF admitted");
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
        if (file.path().extension() == ".gif") files.push_back(file.path());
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
