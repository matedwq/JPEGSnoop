// Native ISO BMFF property, component, pixel and extraction checks. GPL-2.0-or-later.
#include "../source/native_media/IsoMedia.h"
#include "../source/native_app/Document.h"
#include "../source/native_app/NativePaths.h"
#include "../source/HeifAvifRecovery.h"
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
template<class V,class F> void array(std::ostream& out,const V& values,F emit) {
    out << '[';
    bool first=true;
    for (const auto& value:values) {
        if (!first) out << ',';
        first=false;emit(value);
    }
    out << ']';
}
void graph(std::ostream& out,const media::Graph& g) {
    out << "{\"brand\":" << g.brand << ",\"primary\":" << g.primary << ",\"alpha\":" << g.alpha
        << ",\"timed\":" << g.timed << ",\"items\":";
    array(out,g.items,[&](const auto& item) {
        out << '[' << item.id << ',' << item.type << ',' << item.method << ',' << item.hidden
            << ',' << item.width << ',' << item.height << ',' << item.rows << ',' << item.columns
            << ',' << item.profile << ',' << item.chroma << ',' << item.depth << ',';
        array(out,item.extents,[&](auto e){out << '[' << e.offset << ',' << e.size << ']';});
        out << ']';
    });
    out << ",\"properties\":";
    array(out,g.properties,[&](auto p){out << '[' << p.type << ',' << p.range.offset << ',' << p.range.size << ']';});
    out << ",\"associations\":";
    array(out,g.associations,[&](auto a){out << '[' << a.id << ',' << a.index << ',' << a.essential << ']';});
    out << ",\"references\":";
    array(out,g.references,[&](const auto& r) {
        out << '[' << r.type << ',' << r.from << ',';
        array(out,r.to,[&](auto t){out << t;});
        out << ']';
    });
    out << '}';
}
void carve(const fs::path& root,const Bytes& input,const std::string& key,bool damagedNext) {
    const auto dest=root/(damagedNext ? "partial" : "extract")/key;
    for (const char* dir:{"HEIC","HEIF","AVIF"}) fs::create_directories(dest/dir);
    Bytes host(47,0x5d);
    host.insert(host.end(),input.begin(),input.end());
    // A printable fourcc after a large size describes a truncated next box.
    host.insert(host.end(),73,damagedNext ? 0x5d : 0xff);
    auto path=dest/"input.bin";
    write(path,host);
    modernheif::Statistics stats;
    std::vector<modernheif::Recovered> exports;
    check(modernheif::CarveFile(app::Wide(path.c_str()),app::Wide((dest/"item").c_str()),
          L"",{"HEIC","HEIF","AVIF"},false,stats,&exports),"HEIF extraction");
    check(exports.size()==1 && stats.complete==unsigned(!damagedNext) &&
          stats.partial==unsigned(damagedNext) && stats.exportedBytes==input.size(),
          "unexpected extraction count, size or damage");
    const auto& found=exports.front();
    check(found.inspection.bytes==input.size() && found.inspection.sourceOffset==47 &&
          read(fs::path(found.path))==input && read(path)==host,"extraction or source bytes");
}
void probe(const fs::path& file,bool extract,std::ostream& out,app::Document& display,app::Document& control) {
    auto key=file.stem().string();
    const auto data=read(file);
    const auto image=media::DecodeIso(data,{},true);
    const auto& r=image.evidence;
    if (!image.diagnostic.empty()) std::cout << key << ' ' << image.diagnostic << '\n';
    auto options=nc::Options{};
    options.decode_pixels=false;
    const auto index=media::DecodeIso(data,options);
    check(index.pixels.empty() && !index.evidence.complete() && !index.evidence.decode_attempted,"index only");
    if (r.complete()) {
        check(index.evidence.reason==nc::Reason::STRUCTURE_REQUESTED,"missing structure");
        check(!image.pixels.empty() && !image.components.empty() &&
              image.pixels.size()==r.decoded_pixel_bytes,"missing samples");
        options.decode_pixels=true;
        options.limits.input_bytes=data.size()-1;
        check(media::DecodeIso(data,options).evidence.reason==nc::Reason::LIMIT_EXCEEDED,"input limit");
        options.limits.input_bytes=data.size();
        options.limits.frame_bytes=1;
        check(media::DecodeIso(data,options).evidence.reason==nc::Reason::LIMIT_EXCEEDED,"frame limit");
        options.limits.frame_bytes=nc::Limits{}.frame_bytes;
        options.limits.composited_bytes=1;
        check(media::DecodeIso(data,options).evidence.reason==nc::Reason::LIMIT_EXCEEDED,"work limit");
    } else check(image.pixels.empty() && image.components.empty(),"partial pixels exposed");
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
    if (extract) for (bool damage:{false,true}) carve(file.parent_path().parent_path(),data,key,damage);
    check(read(file)==data,"input mutated");
    out << std::boolalpha << "{\"name\":\"" << key << "\",\"result\":";
    p51::report(out,r);
    out << ",\"graph\":";
    graph(out,image.graph);
    out << ",\"extracted\":" << extract << "}\n";
    auto target=file;
    write(target.replace_extension(".bgra"),image.pixels);
    write(target.replace_extension(".yuv"),{reinterpret_cast<const std::uint8_t*>(image.components.data()),
                                           image.components.size()*2});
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
    for (const auto& f:fs::directory_iterator(files)) if (f.path().extension()==".iso") inputs.push_back(f.path());
    std::sort(inputs.begin(),inputs.end());
    for (const auto& f:inputs) {
        try { probe(f,selected.contains(f.stem().string()),log,document,control); }
        catch (...) { std::cerr << f << '\n'; throw; }
    }
    log.close();
    check(log.good(),"ISO report write");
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
