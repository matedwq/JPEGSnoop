// Native high-precision header, pixel and extraction checks. GPL-2.0-or-later.
#include "../source/native_media/Still.h"
#include "../source/native_app/Document.h"
#include "../source/native_app/NativePaths.h"
#include "../source/ExtraImageRecovery.h"
#include "P51Report.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <set>
#include <stdexcept>

namespace {
namespace fs = std::filesystem;
namespace app = jpegsnoop::app;
namespace core = jpegsnoop::core;
namespace nc = jpegsnoop::codecs;
namespace forensic = jpegsnoop::forensic;
using Bytes = std::vector<std::uint8_t>;
using U64 = std::uint64_t;

void check(bool ok,const char* message) {
    if (!ok) throw std::runtime_error(message);
}
Bytes read(const fs::path& path) {
    std::ifstream f(path,std::ios::binary);
    check(f.good(),"source open");
    return {std::istreambuf_iterator<char>(f),{}};
}
void write(const fs::path& path,std::span<const std::uint8_t> data) {
    std::ofstream f(path,std::ios::binary);
    f.write(reinterpret_cast<const char*>(data.data()),static_cast<std::streamsize>(data.size()));
    f.close();
    check(f.good(),"capture write");
}

namespace media=jpegsnoop::media;
void carve(const fs::path& root,const Bytes& input,const std::string& key,const std::string& type) {
    const auto dest=root/"extract"/key;
    fs::create_directories(dest/type);
    Bytes host(47,0xff);
    for (int i=0;i<2;++i) {
        host.insert(host.end(),input.begin(),input.end());
        host.insert(host.end(),73,0xee);
    }
    auto path=dest/"input.bin";
    write(path,host);
    modernextra::Statistics stats;
    std::vector<modernextra::Recovered> exports;
    check(modernextra::CarveFile(app::Wide(path.c_str()),app::Wide((dest/"item").c_str()),L"",
          {type},stats,&exports),"carve");
    check(exports.size()==1 && stats.complete==1 && stats.partial==0 && stats.duplicates==1,
          "extraction count, duplicates or damage");
    const auto& found=exports.front();
    check(found.inspection.format==type && found.inspection.bytes==input.size() &&
          found.inspection.sourceOffset==47 && read(fs::path(found.path))==input && read(path)==host,
          "extraction or source bytes");
}
void carveXl(const fs::path& root,const Bytes& input,const std::string& key) {
    const auto dest=root/"extract"/key;
    fs::create_directories(dest/"JXL");
    const bool raw=input.front()==255;
    const auto start=raw ? 0u : 47u;
    Bytes host(input.size()+(raw ? 0u : 120u),0xee);
    std::fill_n(host.begin(),start,static_cast<std::uint8_t>(0xff));
    std::copy(input.begin(),input.end(),host.begin()+start);
    auto path=dest/(raw ? "input.jxl" : "input.bin");
    write(path,host);
    modernextra::Statistics stats;
    std::vector<modernextra::Recovered> exports;
    check(modernextra::CarveFile(app::Wide(path.c_str()),app::Wide((dest/"item").c_str()),L"",
          {"JXL"},stats,&exports),"JXL carve");
    check(exports.size()==1 && stats.complete==unsigned(!raw) && stats.partial==unsigned(raw) &&
          stats.duplicates==0,"JXL carving semantics");
    const auto& found=exports.front();
    check(found.inspection.format=="JXL" && found.inspection.bytes==input.size() &&
          found.inspection.sourceOffset==(raw ? 0u : 47u) && read(fs::path(found.path))==input &&
          read(path)==host,"JXL source or export changed");
}
void probe(const fs::path& file,bool extract,std::ostream& out,app::Document& display,app::Document& control) {
    auto key=file.stem().string();
    const auto data=read(file);
    const auto image=media::DecodeStill(data,{},true);
    const bool xl=image.kind==media::Kind::jxl;
    const auto& r=image.evidence;
    if (!image.diagnostic.empty()) std::cout << key << ' ' << image.diagnostic << '\n';
    auto options=nc::Options{};
    options.decode_pixels=false;
    const auto index=media::DecodeStill(data,options);
    check(index.pixels.empty() && !index.evidence.complete() && !index.evidence.decode_attempted,"index only");
    if (r.complete()) {
        check(index.evidence.reason==nc::Reason::STRUCTURE_REQUESTED,"missing structure");
        check(!image.pixels.empty() && image.pixels.size()*r.coverage.expected_frames==r.decoded_pixel_bytes &&
              (xl ? image.canvases.size()==r.decoded_pixel_bytes : image.pixels.size()==r.decoded_pixel_bytes),
              "missing samples");
        if (xl) {
            nc::Options limited;
            limited.limits.frames=r.coverage.expected_frames-1;
            check(media::DecodeStill(data,limited).evidence.reason==nc::Reason::LIMIT_EXCEEDED,"frame count");
            limited.limits.frames=r.coverage.expected_frames;
            limited.limits.retained_animation_bytes=r.decoded_pixel_bytes-1;
            check(media::DecodeStill(data,limited,true).evidence.reason==nc::Reason::LIMIT_EXCEEDED,"retention");
        }
        options.decode_pixels=true;
        options.limits.input_bytes=data.size()-1;
        check(media::DecodeStill(data,options).evidence.reason==nc::Reason::LIMIT_EXCEEDED,"input limit");
        options.limits.input_bytes=data.size();
        options.limits.frame_bytes=1;
        check(media::DecodeStill(data,options).evidence.reason==nc::Reason::LIMIT_EXCEEDED,"frame limit");
        options.limits.frame_bytes=nc::Limits{}.frame_bytes;
        options.limits.composited_bytes=1;
        check(media::DecodeStill(data,options).evidence.reason==nc::Reason::LIMIT_EXCEEDED,"work limit");
    } else check(image.pixels.empty() && image.canvases.empty() && image.delays.empty(),"partial pixels exposed");
    const auto wide=app::Wide(file.c_str());
    display.ResetGuiDocument();
    control.ResetGuiDocument();
    check(!display.HasDisplayRaster() && control.Analyze(wide) && display.Analyze(wide,true),"document load");
    check(control.Log().Count()==display.Log().Count() && !display.IsOpen(),"forensic log or open handle");
    for (std::size_t i=0;i<control.Log().Count();++i) {
        auto* a=control.Log().Get(i); auto* b=display.Log().Get(i);
        check(a->text==b->text && a->color==b->color,"forensic report changed");
    }
    check(!display.CameraPreviewRange().bytes && display.HasDisplayRaster()==r.complete(),"document coverage");
    if (r.complete()) {
        auto view=display.Preview();
        check(view.imageReady && view.image.Valid() && !view.imageIsJpeg && !view.histogramsEnabled &&
              !view.mcuGrid && view.validWidth==r.width && view.validHeight==r.height,"display validity");
        const auto stride=std::size_t(r.width)*4;
        for (unsigned y=0;y<r.height;++y) {
            auto first=image.pixels.data()+stride*y;
            check(std::equal(first,first+stride,view.image.pixels.data()+stride*(r.height-1-y)),"DIB pixel mismatch");
        }
    }
    const std::string family=xl ? "JXL" : image.kind==media::Kind::jp2 ? "JP2" :
                             image.kind==media::Kind::j2k ? "J2K" : "UNKNOWN";
    if (extract && xl) carveXl(file.parent_path().parent_path(),data,key);
    if (extract && !xl) carve(file.parent_path().parent_path(),data,key,family);
    check(read(file)==data,"input mutated");
    out << std::boolalpha << "{\"name\":\"" << key << "\",\"result\":";
    p51::report(out,r);
    out << ",\"family\":\"" << family << "\",\"precision\":" << image.depth
        << ",\"components\":" << image.components << ",\"levels\":" << image.levels
        << ",\"layers\":" << image.layers << ",\"order\":" << image.order << ",\"tiles\":" << image.tiles
        << ",\"parts\":" << image.parts << ",\"boxes\":" << image.boxes
        << ",\"reversible\":" << image.reversible << ",\"mct\":" << image.transformed
        << ",\"ht\":" << image.highThroughput << ",\"indexed\":" << image.indexed
        << ",\"offset\":" << image.offset << ",\"length\":" << image.length;
    if (xl) {
        out << ",\"loops\":" << image.loops << ",\"alpha\":" << image.alpha
            << ",\"orientation\":" << image.orientation << ",\"modular\":" << image.modular
            << ",\"animated\":" << image.animated << ",\"fragments\":[";
        for (std::size_t i=0;i<image.fragments.size();++i)
            out << (i ? ",[" : "[") << image.fragments[i].offset << ',' << image.fragments[i].length << ']';
        out << "],\"delays\":[";
        for (std::size_t i=0;i<image.delays.size();++i)
            out << (i ? "," : "") << image.delays[i];
        out << ']';
    }
    out << ",\"extracted\":" << extract << "}\n";
    auto target=file;
    write(target.replace_extension(".bgra"),xl ? image.canvases : image.pixels);
}
int run(const fs::path& root) {
    const auto files=root/"fixtures";
    std::ifstream manifest(root/"extract.txt");
    std::set<std::string> selected;
    for (std::string key; manifest>>key;) selected.insert(key);
    check(!selected.empty(),"missing manifest");
    std::ofstream log(root/"results.jsonl",std::ios::binary);
    app::Configuration config,baseline;
    config.bInteractive=baseline.bInteractive=true;
    config.bDecodeScanImg=baseline.bDecodeScanImg=true;
    forensic::SignatureDatabase signatures;
    app::Document document(config,signatures),control(baseline,signatures);
    std::vector<fs::path> inputs;
    for (const auto& f:fs::directory_iterator(files)) if (f.path().extension()==".still") inputs.push_back(f.path());
    std::sort(inputs.begin(),inputs.end());
    for (const auto& f:inputs) {
        try { probe(f,selected.contains(f.stem().string()),log,document,control); }
        catch (...) { std::cerr << f << '\n'; throw; }
    }
    log.close();
    check(log.good(),"pixel report write");
    return 0;
}
}
#ifdef _WIN32
int wmain(int argc,wchar_t** argv) {
#else
int main(int argc,char** argv) {
#endif
    try { check(argc==2,"expected test directory"); return run(fs::absolute(argv[1])); }
    catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
