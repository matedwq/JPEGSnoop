// Probe the production validation path. Export complete per-frame observations
// for byte comparison against independently composed Python fixtures.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_codecs/Webp.h"
#include "../source/native_codecs/upstream/webp_vp8.hpp"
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

class Capture final : public nc::WebpSink {
    std::ofstream raw_;
    View file_;
    void word(std::uint32_t value) {
        for (int shift = 0; shift < 32; shift += 8)
            raw_.put(static_cast<char>((value >> shift) & 255u));
    }
    void range(cpv::WebpRange r) {
        word(static_cast<std::uint32_t>(r.offset));
        word(static_cast<std::uint32_t>(r.size));
    }
    void write(View bytes) {
        raw_.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    }
public:
    std::size_t count{};
    Capture(const fs::path& path, View input) : raw_(path, std::ios::binary), file_(input) {
        check(raw_.good(), "open WebP capture");
    }
    void frame(const cpv::WebpContainer& a, std::size_t i, View raw, View canvas) override {
        check(i == count && i < a.frames.size(), "frame order");
        if (!count) {
            word(a.width); word(a.height); word(a.extended); word(a.animated); word(a.alpha_flag);
            word(a.loop_count); write(a.background_bgra); word(static_cast<std::uint32_t>(a.frames.size()));
            for (const auto& m : {a.icc, a.exif, a.xmp}) range(m.value_or(cpv::WebpRange{}));
        }
        const auto& f = a.frames[i];
        word(f.x); word(f.y); word(f.width); word(f.height); word(f.duration_ms);
        word(f.dispose_background); word(f.no_blend);
        word(f.codec == cpv::WebpCodec::vp8l); word(f.alpha_hint);
        range(f.image); range(f.alpha.value_or(cpv::WebpRange{}));
        check(raw.size() == 4ull*f.width*f.height && canvas.size() == 4ull*a.width*a.height, "raster size");
        write(raw); write(canvas);
        if (f.codec == cpv::WebpCodec::vp8) {
            const auto payload = file_.subspan(f.image.offset, f.image.size);
            const auto modes = cpv::read_vp8_modes(payload);
            const auto& h = modes.header;
            word(static_cast<std::uint32_t>(h.coefficients.size()));
            word(h.simple_filter); word(h.filter_level); word(h.sharpness); word(h.segmented);
            unsigned y = 0, uv = 0, sub = 0;
            for (const auto& mb : modes.macroblocks) {
                y |= 1u << static_cast<unsigned>(mb.y);
                uv |= 1u << static_cast<unsigned>(mb.uv);
                if (static_cast<unsigned>(mb.y) == 4)
                    for (auto mode : mb.subblock) sub |= 1u << mode;
            }
            word(y); word(uv); word(sub);
            const auto planes = cpv::decode_vp8_filtered(payload);
            for (const auto* p : {&planes.y, &planes.u, &planes.v})
                for (unsigned row = 0; row < p->height; ++row)
                    write(View(p->pixels).subspan(std::size_t(row)*p->stride, p->width));
        }
        ++count;
    }
    void finish() {
        raw_.close();
        check(raw_.good(), "write WebP capture");
    }
};

void contracts(const fs::path& path, app::ImageValidation& service, const cpv::WebpContainer& info) {
    const auto verify = [&](bool animated, unsigned frames, bool match) {
        unsigned invoked = 0;
        const auto result = service.Verify(app::Wide(path.c_str()), app::ValidationRoute::webp, [&] {
            ++invoked; return "FAILED";
        }, info.width, info.height, app::WebpExpectation{animated, frames});
        check(result.usedFallback != match && result.native.Complete() == match &&
              invoked == (match ? 0u : 1u) && result.status == (match ? "DECODE_OK" : "FAILED"),
              "unchecked WebP timeline");
        if (!match)
            check(result.native.evidence.reason == nc::Reason::UNSUPPORTED_VARIANT, "timeline disagreement");
    };
    const auto n = info.animated ? static_cast<unsigned>(info.frames.size()) : 0u;
    verify(info.animated, n, true);
    verify(!info.animated, info.animated ? 0u : 1u, false);
    verify(info.animated, n + 1, false);
}

void limits(View file, const nc::Result& result, bool animated) {
    nc::Options exact;
    exact.limits = {file.size(), std::uint64_t(result.width) * result.height * 4,
        result.decoded_pixel_bytes, result.composited_pixel_bytes, result.coverage.expected_frames};
    check(nc::validate(file, exact).complete(), "exact budget rejected");
    for (unsigned i = 0; i < 5; ++i) {
        auto lower = exact;
        if (i == 0) --lower.limits.input_bytes;
        if (i == 1) --lower.limits.frame_bytes;
        if (i == 2 && !animated) continue;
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
    const auto observed = service.Verify(app::Wide(path.c_str()), app::ValidationRoute::webp, [&] {
        ++calls;
        return "ORIGINAL";
    });
    const auto& r = observed.native.evidence;
    const bool complete = r.complete();
    check(observed.native.admitted && observed.route == app::ValidationRoute::webp &&
          r.format == nc::Format::WEBP, "wrong route");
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
    if (r.decode_attempted)
        check(header.status == nc::Status::STRUCTURE_ONLY && header.reason == nc::Reason::STRUCTURE_REQUESTED &&
              header.coverage.expected_frames == r.coverage.expected_frames &&
              r.coverage.container_extent_known && r.coverage.container_bytes <= file.size(), "preflight mismatch");
    else check(header.status == r.status && header.reason == r.reason, "preflight error mismatch");

    auto output = path;
    Capture capture(output.replace_extension(".frames"), file);
    structure.decode_pixels = true;
    const auto decoded = nc::decode_webp(file, structure, &capture);
    capture.finish();
    const auto& result = decoded.evidence;
    check(result.status == r.status && result.reason == r.reason && result.canvas_digest == r.canvas_digest &&
          result.rectangle_digest == r.rectangle_digest && capture.count == r.coverage.composited_frames &&
          capture.count == r.coverage.decoded_frames && decoded.info.frames.empty() != complete, "streaming evidence");
    std::size_t prefixes = 0;
    if (complete) {
        check(decoded.info.frames.size() == capture.count && decoded.info.width == r.width &&
              decoded.info.height == r.height, "header transfer");
        contracts(path, service, decoded.info);
        limits(file, r, decoded.info.animated);
        for (std::size_t n = file.size() <= 4096 ? 0 : file.size() - 1; n < file.size(); ++n) {
            const auto shortFile = nc::validate(View(file).first(n));
            check(!shortFile.complete() && !shortFile.decode_attempted, "truncated WebP admitted");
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

void repaired(const fs::path& root, const std::string& key, bool pad, modernwebp::PixelProof expected) {
    namespace webp = modernwebp;
    auto original = read(root/(key+".webp"));
    const auto dir = root.parent_path()/"repair-checks"/key;
    check(fs::create_directories(dir), "repair test directory");
    const auto set_size = [](Bytes& bytes, std::size_t size) {
        for (unsigned i=0; i<4; ++i) bytes[4+i]=static_cast<std::uint8_t>((size-8)>>(8*i));
    };
    if (expected == webp::PixelProof::unavailable) {
        // Reproduce the historical missing-pad case exactly. The original
        // decoder accepts an unextended still with appended metadata.
        original.insert(original.end(), {'X','M','P',' ',1,0,0,0,'x',0});
        set_size(original,original.size());
    }
    auto damaged = original;
    if (pad) {
        check(damaged.back()==0, "expected a final RIFF pad");
        damaged.pop_back();
    } else set_size(damaged,damaged.size()+64);
    const auto input = dir/"disk.bin";
    std::ofstream file(input,std::ios::binary);
    file.write(reinterpret_cast<const char*>(damaged.data()),static_cast<std::streamsize>(damaged.size()));
    file.close();
    check(file.good(), "repair fixture write");
    std::vector<webp::Recovered> found;
    webp::Statistics stats;
    check(webp::CarveFile(app::Wide(input.c_str()),app::Wide((dir/"source").c_str()),L"",true,stats,&found)
          && found.size()==1 && found[0].inspection.missingPad==pad &&
          found[0].inspection.riffLengthMismatch, "RIFF repair preflight");
    const auto& item=found.front();
    const auto fix = [&](const webp::Recovered& source) {
        webp::RepairResult result;
        check(webp::AttemptRepair(source,app::Wide((dir/"copy").c_str()),result,0,0,{},
                                  app::ImageValidation::VerifyWebpCandidate), "RIFF repair I/O");
        return result;
    };
    auto inconsistent = item;
    inconsistent.inspection.animated = !item.inspection.animated;
    const auto denied = fix(inconsistent);
    check(denied.status=="UNVERIFIED" && denied.pixels==webp::PixelProof::not_requested &&
          denied.outputPath.empty(), "repair ignored inconsistent animation identity");
    std::wstring first;
    for (unsigned i=0;i<2;++i) {
        const auto proof = fix(item);
        check(proof.pixels==expected, "wrong native repair proof");
        if (expected==webp::PixelProof::failed) {
            check(proof.status=="UNVERIFIED" && proof.outputPath.empty(), "damaged animation promoted");
        } else {
            bool verified = proof.status=="REPAIRED";
#if !defined(_WIN32) && !defined(JPEGSNOOP_NATIVE_VERIFICATION)
            if (expected==webp::PixelProof::unavailable) verified = proof.status=="REPAIRED_STRUCTURE_ONLY";
#endif
            check(verified && proof.outputPath!=first && read(app::FilePath(proof.outputPath))==original,
                  "repair bytes or repeat name");
            if (!i) first=proof.outputPath;
            check(read(app::FilePath(first))==original, "previous repair overwritten");
        }
        check(read(input)==damaged && read(app::FilePath(item.path))==damaged, "modified WebP source");
    }
    check(std::distance(fs::directory_iterator(dir),fs::directory_iterator{})==
          (expected==webp::PixelProof::failed ? 2 : 4), "unexpected repair output");
}

int run(const fs::path& root) {
    std::vector<fs::path> files;
    for (const auto& file : fs::directory_iterator(root))
        if (file.path().extension() == ".webp") files.push_back(file.path());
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
    using Proof = modernwebp::PixelProof;
    repaired(root,"encoded-044",false,Proof::complete);
    repaired(root,"encoded-045",false,Proof::complete);
    repaired(root,"over-2-0",false,Proof::complete);
    repaired(root,"single-42",false,Proof::complete);
    repaired(root,"meta-1-2",true,Proof::complete);
    repaired(root,"encoded-016",true,Proof::unavailable);
    repaired(root,"late-vp8",false,Proof::failed);
    repaired(root,"late-vp8l",false,Proof::failed);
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
