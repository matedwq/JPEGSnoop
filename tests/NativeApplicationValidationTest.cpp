// Actual product validation dispatch, coverage, fallback and process-wide admission.
// Fixture builders and qualified codec sources remain unchanged. GPL-2.0-or-later.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_core/ReadOnlyInput.h"
#include <limits>
#include "P51Fixtures.h"
#include "P51Report.h"
#include "P52TiffFixtures.h"
#include "P53PsdFixtures.h"
#include <array>
#include <atomic>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <latch>
#include <stdexcept>
#include <thread>
#include <vector>

namespace {
namespace app = jpegsnoop::app;
namespace codec = jpegsnoop::codecs;
namespace fs = std::filesystem;
using Bytes = p51::Bytes;
void Require(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error(message);
}
void Write(const fs::path& path, const Bytes& bytes) {
    std::ofstream file(path, std::ios::binary);
    file.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    Require(static_cast<bool>(file), "fixture write failed");
}
Bytes Read(const fs::path& path) {
    std::ifstream file(path, std::ios::binary);
    Require(static_cast<bool>(file), "fixture read failed");
    return Bytes(std::istreambuf_iterator<char>(file), {});
}
struct Raster { unsigned width, height; Bytes bgra; };
std::uint64_t Digest(std::initializer_list<Raster> rasters) {
    std::uint64_t digest = 14695981039346656037ull;
    for (const auto& raster : rasters) {
        Bytes bytes;
        p51::put(bytes, raster.width, 4); p51::put(bytes, raster.height, 4);
        bytes.insert(bytes.end(), raster.bgra.begin(), raster.bgra.end());
        for (const auto byte : bytes) digest = (digest ^ byte) * 1099511628211ull;
    }
    return digest;
}
const char* Family(app::ValidationFamily family) {
    switch (family) {
    case app::ValidationFamily::png: return "PNG/APNG";
    case app::ValidationFamily::webp: return "WEBP";
    case app::ValidationFamily::tiff: return "TIFF";
    case app::ValidationFamily::bmp: return "BMP";
    case app::ValidationFamily::gif: return "GIF";
    case app::ValidationFamily::psd: return "PSD";
    case app::ValidationFamily::psb: return "PSB";
    default: return "EXCLUDED";
    }
}
void Statistics(std::ostream& out, const app::ValidationStatistics& stats) {
    out << "{\"requests\":" << stats.requests << ",\"admitted\":" << stats.admitted
        << ",\"complete\":" << stats.complete << ",\"partial\":" << stats.partial
        << ",\"unavailable\":" << stats.unavailable << ",\"failed\":" << stats.failed
        << ",\"fallbacks\":" << stats.fallbacks << ",\"input_bytes\":" << stats.inputBytesRead
        << ",\"maximum_native\":" << stats.maximumNativeConcurrency << '}';
}
struct Harness {
    fs::path root;
    std::ofstream evidence, routeEvidence;
    app::ImageValidation service;
    unsigned count = 0;
    explicit Harness(const fs::path& directory) : root(directory), evidence(root / "validation.jsonl"),
            routeEvidence(root / "routes.jsonl") {
        Require(static_cast<bool>(evidence) && static_cast<bool>(routeEvidence), "evidence output unavailable");
    }
    void RouteRow(const std::string& name, std::string_view group, const app::ImageVerification& result, unsigned calls) {
        const auto route = app::RouteInfo(result.route);
        routeEvidence << "{\"case\":"; p51::quoted(routeEvidence,name);
        routeEvidence << ",\"group\":"; p51::quoted(routeEvidence,group);
        routeEvidence << ",\"route\":"; p51::quoted(routeEvidence,route.name);
        routeEvidence << ",\"legacy_family\":" << static_cast<unsigned>(result.native.family);
        routeEvidence << ",\"verifier\":"; p51::quoted(routeEvidence,app::VerifierName(result.SelectedVerifier()));
        routeEvidence << ",\"native_status\":"; p51::quoted(routeEvidence,codec::name(result.native.evidence.status));
        routeEvidence << ",\"reason\":"; p51::quoted(routeEvidence,codec::name(result.native.evidence.reason));
        routeEvidence << ",\"public_status\":"; p51::quoted(routeEvidence,result.status);
        routeEvidence << ",\"fallback_calls\":" << calls << ",\"admitted\":" << std::boolalpha << result.native.admitted << "}\n";
        Require(static_cast<bool>(routeEvidence),"route evidence write failed");
    }
    app::ImageVerification Check(const std::string& name, const Bytes& bytes,
            app::ValidationFamily family, codec::Status status,
            std::uint64_t rectangle = 0, std::uint64_t canvas = 0,
            unsigned width = 0, unsigned height = 0) {
        const auto path = root / (name + ".bin");
        Write(path, bytes);
        unsigned calls = 0;
        const auto result = service.Verify(app::Wide(path.c_str()), family, [&] {
            ++calls; return "ORIGINAL_VERIFIER_STATUS";
        }, width, height);
        evidence << "{\"case\":"; p51::quoted(evidence, name);
        evidence << ",\"family\":"; p51::quoted(evidence, Family(family));
        evidence << ",\"admitted\":" << std::boolalpha << result.native.admitted
            << ",\"fallback_calls\":" << calls << ",\"native\":";
        p51::report(evidence, result.native.evidence); evidence << "}\n"; evidence.flush();
        Require(Read(path) == bytes, name + ": source was modified");
        const auto& native = result.native.evidence;
        Require(native.status == status, name + ": unexpected native status " + codec::name(native.status));
        const bool complete = status == codec::Status::FULL_DECODE;
        Require(calls == (complete ? 0u : 1u) && result.usedFallback != complete,
            name + ": fallback cardinality");
        Require(result.status == (complete ? "DECODE_OK" : "ORIGINAL_VERIFIER_STATUS"),
            name + ": original status boundary changed");
        Require(result.route == app::DefaultRoute(family), name + ": legacy route mapping changed");
        Require(result.SelectedVerifier() == (complete ? app::VerifierPath::native : app::RouteInfo(result.route).original),
            name + ": selected verifier provenance changed");
        RouteRow(name,"historical",result,calls);
        if (rectangle) Require(native.rectangle_digest == rectangle, name + ": independent rectangle pixels");
        if (canvas) Require(native.canvas_digest == canvas, name + ": independent canvas pixels");
        if (complete) Require(app::HasCompletePixelEvidence(native),
            name + ": common complete evidence contract");
        if (complete) Require(native.coverage.frame_count_known &&
            native.coverage.decoded_frames == native.coverage.expected_frames &&
            native.coverage.composited_frames == native.coverage.expected_frames &&
            !native.coverage.untraversed_image_graph && !native.coverage.unexamined_trailing_bytes,
            name + ": incomplete coverage labelled complete");
        ++count;
        return result;
    }
};
Bytes PaddedTiff(unsigned side) {
    // Independent classic TIFF: a 16x16 gray visible image stored in one much
    // larger PackBits tile. Constant samples give exact independent pixels.
    Require(side && side % 128 == 0,"padded TIFF fixture alignment");
    const unsigned fields = 11, dataAt = 8 + 2 + fields * 12 + 4;
    const auto packedBytes = static_cast<std::uint64_t>(side) * side / 128 * 2;
    Bytes bytes{'I','I',42,0}; p51::put(bytes,8,4); p51::put(bytes,fields,2);
    const auto entry = [&](unsigned tag,unsigned type,std::uint64_t value) {
        p51::put(bytes,tag,2); p51::put(bytes,type,2); p51::put(bytes,1,4);
        p51::put(bytes,value,type == 3 ? 2u : 4u);
        if (type == 3) p51::put(bytes,0,2);
    };
    entry(256,4,16); entry(257,4,16); entry(258,3,8); entry(259,3,32773);
    entry(262,3,1); entry(274,3,1); entry(277,3,1);
    entry(322,4,side); entry(323,4,side); entry(324,4,dataAt); entry(325,4,packedBytes);
    p51::put(bytes,0,4); Require(bytes.size()==dataAt,"padded TIFF data offset");
    for (std::uint64_t i=0;i<packedBytes/2;++i) bytes.insert(bytes.end(),{129,17});
    return bytes;
}
void PixelsAndCoverage(Harness& test) {
    using F = app::ValidationFamily; using S = codec::Status;
    const auto simple = Digest({{1,1,{60,40,20,255}}});
    test.Check("png", p51::png(), F::png, S::FULL_DECODE, simple, simple, 1, 1);
    test.Check("bmp", p51::bmp(), F::bmp, S::FULL_DECODE, simple, simple, 1, 1);
    const auto animation = Digest({{1,1,{60,40,20,255}}, {1,1,{60,40,21,255}}});
    auto apng = test.Check("apng_poster", p51::png(true,true), F::png, S::FULL_DECODE,
        Digest({{1,1,{70,80,90,255}}, {1,1,{60,40,20,255}}, {1,1,{60,40,21,255}}}), animation);
    Require(apng.native.evidence.coverage.poster_present && apng.native.evidence.coverage.poster_decoded,
        "separate APNG poster not decoded");
    const auto gif = Digest({{1,1,{0,0,255,255}}, {1,1,{0,255,0,255}}});
    test.Check("gif_animation", p51::gif(), F::gif, S::FULL_DECODE, gif, gif);
    const Bytes webpPixels{10,20,30,128, 10,20,30,128, 10,20,30,128, 10,20,30,128};
    const auto webp = Digest({{2,2,webpPixels}});
    test.Check("webp", p51::webp(), F::webp, S::FULL_DECODE, webp, webp);
    const auto webpAnimation = Digest({{2,2,webpPixels},{2,2,webpPixels}});
    test.Check("webp_animation", p51::webp(true), F::webp, S::FULL_DECODE, webpAnimation, webpAnimation);
    for (const bool big : {false,true}) for (const bool little : {false,true}) {
        std::vector<p52::Spec> pages(3);
        pages[0].next = 1; pages[0].children = {2};
        pages[1].compression = 8; pages[1].orientation = 6;
        pages[2].compression = 32773; pages[2].raw[0] = 31;
        const auto wanted = Digest({{2,2,p52::expected(pages[0])},
            {2,2,p52::expected(pages[2])}, {2,2,p52::expected(pages[1])}});
        const auto result = test.Check(std::string("tiff_graph_") + (big ? "big_" : "classic_") +
            (little ? "ii" : "mm"), p52::build(pages,big,little).bytes,
            F::tiff, S::FULL_DECODE, wanted, wanted);
        Require(result.native.evidence.coverage.expected_frames == 3, "whole TIFF graph omitted page");
    }
    Bytes paddedPixels;
    for (unsigned i=0;i<16*16;++i) paddedPixels.insert(paddedPixels.end(),{17,17,17,255});
    const auto paddedDigest = Digest({{16,16,paddedPixels}});
    test.Check("tiff_padded_admitted",PaddedTiff(2048),F::tiff,S::FULL_DECODE,paddedDigest,paddedDigest);
    for (unsigned version : {1u,2u}) for (unsigned depth : {8u,16u})
        for (unsigned compression : {0u,1u,2u,3u}) {
            p53::Fixture image; image.version = version; image.depth = depth;
            image.compression = compression; image.build();
            const auto wanted = Digest({{image.width,image.height,image.bgra}});
            const auto result = test.Check(std::string(version == 1 ? "psd_" : "psb_") +
                std::to_string(depth) + "_" + std::to_string(compression), image.bytes,
                version == 1 ? F::psd : F::psb, S::FULL_DECODE, wanted, wanted);
            Require(result.native.evidence.format == codec::Format::UNKNOWN,
                "PSD identity must use explicit family, not invent a P5.1 enum value");
        }
}
void Fallbacks(Harness& test) {
    using F = app::ValidationFamily; using S = codec::Status;
    p53::Fixture image; image.layers = {0,0}; image.build();
    test.Check("psd_layers",image.bytes,F::psd,S::STRUCTURE_ONLY);
    image.layers.clear(); image.channels = 4; image.build();
    test.Check("psd_extra_channel",image.bytes,F::psd,S::STRUCTURE_ONLY);
    image.channels = 3; image.resources = p53::resource(0x1234,Bytes{1,2,3}); image.build();
    test.Check("psd_private_resource",image.bytes,F::psd,S::STRUCTURE_ONLY);
    image.resources.clear(); image.build(); image.bytes.push_back(0);
    test.Check("psd_trailing",image.bytes,F::psd,S::STRUCTURE_ONLY);
    p52::Spec page; page.private_data = true;
    test.Check("tiff_private_payload",p52::build({page}).bytes,F::tiff,S::STRUCTURE_ONLY);
    page.private_data = false; page.next = 1;
    p52::Spec unsupported; unsupported.compression = 65000;
    const auto mixed = test.Check("tiff_later_unsupported",p52::build({page,unsupported}).bytes,
        F::tiff,S::CODEC_UNAVAILABLE);
    Require(mixed.native.evidence.coverage.decoded_frames == 1,
        "complete TIFF prefix incorrectly lost its honest partial observation");
    auto bad = p51::png(); bad[29] ^= 1;
    test.Check("png_bad_crc",bad,F::png,S::DECODE_FAILED);
    auto bmp = p51::bmp(); p51::set(bmp,28,8,2);
    test.Check("bmp_unqualified_depth",bmp,F::bmp,S::CODEC_UNAVAILABLE);
    test.Check("gif_frame_limit",p51::gif(65),F::gif,S::CODEC_UNAVAILABLE);
    const auto padded = test.Check("tiff_padded_work_limit",PaddedTiff(8192),F::tiff,S::CODEC_UNAVAILABLE);
    Require(padded.native.evidence.reason==codec::Reason::LIMIT_EXCEEDED &&
        !padded.native.evidence.decode_attempted,"padded tile was allocated/decoded before work admission");
    test.Check("png_dimension_mismatch",p51::png(),F::png,S::CODEC_UNAVAILABLE,0,0,2,1);
    test.Check("wrong_family",p51::png(),F::webp,S::CODEC_UNAVAILABLE);
    test.Check("jpeg_keeps_original",p51::jpeg(),F::excluded,S::CODEC_UNAVAILABLE);
    auto huge = p51::bmp(); p51::set(huge,18,8192,4); p51::set(huge,22,8192,4);
    test.Check("bmp_raster_budget",huge,F::bmp,S::CODEC_UNAVAILABLE);
    auto large = p51::png(); large.resize(app::ImageValidation::InputLimit + 1);
    const auto before = test.service.Statistics().inputBytesRead;
    test.Check("input_budget",large,F::png,S::CODEC_UNAVAILABLE);
    Require(test.service.Statistics().inputBytesRead == before, "oversize input read before admission");
    unsigned called = 0;
    const auto missing = test.service.Verify(app::Wide((test.root / "missing.png").c_str()),F::png,
        [&] { ++called; return "DECODE_OK"; });
    Require(called == 1 && missing.usedFallback && !missing.native.Complete(),
        "successful fallback upgraded missing native coverage");
    // A caller exception must preserve its original behavior and must not leak
    // the decode permit. No exception is converted into invented success.
    bool propagated = false;
    try { test.service.Verify(L"",F::excluded,[]() -> std::string { throw std::runtime_error("sentinel"); }); }
    catch (const std::runtime_error& error) { propagated = std::string(error.what()) == "sentinel"; }
    Require(propagated, "fallback exception swallowed");
    test.Check("after_fallback_exception",p51::png(),F::png,S::FULL_DECODE);
}
struct ConcurrentObserver {
    std::latch entered{1}, release{1};
    std::atomic<bool> complete{false};
    static void Hold(void* context, std::wstring_view, const app::NativeValidation& result) noexcept {
        auto& self = *static_cast<ConcurrentObserver*>(context);
        self.complete = result.Complete(); self.entered.count_down(); self.release.wait();
    }
};
void Concurrency(Harness& test) {
    ConcurrentObserver observer;
    app::ImageValidation first({&observer,ConcurrentObserver::Hold}), other;
    const auto path = app::Wide((test.root / "png.bin").c_str());
    std::atomic<bool> firstOkay{false};
    std::thread held([&] { const auto result = first.Verify(path,app::ValidationFamily::png,[] { return "UNEXPECTED"; });
        firstOkay = result.native.Complete() && !result.usedFallback; });
    observer.entered.wait();
    std::atomic<unsigned> fallbackCalls{0}, busyResults{0};
    std::vector<std::thread> workers;
    try {
        workers.reserve(127);
        for (unsigned i = 0; i < 127; ++i) workers.emplace_back([&] {
            const auto result = other.Verify(path,app::ValidationFamily::png,[&] {
                ++fallbackCalls; return "ORIGINAL_CONCURRENT_STATUS";
            });
            if (result.usedFallback && !result.native.admitted && !result.native.Complete() &&
                result.status == "ORIGINAL_CONCURRENT_STATUS" &&
                result.native.evidence.reason == codec::Reason::RESOURCE_UNAVAILABLE) ++busyResults;
        });
    } catch (...) {
        for (auto& worker : workers) worker.join();
        observer.release.count_down(); held.join(); throw;
    }
    for (auto& worker : workers) worker.join();
    observer.release.count_down(); held.join();
    Require(observer.complete && firstOkay && busyResults == 127 && fallbackCalls == 127,
        "one active native owner did not bound other 127 workers");
    const auto one = first.Statistics(), rest = other.Statistics();
    Require(one.complete == 1 && one.admitted == 1 && one.maximumNativeConcurrency == 1 &&
        rest.requests == 127 && rest.admitted == 0 && rest.complete == 0 &&
        rest.inputBytesRead == 0 && rest.maximumNativeConcurrency == 0 && rest.fallbacks == 127,
        "process-wide admission statistics differ from real observations");
    test.evidence << "{\"case\":\"two_owners_128_workers\",\"first\":";
    Statistics(test.evidence,one); test.evidence << ",\"others\":";
    Statistics(test.evidence,rest); test.evidence << "}\n";
    test.Check("after_128_workers",p51::png(),app::ValidationFamily::png,codec::Status::FULL_DECODE);
}
void ProductFixtures(const fs::path& root) {
    fs::create_directory(root / "product");
    for (unsigned version : {1u,2u}) for (bool layers : {false,true}) {
        p53::Fixture image; image.width = 128; image.height = 96; image.version = version;
        if (layers) image.layers = {0,0};
        image.build();
        Write(root / "product" / (std::string(version == 1 ? "psd_" : "psb_") +
            (layers ? "partial" : "complete") + ".bin"),image.bytes);
    }
    std::vector<p52::Spec> pages(3);
    for (auto& page : pages) {
        page.width = 64; page.height = 48; page.raw.resize(64 * 48 * 3);
        for (std::size_t i = 0; i < page.raw.size(); ++i) page.raw[i] = static_cast<std::uint8_t>(i * 71 + 39);
    }
    pages[0].next = 1; pages[0].children = {2}; pages[1].compression = 8;
    Write(root / "product" / "tiff_complete.bin",p52::build(pages).bytes);
    pages[0].private_data = true;
    Write(root / "product" / "tiff_partial.bin",p52::build(pages).bytes);
    Write(root / "product" / "tiff_padded_complete.bin",PaddedTiff(2048));
    Write(root / "product" / "tiff_padded_limit.bin",PaddedTiff(8192));
}
void CompleteEvidenceControls() {
    using S = codec::Status;
    using R = codec::Reason;
    codec::Result good;
    good.status = S::FULL_DECODE; good.reason = R::NONE;
    good.format = codec::Format::PNG;
    good.width = 2; good.height = 2; good.decode_attempted = true;
    good.decoded_pixel_bytes = good.composited_pixel_bytes = 32;
    auto& c = good.coverage;
    c.supplied_bytes = c.container_bytes = 128;
    c.container_extent_known = true;
    c.frame_count_known = true;
    c.expected_frames = c.decoded_frames = c.composited_frames = 2;
    Require(app::HasCompletePixelEvidence(good), "valid two-frame evidence rejected");
    auto tiff = good; tiff.format = codec::Format::TIFF;
    tiff.coverage.container_extent_known = false; tiff.coverage.container_bytes = 0;
    Require(app::HasCompletePixelEvidence(tiff), "unknown TIFF extent is legitimate");
    auto psd = good; psd.format = codec::Format::UNKNOWN;
    psd.coverage.expected_frames = psd.coverage.decoded_frames = psd.coverage.composited_frames = 1;
    psd.decoded_pixel_bytes = psd.composited_pixel_bytes = 16;
    Require(app::HasCompletePixelEvidence(psd), "PSD family is carried outside the format enum");
    auto poster = good; poster.coverage.poster_present = poster.coverage.poster_decoded = true;
    Require(app::HasCompletePixelEvidence(poster), "complete separate poster rejected");
    unsigned rejected = 0;
    const auto reject = [&](const char* name, auto mutate) {
        auto bad = good; mutate(bad);
        Require(!app::HasCompletePixelEvidence(bad), std::string("accepted inconsistent evidence: ") + name);
        ++rejected;
    };
    reject("structure-only", [](auto& v){v.status=S::STRUCTURE_ONLY;});
    reject("unavailable", [](auto& v){v.status=S::CODEC_UNAVAILABLE;});
    reject("failed", [](auto& v){v.status=S::DECODE_FAILED;});
    reject("contradictory reason", [](auto& v){v.reason=R::PARTIAL_IMAGE_COVERAGE;});
    reject("not attempted", [](auto& v){v.decode_attempted=false;});
    reject("zero width", [](auto& v){v.width=0;});
    reject("zero height", [](auto& v){v.height=0;});
    reject("zero supplied bytes", [](auto& v){v.coverage.supplied_bytes=0;});
    reject("unknown frame count", [](auto& v){v.coverage.frame_count_known=false;});
    reject("zero declared frames", [](auto& v){v.coverage.expected_frames=0;});
    reject("missing decoded frame", [](auto& v){--v.coverage.decoded_frames;});
    reject("extra decoded frame", [](auto& v){++v.coverage.decoded_frames;});
    reject("missing composited frame", [](auto& v){--v.coverage.composited_frames;});
    reject("extra composited frame", [](auto& v){++v.coverage.composited_frames;});
    reject("missing poster", [](auto& v){v.coverage.poster_present=true;});
    reject("invented poster", [](auto& v){v.coverage.poster_decoded=true;});
    reject("trailing bytes", [](auto& v){v.coverage.unexamined_trailing_bytes=true;});
    reject("untraversed graph", [](auto& v){v.coverage.untraversed_image_graph=true;});
    reject("short known extent", [](auto& v){--v.coverage.container_bytes;});
    reject("long known extent", [](auto& v){++v.coverage.container_bytes;});
    reject("no decoded bytes", [](auto& v){v.decoded_pixel_bytes=0;});
    reject("no composited bytes", [](auto& v){v.composited_pixel_bytes=0;});
    Require(rejected == 22, "complete evidence negative inventory");
    std::cout << "N0.2a complete pixel evidence controls PASS: 4 positive, 22 negative\n";
}

void RouteControls(Harness& test) {
    using R = app::ValidationRoute; using F = app::ValidationFamily;
    using V = app::VerifierPath; using D = app::ValidationDispatch;
    struct Expected { R route; const char* name; F family; V original; D dispatch; };
    constexpr Expected expected[] = {
        {R::png,"PNG",F::png,V::original_png,D::service},
        {R::apng,"APNG",F::png,V::original_png,D::service},
        {R::webp,"WEBP",F::webp,V::original_webp,D::service},
        {R::tiff,"TIFF",F::tiff,V::original_tiff,D::service},
        {R::dng,"DNG",F::excluded,V::original_tiff,D::service},
        {R::bmp,"BMP",F::bmp,V::original_extra,D::service},
        {R::gif,"GIF",F::gif,V::original_extra,D::service},
        {R::psd,"PSD",F::psd,V::original_extra,D::service},
        {R::psb,"PSB",F::psb,V::original_extra,D::service},
        {R::jp2,"JP2",F::excluded,V::original_extra,D::service},
        {R::j2k,"J2K",F::excluded,V::original_extra,D::service},
        {R::jxl,"JXL",F::excluded,V::original_extra,D::service},
        {R::jpeg,"JPEG",F::excluded,V::original_jpeg,D::direct_original},
        {R::camera_raw,"CAMERA_RAW",F::excluded,V::original_raw,D::direct_original},
        {R::heic,"HEIC",F::excluded,V::original_heif,D::direct_original},
        {R::heif,"HEIF",F::excluded,V::original_heif,D::direct_original},
        {R::avif,"AVIF",F::excluded,V::original_heif,D::direct_original},
        {R::excluded,"EXCLUDED",F::excluded,V::original_unspecified,D::service}
    };
    for (const auto& row : expected) {
        const auto info = app::RouteInfo(row.route);
        Require(info.name==row.name && info.family==row.family && info.original==row.original &&
            info.dispatch==row.dispatch, std::string("route registry mismatch: ")+row.name);
        test.routeEvidence << "{\"registry\":"; p51::quoted(test.routeEvidence,info.name);
        test.routeEvidence << ",\"legacy_family\":" << static_cast<unsigned>(info.family) << ",\"original\":";
        p51::quoted(test.routeEvidence,app::VerifierName(info.original));
        test.routeEvidence << ",\"dispatch\":\"" << (info.dispatch==D::service?"SERVICE":"DIRECT_ORIGINAL") << "\"}\n";
    }
    Require(app::PngRoute(false)==R::png && app::PngRoute(true)==R::apng &&
        app::TiffRoute(false)==R::tiff && app::TiffRoute(true)==R::dng,"typed PNG/TIFF selectors");
    for (const auto& row : expected) {
        if (row.original==V::original_extra)
            Require(app::ExtraImageRoute(row.name)==row.route,"typed extra-image selector");
    }
    Require(app::ExtraImageRoute("UNRECOGNIZED")==R::excluded &&
        app::RouteInfo(static_cast<R>(255)).family==F::excluded,"unknown route must retain original verifier");
    // Separate service: the original 46-request baseline and JSONL remain intact.
    app::ImageValidation service;
    const auto missing = app::Wide((test.root/"n02-nonexistent.bin").c_str());
    for (const auto route : {R::dng,R::jp2,R::j2k,R::jxl}) {
        unsigned calls=0;
        auto result=service.Verify(missing,route,[&]{++calls;return "DECODE_OK";});
        Require(calls==1 && result.usedFallback && !result.native.admitted &&
            result.native.family==F::excluded && !result.native.Complete() &&
            result.native.evidence.reason==codec::Reason::UNSUPPORTED_VARIANT &&
            result.route==route && result.SelectedVerifier()==app::RouteInfo(route).original &&
            result.status=="DECODE_OK","excluded route invented native coverage or changed status");
        test.RouteRow(std::string(app::RouteInfo(route).name),"explicit",result,calls);
    }
    const auto path=test.root/"n02-apng.bin";
    const auto bytes=p51::png(true,true); Write(path,bytes);
    unsigned calls=0;
    auto result=service.Verify(app::Wide(path.c_str()),app::PngRoute(true),[&]{++calls;return "UNEXPECTED";});
    Require(result.native.Complete() && result.route==R::apng && result.SelectedVerifier()==V::native &&
        !result.usedFallback && calls==0 && Read(path)==bytes,"typed APNG dispatch");
    test.RouteRow("APNG","explicit",result,calls);
    const auto stats=service.Statistics();
    Require(stats.requests==5 && stats.complete==1 && stats.fallbacks==4 && stats.admitted==1,
        "separate typed route counters");
    std::cout << "N0.2b1 typed route registry PASS: 18 routes, 5 explicit service checks\n";
}

#include "N02ResourceStress.inl"

int Main(const fs::path& root) {
    fs::create_directories(root);
    Harness test(root);
    CompleteEvidenceControls();
    PixelsAndCoverage(test); Fallbacks(test); Concurrency(test); ProductFixtures(root);
    RouteControls(test);
    const auto totals = test.service.Statistics();
    Require(totals.maximumNativeConcurrency == 1 && totals.complete && totals.partial &&
        totals.unavailable && totals.failed && totals.fallbacks, "missing typed product coverage");
    test.evidence << "{\"summary\":\"PASS\",\"file_cases\":" << test.count << ",\"statistics\":";
    Statistics(test.evidence,totals); test.evidence << "}\n"; test.evidence.close();
    test.routeEvidence.close();
    Require(static_cast<bool>(test.evidence) && static_cast<bool>(test.routeEvidence), "evidence flush failed");
    std::cout << "Native product validation PASS: independent pixels, whole coverage, exact fallback, "
        << "input immutability, two owners and 128 workers; file cases=" << test.count << '\n';
    return 0;
}
}
#ifdef _WIN32
int wmain(int argc,wchar_t** argv) {
    try {
        if (argc == 3 && std::wstring_view(argv[1]) == L"--resource-stress") return ResourceStress(fs::path(argv[2]));
        Require(argc == 2,"expected fixture directory"); return Main(fs::path(argv[1]));
    }
#else
int main(int argc,char** argv) {
    try {
        if (argc == 3 && std::string_view(argv[1]) == "--resource-stress") return ResourceStress(fs::path(argv[2]));
        Require(argc == 2,"expected fixture directory"); return Main(fs::path(argv[1]));
    }
#endif
    catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
