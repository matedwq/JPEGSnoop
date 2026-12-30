// Exact native PSD and PSB plane, thumbnail and Batch service observations.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/PsdDocument.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_app/ValidationEvidence.h"
#include "P51Report.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace {
namespace fs = std::filesystem;
namespace app = jpegsnoop::app;
namespace nc = jpegsnoop::codecs;
using Bytes = std::vector<std::uint8_t>;

void check(bool ok,const char* why) {
    if (!ok) throw std::runtime_error(why);
}
Bytes read(const fs::path& path) {
    std::ifstream in(path,std::ios::binary);
    check(in.good(),"missing PSD");
    return {std::istreambuf_iterator<char>(in),{}};
}
void emit(std::ofstream& out,const Bytes& bytes) {
    if (!bytes.empty()) out.write(reinterpret_cast<const char*>(bytes.data()),static_cast<std::streamsize>(bytes.size()));
}

void probe(const fs::path& path,std::ofstream& log) {
    const auto file=read(path);
    const bool big=path.extension()==".psb";
    using Service=app::ImageValidation;
    Service service;
    unsigned calls=0;
    const auto family=big ? app::ValidationFamily::psb : app::ValidationFamily::psd;
    const auto verify=service.Verify(app::Wide(path.c_str()),family,[&]{ ++calls; return "ORIGINAL"; });
    const auto& r=verify.native.evidence;
    check(verify.native.admitted && r.complete()==app::HasCompletePixelEvidence(r),"coverage");
    check(verify.usedFallback!=r.complete() && calls==(r.complete() ? 0u : 1u) &&
          verify.status==(r.complete() ? "DECODE_OK" : "ORIGINAL"),"verifier routing");
    nc::psd::Options options;
    options.limits={Service::InputLimit,Service::RetainedAnimationLimit,Service::RasterLimit,262144,256};
    const auto doc=app::DecodePsdDocument(file,options);
    const auto& merged=doc.merged;
    check(merged.status==r.status && merged.reason==r.reason && merged.complete()==r.complete() &&
          merged.bgra.size()==r.decoded_pixel_bytes && merged.container_bytes==r.coverage.container_bytes,
          "service and document disagree");
    check(merged.format==(big ? nc::psd::Format::PSB : nc::psd::Format::PSD),"wrong PSD family");
    if (r.complete()) {
        check(doc.documentCovered && merged.all_visual_content_covered && merged.merged_decoded &&
              !merged.trailing_bytes && !merged.unvalidated_layer_data && !merged.extra_channels_uninterpreted &&
              merged.real_merged_data && !r.coverage.untraversed_image_graph,"incomplete document");
        const auto other=service.Validate(app::Wide(path.c_str()),
              big ? app::ValidationFamily::psd : app::ValidationFamily::psb);
        check(!other.Complete() && other.evidence.reason==nc::Reason::UNSUPPORTED_VARIANT,"swapped family");
        if (doc.layerSampleBytes) {
            auto narrow=options;
            narrow.limits.sample_bytes=doc.layerSampleBytes+merged.decoded_sample_bytes;
            check(app::DecodePsdDocument(file,narrow).merged.complete(),"exact work limit rejected");
            --narrow.limits.sample_bytes;
            check(app::DecodePsdDocument(file,narrow).merged.reason==nc::Reason::LIMIT_EXCEEDED,
                  "did not charge layer samples");
        }
    }
    auto dest=path;
    std::ofstream out(dest.replace_extension(".planes"),std::ios::binary);
    log << std::boolalpha << "{\"name\":\"" << path.stem().string() << "\",\"result\":";
    p51::report(log,r);
    log << ",\"fallback_calls\":" << calls << ",\"covered\":" << doc.documentCovered
        << ",\"alpha\":" << merged.merged_alpha_declared << ",\"channels\":" << doc.layerChannels
        << ",\"layer_bytes\":" << doc.layerSampleBytes << ",\"merged_bytes\":" << merged.decoded_sample_bytes
        << ",\"layers\":[";
    emit(out,merged.planar_samples);
    emit(out,merged.bgra);
    bool first=true;
    for (const auto& layer:doc.layers) {
        if (!first) log << ',';
        first=false;
        log << '[' << layer.left << ',' << layer.top << ',' << layer.width << ',' << layer.height << ','
            << layer.opacity << ',' << layer.hidden << ",[";
        bool channelFirst=true;
        for (const auto& p:layer.channels) {
            if (!channelFirst) log << ',';
            channelFirst=false;
            log << '[' << p.id << ',' << p.width << ',' << p.height << ',' << p.compression << ','
                << p.offset << ',' << p.bytes << ',' << p.samples.size() << ']';
            emit(out,p.samples);
        }
        log << "]]";
    }
    log << "],\"thumbnails\":[";
    first=true;
    for (const auto& t:doc.thumbnails) {
        if (!first) log << ',';
        first=false;
        log << '[' << t.id << ',' << t.width << ',' << t.height << ']';
        emit(out,t.pixels);
    }
    log << "]}\n";
    out.close();
    check(out.good() && read(path)==file,"capture write or altered source");
}

int run(const fs::path& root) {
    // One complete pixel precedes the invalid float in the last channel.
    for (std::uint8_t version=1;version<=2;++version) {
        Bytes input{'8','B','P','S',0,version,0,0,0,0,0,0,0,3,0,0,0,1,0,0,0,2,0,32,0,3};
        input.resize(input.size()+(version==1 ? 14u : 18u)+20u);
        input.insert(input.end(),{0x7f,0xc0,0,0});
        const auto failed=app::DecodePsdDocument(input,{}).merged;
        check(failed.reason==nc::Reason::UNSUPPORTED_VARIANT && failed.decode_attempted &&
              !failed.merged_decoded && failed.planar_samples.empty() && failed.bgra.empty() &&
              !failed.decoded_sample_bytes && !failed.decoded_channels,"exposed partial HDR image");
    }
    std::vector<fs::path> files;
    for (const auto& f:fs::directory_iterator(root))
        if (f.path().extension()==".psd" || f.path().extension()==".psb") files.push_back(f.path());
    std::sort(files.begin(),files.end());
    check(!files.empty(),"no PSD cases");
    std::ofstream log(root.parent_path()/"results.jsonl",std::ios::binary);
    for (const auto& path:files) {
        try { probe(path,log); }
        catch (...) { std::cerr << path << '\n'; throw; }
    }
    log.close();
    check(log.good(),"report write");
    return 0;
}
}
#ifdef _WIN32
int wmain(int argc,wchar_t** argv) {
#else
int main(int argc,char** argv) {
#endif
    try { check(argc==2,"expected fixture folder"); return run(fs::absolute(argv[1])); }
    catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
