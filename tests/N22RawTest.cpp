// Exact embedded JPEG and recovery source range checks. GPL-2.0-or-later.
#include "../source/native_app/CameraIndex.h"
#include "../source/native_app/Document.h"
#include "../source/native_app/NativePaths.h"
#include "../source/CameraRawRecovery.h"
#include "../source/TiffDngRecovery.h"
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

void carve(const fs::path& root,const std::string& family,const Bytes& input) {
    check(fs::create_directories(root),"carve root");
    Bytes disk{0,1,2,3,4,5,6};
    disk.insert(disk.end(),input.begin(),input.end());
    disk.insert(disk.end(),{0,255,1,2,3,4,5,6,7,8,9,10});
    disk.insert(disk.end(),input.begin(),input.end());
    const auto file=root/"disk.bin";
    write(file,disk);
    modernscan::Index scan;
    modernscan::Statistics statsIndex;
    check(modernscan::ScanFile(app::Wide(file.c_str()),scan,statsIndex),"unified scan");
    for (auto at:{std::size_t(7),19+input.size()})
        check(scan.MayContain(family=="DNG" ? modernscan::Family::Tiff : modernscan::Family::Raw,
                              at,at+1),"missing candidate in unified scan");
    for (bool indexed:{false,true}) {
        const auto* hints=indexed ? &scan : nullptr;
        const auto target=indexed ? root/"indexed" : root;
        const auto folder=target/family;
        check(fs::create_directories(folder),"carve directory");
        std::size_t count=0;
        const auto verify=[&](const auto& found) {
            for (const auto& image:found) {
                const auto& r=image.inspection;
                check(r.complete && r.bytes==input.size() &&
                      r.sourceOffset==(count ? 19+input.size() : 7) &&
                      read(app::FilePath(image.path))==input,"source range changed during extraction");
                ++count;
            }
        };
        if (family=="DNG") {
            moderntiff::Statistics stats;
            std::vector<moderntiff::Recovered> found;
            check(moderntiff::CarveFile(app::Wide(file.c_str()),L"",app::Wide((folder/"source").c_str()),
                                        L"",false,true,true,stats,&found,hints),"DNG scan");
            verify(found);
        } else {
            modernraw::Statistics stats;
            std::vector<modernraw::Recovered> found;
            check(modernraw::CarveFile(app::Wide(file.c_str()),app::Wide((target/"source").c_str()),
                                       L"",{family},true,stats,&found,hints),"camera scan");
            verify(found);
        }
        check(count==2 && read(file)==disk,"extraction count or modified source");
    }
}

void largeOffsets(Bytes data) {
    // Lift an existing sample and the end of its 64-bit mdat by 4 GiB.
    struct VirtualFile final : core::RandomAccessReader {
        Bytes prefix,tail;
        U64 length=0, transferred=0;
        bool shorten=false;
        U64 Size() const noexcept override { return length; }
        core::ReadResult ReadAt(U64 at,std::span<std::uint8_t> dst) override {
            check(core::ByteRange{at,dst.size()}.Fits(length),"large input overread");
            for (auto& b:dst) {
                if (at<prefix.size()) b=prefix[static_cast<std::size_t>(at)];
                else if (at>=length-tail.size()) b=tail[static_cast<std::size_t>(at-(length-tail.size()))];
                else b=0;
                ++at;
            }
            transferred+=dst.size();
            return {dst.size()-(shorten ? 1u : 0u),core::IoError::none};
        }
    } file;
    const auto find=[&](std::string_view name) {
        const auto pos=std::search(data.begin(),data.end(),name.begin(),name.end());
        check(pos!=data.end(),"missing co64 fixture");
        return static_cast<std::size_t>(pos-data.begin());
    };
    const auto mdat=find("mdat"), address=find("co64")+12;
    check(data.at(mdat+7)==0 && data.at(address+3)==0,"unexpected high bits");
    data[mdat+7]=data[address+3]=1;
    file.prefix.assign(data.begin(),data.begin()+static_cast<std::ptrdiff_t>(mdat+12));
    file.tail.assign(data.begin()+static_cast<std::ptrdiff_t>(mdat+12),data.end());
    file.length=(U64(1)<<32)+data.size();
    const auto index=app::IndexCamera(file);
    const auto image=app::DecodeCameraPreview(file,index);
    check(index.Indexed() && index.extent==file.Size() && image.jpeg.evidence.complete() &&
          image.source.offset>0xffffffffULL && image.source.bytes==file.Size()-image.source.offset &&
          file.transferred<16384,"large co64 preview");
    file.shorten=true;
    const auto failed=app::IndexCamera(file);
    check(failed.reason==nc::Reason::RESOURCE_UNAVAILABLE && failed.ranges.empty() &&
          !app::DecodeCameraPreview(file,index).jpeg.evidence.complete(),"short read admitted");
}

void probe(const fs::path& file,bool extract,std::ostream& out,app::Document& display,app::Document& control) {
    const auto key=file.stem().string();
    const auto input=read(file);
    const auto wide=app::Wide(file.c_str());
    core::ReadOnlyFileReader reader;
    core::IoError error{};
    check(reader.Open({wide,input.size()},error),"read-only camera input");
    const auto index=app::IndexCamera(reader);
    const auto image=app::DecodeCameraPreview(reader,index);
    reader.Close();
    check(index.status!=nc::Status::FULL_DECODE,"composite RAW decode claim");
    display.ResetGuiDocument();
    control.ResetGuiDocument();
    check(!display.HasDisplayRaster() && !display.CameraPreviewRange().bytes,"stale preview");
    check(control.Analyze(wide) && display.Analyze(wide,true) && !display.IsOpen(),"document analysis");
    const auto& log=display.Log();
    const auto& expected=control.Log();
    check(log.Count()>0 && log.Count()==expected.Count(),"preview changed forensic report");
    for (std::size_t i=0; i<log.Count(); ++i)
        check(log.Get(i)->text==expected.Get(i)->text && log.Get(i)->color==expected.Get(i)->color,
              "different report text");
    const auto view=display.Preview();
    const auto range=display.CameraPreviewRange();
    const auto& jpeg=image.jpeg;
    const bool full=jpeg.evidence.complete();
    check(full==display.HasDisplayRaster() && range.offset==image.source.offset &&
          range.bytes==image.source.bytes,"missing or stale document camera range");
    if (full) {
        check(view.imageReady && view.image.Valid() && !view.imageIsJpeg && !view.histogramsEnabled &&
              !view.mcuGrid && view.validWidth==jpeg.evidence.width &&
              view.validHeight==jpeg.evidence.height,"camera preview ownership");
        const auto stride=std::size_t(view.validWidth)*4;
        for (std::size_t y=0; y<view.validHeight; ++y) {
            const auto* first=jpeg.pixels.data()+y*stride;
            check(std::equal(first,first+stride,view.image.pixels.data()+(view.validHeight-y-1)*stride),
                  "document pixels");
        }
        write(file.parent_path()/(key+".bgra"),jpeg.pixels);
    }
    if (extract) {
        check(index.Indexed(),"failed index for extraction");
        carve(file.parent_path().parent_path()/"carved"/key,std::string(index.family),input);
    }
    check(read(file)==input,"source modified");
    if (key=="CR3-co64") largeOffsets(input);
    out << "{\"key\":\"" << key << "\",\"family\":\"" << index.family << "\",\"status\":\""
        << nc::name(index.status) << "\",\"reason\":\"" << nc::name(index.reason)
        << "\",\"extent\":" << index.extent << ",\"read\":" << index.metadataRead
        << ",\"entries\":" << index.entries << ",\"directories\":" << index.directories
        << ",\"shared\":" << index.shared << ",\"orientation\":" << index.orientation
        << ",\"attempts\":" << image.attempted << ",\"decoded\":" << image.decoded
        << ",\"offset\":" << range.offset << ",\"bytes\":" << range.bytes << ",\"ranges\":[";
    bool first=true;
    for (const auto& r:index.ranges) {
        check(r.source.Fits(input.size()),"invalid camera span");
        if (!first) out << ',';
        first=false;
        out << '[' << static_cast<unsigned>(r.kind) << ',' << r.tag << ',' << r.source.offset
            << ',' << r.source.bytes << ']';
    }
    out << "],\"jpeg\":";
    p51::report(out,jpeg.evidence);
    out << "}\n";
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
    for (const auto& f:fs::directory_iterator(files)) if (f.path().extension()==".raw") inputs.push_back(f.path());
    std::sort(inputs.begin(),inputs.end());
    for (const auto& f:inputs) {
        try { probe(f,selected.contains(f.stem().string()),log,document,control); }
        catch (...) { std::cerr << f << '\n'; throw; }
    }
    log.close();
    check(log.good(),"camera report write");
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
