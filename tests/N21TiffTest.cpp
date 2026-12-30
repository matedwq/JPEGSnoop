// Exercise TIFF through the application and retain page bytes for the independent oracle.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_codecs/tiff_pages/SelectedTiff.h"
#include "P52TiffReport.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>

namespace {
namespace fs = std::filesystem;
namespace app = jpegsnoop::app;
namespace nc = jpegsnoop::codecs;
namespace tp = nc::tiff_pages;
namespace tif = moderntiff;
using Bytes = std::vector<std::uint8_t>;

void check(bool ok, const char* msg) {
    if (!ok) throw std::logic_error(msg);
}

Bytes read(const fs::path& path) {
    std::ifstream in(path,std::ios::binary);
    check(in.good(), "missing TIFF");
    return {std::istreambuf_iterator<char>(in),{}};
}

void output(std::ostream& out, const Bytes& data) {
    out.write(reinterpret_cast<const char*>(data.data()),static_cast<std::streamsize>(data.size()));
}

void repair(const fs::path& path, const Bytes& original) {
    const bool little = original.at(0)=='I';
    const bool big = original.at(little ? 2 : 3)==43;
    const std::size_t field = big ? 8 : 4;
    const std::size_t length = big ? 8 : 2;
    const auto n = original.at(2*field+(little ? 0 : length-1));
    const auto link = 2*field+length+n*(big ? 20u : 12u);
    auto damaged = original;
    for (std::size_t j=0; j<field; ++j) {
        check(original.at(link+j)==0, "unexpected next link");
        damaged.at(link+j)=0xff;
    }
    const auto dir = path.parent_path().parent_path()/"repair-checks"/path.stem();
    check(fs::create_directories(dir),"repair directory");
    const auto input = dir/"disk.bin";
    std::ofstream file(input,std::ios::binary);
    output(file,damaged);
    file.close();
    check(file.good(),"source write");
    tif::Statistics stats;
    std::vector<tif::Recovered> found;
    check(tif::CarveFile(app::Wide(input.c_str()),app::Wide((dir/"source").c_str()),L"",L"",
                         true,false,true,stats,&found) && found.size()==1,"TIFF carving");
    const auto& item = found.front();
    check(item.inspection.invalidNextIfd && item.inspection.brokenNextPointerOffset==link &&
          item.inspection.brokenNextPointerBytes==field, "wrong damaged link");
    const auto fix = [&](const tif::Recovered& image) {
        tif::RepairResult proof;
        check(tif::AttemptRepair(image,app::Wide((dir/"copy").c_str()),proof,0,0,{},
              app::ImageValidation::VerifyTiffCandidate),"TIFF repair I/O");
        return proof;
    };
    auto inconsistent = item;
    inconsistent.inspection.littleEndian = !little;
    const auto denied = fix(inconsistent);
    check(denied.pixels==tif::PixelProof::not_requested && denied.status=="UNVERIFIED" &&
          denied.outputPath.empty(),"unverified byte order");
    std::wstring first;
    for (int k=0; k<2; ++k) {
        const auto proof = fix(item);
        check(proof.pixels==tif::PixelProof::complete,"incomplete native TIFF repair");
#ifdef _WIN32
        const auto legacy = tif::VerifyImage(app::Wide(path.c_str()),item.inspection.width,item.inspection.height);
        check(legacy=="DECODE_OK" || (big && legacy=="CODEC_UNAVAILABLE"), "unsupported Windows control");
        check(proof.status==(legacy=="DECODE_OK" ? "REPAIRED" : "REPAIRED_STRUCTURE_ONLY"),
              "unexpected TIFF repair verdict");
#else
        check(proof.status=="REPAIRED","portable TIFF pixel proof");
#endif
        check(!proof.outputPath.empty() && proof.outputPath!=first &&
              read(app::FilePath(proof.outputPath))==original,"different repaired TIFF");
        if (!k) first=proof.outputPath;
        check(read(app::FilePath(first))==original && read(input)==damaged &&
              read(app::FilePath(item.path))==damaged,"altered previous output");
    }
}

void inspect(const fs::path& path, std::ostream& log) {
    const auto key = path.stem().string();
    const auto file = read(path);
    const auto wide = app::Wide(path.c_str());
    tp::Options options;
    options.decode_pixels=false;
    const auto index = tp::validate_all(file,options);
    check(!index.summary.decode_attempted && !index.complete(),"structure-only admission");
    const auto w = index.pages.empty() ? 0u : index.pages.front().source_width;
    const auto h = index.pages.empty() ? 0u : index.pages.front().source_height;
    app::ImageValidation service;
    unsigned calls=0;
    const auto verification = service.Verify(wide,app::ValidationRoute::tiff,
        [&] { ++calls; return "ORIGINAL"; },w,h);
    const auto& r = verification.native.evidence;
    check(verification.native.admitted && verification.route==app::ValidationRoute::tiff &&
          r.format==nc::Format::TIFF && r.complete()==app::HasCompletePixelEvidence(r),"TIFF route");
    check(calls==(r.complete() ? 0u : 1u) && verification.usedFallback!=r.complete() &&
          verification.status==(r.complete() ? "DECODE_OK" : "ORIGINAL"), "TIFF fallback");
    auto rawPath=path;
    std::ofstream raw(rawPath.replace_extension(".pages"),std::ios::binary);
    log << "{\"name\":\"" << key << "\",\"fallback_calls\":" << calls << ",\"result\":";
    p51::report(log,r);
    log << ",\"graph\":";
    if (r.reason==nc::Reason::LIMIT_EXCEEDED) {
        check(!r.decode_attempted,"limit checked after decoding");
        log << "null";
    } else {
        const auto graph = tp::validate_all(file);
        p52::report(log,graph);
        check(r.status==graph.summary.status && r.reason==graph.summary.reason &&
              r.rectangle_digest==graph.summary.rectangle_digest,"application TIFF disagrees");
        for (const auto& page : graph.pages) {
            if (page.status!=nc::Status::FULL_DECODE) continue;
            const auto decoded=cpv::decode_tiff_selected(file,page.ifd_offset);
            check(decoded.width==page.width && decoded.height==page.height &&
                  decoded.pixels.size()==page.decoded_pixel_bytes,"page capture");
            output(raw,decoded.pixels);
        }
    }
    log << "}\n";
    raw.close();
    check(raw.good(),"TIFF output write");
    if (r.complete()) {
        for (auto pair : {std::pair(w+1,h),std::pair(w,h+1),std::pair(h,w)}) {
            const auto mismatch=service.Validate(wide,app::ValidationFamily::tiff,pair.first,pair.second).evidence;
            check(!mismatch.complete() && !mismatch.decode_attempted &&
                  mismatch.reason==nc::Reason::UNSUPPORTED_VARIANT,"accepted incorrect source dimensions");
        }
        check(read(path)==file,"TIFF changed");
        if (key.ends_with("-rgb")) repair(path,file);
    }
}

int run(const fs::path& root) {
    std::vector<fs::path> files;
    for (const auto& item:fs::directory_iterator(root))
        if (item.path().extension()==".tiff") files.push_back(item.path());
    std::sort(files.begin(),files.end());
    check(!files.empty(),"no fixtures");
    std::ofstream log(root.parent_path()/"results.jsonl",std::ios::binary);
    for (const auto& path:files) {
        try { inspect(path,log); }
        catch (...) { std::cerr << path << '\n'; throw; }
    }
    log.close();
    check(log.good(),"TIFF report write");
    return 0;
}
}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
        check(argc==2,"expected input directory");
        return run(fs::absolute(argv[1]));
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
