#include "P51Fixtures.h"
#include "P51Report.h"
#include <algorithm>
#include <stdexcept>
#include <string>
#include <utility>

namespace {
namespace nc = jpegsnoop::codecs;
using p51::Bytes;
void require(bool value, const std::string& text) { if (!value) throw std::runtime_error(text); }
std::uint64_t digest(unsigned w, unsigned h, const Bytes& pixels, unsigned frames = 1) {
    std::uint64_t v = 14695981039346656037ull;
    for (unsigned f = 0; f < frames; ++f) {
        Bytes bytes; p51::put(bytes, w, 4); p51::put(bytes, h, 4); bytes.insert(bytes.end(), pixels.begin(), pixels.end());
        for (auto x : bytes) v = (v ^ x) * 1099511628211ull;
    }
    return v;
}
}
int main() {
    try {
        std::vector<std::pair<std::string, nc::Result>> rows;
        unsigned prefixes = 0;
        auto check = [&](std::string label, Bytes bytes, nc::Status status, nc::Reason reason,
                         nc::Options options = {}) {
            const auto original = bytes;
            const auto r = nc::validate(bytes, options);
            require(bytes == original, label + ": changed source bytes");
            require(r.status == status && r.reason == reason,
                    label + ": " + nc::name(r.status) + "/" + nc::name(r.reason) + ": " + r.diagnostic.data());
            rows.emplace_back(std::move(label), r); return r;
        };
        const std::vector<std::pair<std::string, Bytes>> positive{
            {"bmp",p51::bmp()}, {"png",p51::png()}, {"apng",p51::png(true)},
            {"apng-poster",p51::png(true,true)}, {"gif",p51::gif()},
            {"jpeg-baseline",p51::jpeg()}, {"jpeg-progressive",p51::jpeg(true)},
            {"tiff-II",p51::tiff()}, {"tiff-MM",p51::tiff(1,false,false)},
            {"bigtiff-II",p51::tiff(1,true)}, {"bigtiff-MM",p51::tiff(1,true,false)},
            {"webp-static",p51::webp()}, {"webp-animated",p51::webp(true)}
        };
        for (const auto& [label, b] : positive) {
            const auto r = check(label, b, nc::Status::FULL_DECODE, nc::Reason::NONE);
            require(r.complete() && r.decode_attempted && r.coverage.frame_count_known, label + ": success evidence");
            const unsigned frames = label == "gif" || label == "apng" || label == "apng-poster" || label == "webp-animated" ? 2 : 1;
            require(r.coverage.expected_frames == frames && r.coverage.decoded_frames == frames && r.coverage.composited_frames == frames,
                    label + ": every frame must decode and compose");
            if (label == "bmp" || label == "png") require(r.canvas_digest == digest(1,1,{60,40,20,255}), label + ": independent exact BGRA");
            if (label.starts_with("jpeg-")) require(r.canvas_digest == digest(1,1,{128,128,128,255}), label + ": analytical JPEG DC pixel");
            if (label.find("tiff-") != std::string::npos) require(r.canvas_digest == digest(1,1,{17,17,17,255}), label + ": exact TIFF gray");
            if (label.starts_with("webp-")) {
                Bytes pixels;
                for (unsigned i = 0; i < 4; ++i) pixels.insert(pixels.end(), {10,20,30,128});
                require(r.canvas_digest == digest(2,2,pixels,frames), label + ": independent encoded WebP pixel");
            }
            if (label == "apng-poster") require(r.coverage.poster_present && r.coverage.poster_decoded && r.decoded_pixel_bytes == 12,
                                                  "APNG poster cannot be silently omitted");
            for (std::size_t n = 0; n < b.size(); ++n) {
                const auto truncated = nc::validate(std::span<const std::uint8_t>(b).first(n));
                require(!truncated.complete(), label + ": truncated prefix incorrectly FULL_DECODE"); ++prefixes;
            }
        }
        nc::Options structural; structural.decode_pixels = false;
        const auto only = check("structure-only", p51::png(true), nc::Status::STRUCTURE_ONLY, nc::Reason::STRUCTURE_REQUESTED, structural);
        require(!only.decode_attempted && only.coverage.decoded_frames == 0 && only.coverage.expected_frames == 2, "structure-only pixel claim");
        const auto pages = check("tiff-two-pages", p51::tiff(2), nc::Status::STRUCTURE_ONLY, nc::Reason::PARTIAL_IMAGE_COVERAGE);
        require(pages.coverage.expected_frames == 2 && pages.coverage.decoded_frames == 1 && pages.coverage.composited_frames == 1,
                "first TIFF IFD must not certify page two");
        const auto sub = check("tiff-subifd", p51::tiff(1,false,true,true), nc::Status::STRUCTURE_ONLY, nc::Reason::PARTIAL_IMAGE_COVERAGE);
        require(sub.coverage.untraversed_image_graph && !sub.coverage.frame_count_known, "TIFF SubIFD graph coverage");
        auto cycle = p51::tiff(); p51::set(cycle, 8+2+9*12, 8, 4);
        check("tiff-cycle", cycle, nc::Status::DECODE_FAILED, nc::Reason::MALFORMED_STRUCTURE);
        auto compression = p51::tiff(); p51::set(compression, 8+2+3*12+8, 99, 2);
        check("tiff-codec-deferred", compression, nc::Status::CODEC_UNAVAILABLE, nc::Reason::UNSUPPORTED_VARIANT);
        auto text = p51::gif(1); text.insert(text.begin()+19,{0x21,0x01,0});
        check("gif-plain-text", text, nc::Status::CODEC_UNAVAILABLE, nc::Reason::UNSUPPORTED_VARIANT);
        auto corrupted = p51::gif(); corrupted[corrupted.size()-4] = 0xff;
        const auto late = check("gif-second-frame-entropy", corrupted, nc::Status::CODEC_UNAVAILABLE, nc::Reason::UPSTREAM_REJECTION_UNCLASSIFIED);
        require(late.decode_attempted && late.coverage.expected_frames == 2 && !late.complete(), "later corrupt frame escaped validation");
        auto png_crc = p51::png(); png_crc[29] ^= 1;
        check("png-crc", png_crc, nc::Status::DECODE_FAILED, nc::Reason::MALFORMED_STRUCTURE);
        auto unsupported_bmp = p51::bmp(); p51::set(unsupported_bmp,28,8,2);
        check("bmp-indexed-deferred", unsupported_bmp, nc::Status::CODEC_UNAVAILABLE, nc::Reason::UNSUPPORTED_VARIANT);
        auto unsupported_jpeg = p51::jpeg(); unsupported_jpeg[72] = 195;
        check("jpeg-lossless-deferred", unsupported_jpeg, nc::Status::CODEC_UNAVAILABLE, nc::Reason::UNSUPPORTED_VARIANT);
        auto mpf = p51::jpeg(); Bytes marker; p51::segment(marker,226,{'M','P','F',0}); mpf.insert(mpf.begin()+2,marker.begin(),marker.end());
        const auto multiple = check("jpeg-mpf-graph",mpf,nc::Status::STRUCTURE_ONLY,nc::Reason::PARTIAL_IMAGE_COVERAGE);
        require(multiple.coverage.untraversed_image_graph && !multiple.coverage.frame_count_known,
                "MPF graph must remain explicit");
        auto trailing = p51::jpeg(); trailing.push_back(0);
        const auto tail = check("jpeg-trailing-bytes",trailing,nc::Status::STRUCTURE_ONLY,nc::Reason::PARTIAL_IMAGE_COVERAGE);
        require(tail.coverage.unexamined_trailing_bytes && tail.coverage.container_bytes+1==tail.coverage.supplied_bytes,"JPEG byte extent");
        auto broken_webp = p51::webp(); p51::set(broken_webp,4,100000,4);
        check("webp-truncated-riff",broken_webp,nc::Status::DECODE_FAILED,nc::Reason::MALFORMED_STRUCTURE);
        for (const auto& [brand, format] : {std::pair{"heic",nc::Format::HEIF}, std::pair{"avif",nc::Format::AVIF}}) {
            Bytes b; p51::put(b,16,4,false); b.insert(b.end(),{'f','t','y','p'}); b.insert(b.end(),brand,brand+4); p51::put(b,0,4);
            const auto r=check(std::string(brand)+"-deferred",b,nc::Status::CODEC_UNAVAILABLE,nc::Reason::DEFERRED_CODEC);
            require(r.format==format && !r.decode_attempted,"deferred upstream codec identity");
        }
        check("unknown",{1,2,3},nc::Status::CODEC_UNAVAILABLE,nc::Reason::UNKNOWN_FORMAT);
        nc::Options bounded; bounded.limits.input_bytes = 8;
        check("input-limit",p51::png(),nc::Status::CODEC_UNAVAILABLE,nc::Reason::LIMIT_EXCEEDED,bounded);
        bounded={};bounded.limits.frame_bytes=3;
        check("raster-limit",p51::png(),nc::Status::CODEC_UNAVAILABLE,nc::Reason::LIMIT_EXCEEDED,bounded);
        bounded={};bounded.limits.frames=1;
        check("frame-limit",p51::gif(),nc::Status::CODEC_UNAVAILABLE,nc::Reason::LIMIT_EXCEEDED,bounded);
        bounded={};bounded.limits.retained_animation_bytes=7;
        check("retained-limit",p51::gif(),nc::Status::CODEC_UNAVAILABLE,nc::Reason::LIMIT_EXCEEDED,bounded);
        bounded={};bounded.limits.composited_bytes=7;
        check("composite-work-limit",p51::gif(),nc::Status::CODEC_UNAVAILABLE,nc::Reason::LIMIT_EXCEEDED,bounded);
        bounded.limits.composited_bytes=3;
        check("static-work-limit",p51::png(),nc::Status::CODEC_UNAVAILABLE,nc::Reason::LIMIT_EXCEEDED,bounded);
        bounded={};bounded.limits.input_bytes=257*nc::MiB;
        check("invalid-cap-expansion",p51::bmp(),nc::Status::CODEC_UNAVAILABLE,nc::Reason::INVALID_REQUEST,bounded);
        std::cout << "{\"status\":\"PASS\",\"prefix_rejections\":" << prefixes << ",\"cases\":[";
        bool first=true;
        for (const auto& [label,r] : rows) {
            if (!first) std::cout << ',';
            first=false;
            std::cout << "{\"name\":";p51::quoted(std::cout,label);std::cout<<",\"result\":";p51::report(std::cout,r);std::cout<<'}';
        }
        std::cout << "]}\n"; return 0;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
