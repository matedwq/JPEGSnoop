// Direct public recovery APIs from the native configuration. GPL-2.0-or-later.
#include "../source/native_app/RecoveredMedia.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/NativePaths.h"
#include "../source/JpegIntegrity.h"
#include "../source/PngRecovery.h"
#include "../source/SafeExport.h"
#include "../source/WebpRecovery.h"
#include "../source/TiffDngRecovery.h"
#include "../source/CameraRawRecovery.h"
#include "../source/HeifAvifRecovery.h"
#include "../source/ExtraImageRecovery.h"
#include "P51Report.h"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#error This probe must use the native verification build
#endif
namespace fs=std::filesystem;
namespace app=jpegsnoop::app;
namespace nc=jpegsnoop::codecs;
using R=app::ValidationRoute;
void require(bool ok,const char* why) {if (!ok) throw std::runtime_error(why);}
R route(const std::string& name) {
    for (unsigned i=0;i<static_cast<unsigned>(R::excluded);++i)
        if (app::RouteInfo(static_cast<R>(i)).name==name) return static_cast<R>(i);
    throw std::runtime_error("Unexpected route");
}
void check(const fs::path& root) {
    std::ifstream list(root/"manifest.txt");
    std::ofstream out(root/"trace.jsonl",std::ios::binary);
    std::string name,type;
    unsigned frames=0;
    while (list>>name>>type>>frames) {
        const auto file=root/(name+".input");
        const auto path=app::Wide(file.c_str());
        const R family=route(type);
        app::MediaRequest request{family,0,0,frames,frames!=0};
        request.bytes=fs::file_size(file);
        auto proof=app::VerifyMedia(path,request);
        const auto& r=proof.evidence;
        bool header=false;
        if (r.complete()) {
            require(proof.route==family && app::HasCompletePixelEvidence(r),"Image identity or proof");
            auto deny=request;
            ++deny.bytes;
            require(!app::VerifyMedia(path,deny).evidence.complete(),"Wrong extent accepted");
        }
        std::string status=proof.Status(),backend,detail;
        switch (family) {
        case R::jpeg: {
            modernjpeg::IntegrityResult result;
            require(modernjpeg::AnalyzeIntegrity(path,result) && result.bytes==request.bytes,"Inspect JPEG");
            header=result.structureComplete;
            backend=result.decoder;
            if (backend=="NATIVE_MJPEG_OK") {
                require(header && !result.huffmanTables && result.decoderAcceptedAllRows &&
                        result.decodedRows==result.height && result.verdict=="DECODE_OK","Abbreviated SOF0");
            } else if (header) {
                require(result.decoderAcceptedAllRows==r.complete() &&
                        result.decodedRows==(r.complete() ? r.height : 0) &&
                        (backend=="NATIVE_OK")==r.complete() &&
                        (result.verdict=="DECODE_OK")==r.complete(),"JPEG scanlines");
                if (r.complete()) {
                    auto deny=request;
                    deny.scans=result.scans+1;
                    require(!app::VerifyMedia(path,deny).evidence.complete(),"Incorrect scan count");
                }
            } else require(backend=="NOT_RUN" && !result.decoderAcceptedAllRows,"Invalid JPEG header accepted");
            break;
        }
        case R::png: case R::apng:
            require(modernpng::VerifyDefaultImage(path,r.width,r.height,detail)==r.complete(),"PNG repair gate");
            if (r.complete()) require(!modernpng::VerifyDefaultImage(path,r.width+1,r.height,detail),"PNG geometry");
            break;
        case R::webp:
            require(modernwebp::VerifyImage(path,r.width,r.height,frames!=0,frames)==status,"WebP verifier");
            if (r.complete()) require(modernwebp::VerifyImage(path,r.width,r.height,true,frames+1)!="DECODE_OK",
                                      "WebP timeline");
            break;
        case R::dng: case R::tiff:
            require(moderntiff::VerifyImage(path,0,0,family==R::dng)==status,"TIFF verifier");break;
        case R::camera_raw:
            require(modernraw::VerifyImage(path,0,0)==status && !r.complete(),"Camera verifier");break;
        case R::avif: case R::heic: case R::heif:
            require(modernheif::VerifyImage(path,&backend)==status,"ISO verifier");
            if (r.complete()) require(backend==(family==R::avif ? "NATIVE_AVIF" : "NATIVE_HEIF"),"ISO backend");
            break;
        default:
            require(modernextra::VerifyImage(path)==status,"Extra verifier");break;
        }
        out << std::boolalpha << "{\"id\":\"" << name << "\",\"type\":\"" << type
            << "\",\"backend\":\"" << backend << "\",\"markers\":" << header << ",\"previews\":"
            << proof.previews << ",\"status\":\"" << status << "\",\"result\":";
        p51::report(out,r);
        out << "}\n";
    }
    out.close();
    require(list.eof() && !name.empty() && out.good(),"Verifier evidence");
}
void repairs(const fs::path& root) {
    // Each row of these grayscale controls has four DC=0 / EOB pairs.
    // The prefix proof is independent of the public decoder verdict.
    std::ofstream prefix(root/"prefix.tsv",std::ios::binary);
    for (const auto* sample:{"short","half","code","excess","long","whole"}) {
        const auto file=root/(std::string(sample)+".jpeg");
        const auto path=app::Wide(file.c_str());
        const auto length=fs::file_size(file);
        const auto strict=app::VerifyMedia(path,{R::jpeg,32,64});
        const auto damage=app::InspectJpegDamage(path,length,32,64,true);
        require(!app::InspectJpegDamage(path,length,32,64,false).prefixRows &&
                !app::InspectJpegDamage(path,length+1,32,64,true).prefixRows &&
                !app::InspectJpegDamage(path,length,32,65,true).prefixRows,
                "prefix accepted without matching identity");
        prefix<<sample<<'\t'<<strict.evidence.complete()<<'\t'<<damage.prefixRows<<'\n';
    }
    prefix.close();
    require(prefix.good(),"prefix evidence");
    std::ifstream manifest(root/"cases.txt");
    std::ofstream out(root/"outcomes.tsv",std::ios::binary);
    std::string name;
    while (manifest>>name) {
        const auto input=root/"inputs"/name;
        const auto path=app::Wide(input.c_str());
        const auto stem=app::Wide((root/"copies"/name).c_str());
        std::string status;
        std::wstring output;
        unsigned rows=0;
        if (name.ends_with(".jpg")) {
            modernjpeg::RepairResult r;
            require(modernjpeg::RepairExistingJpeg(path,stem,r,nullptr,0,0,{},
                app::ImageValidation::VerifyJpegCandidate),"JPEG recovery");
            status=r.status;
            output=r.outputPath;
            rows=r.after.verifiedPrefixRows;
            if (status=="SALVAGED") {
                require(rows && rows<=r.after.height && !r.after.decoderAcceptedAllRows &&
                    !r.after.decodedRows && r.after.verdict=="SUSPECT" &&
                    r.pixels==modernjpeg::PixelProof::failed,"partial JPEG promoted to verified");
            } else if (status=="REPAIRED") {
                require(!rows && r.after.decoderAcceptedAllRows &&
                    r.pixels==modernjpeg::PixelProof::complete,"weak JPEG proof");
            }
        } else {
            modernpng::Statistics stats;
            std::vector<modernpng::Recovered> files;
            require(modernpng::CarveFile(path,app::Wide((root/"raw"/name).c_str()),L"",
                true,true,true,stats,&files) && files.size()==1,"PNG extraction");
            modernpng::RepairResult r;
            require(modernpng::AttemptRepair(files[0],stem,r),"PNG recovery");
            require(r.prefixSamples <= std::uint64_t(files[0].inspection.width)*files[0].inspection.height,
                    "impossible raster prefix");
            rows=static_cast<unsigned>(r.prefixSamples);
            status=r.status;
            output=r.outputPath;
            if (status=="SALVAGED")
                require(!r.defaultImageDecoded && !app::VerifyMedia(output,{R::png}).evidence.complete(),
                    "damaged PNG reported as pristine");
        }
        out<<name<<'\t'<<status<<'\t'<<rows<<'\t'
           <<(output.empty()?"-":app::FilePath(output).filename().string())<<'\n';
    }
    out.close();
    require(manifest.eof() && !name.empty() && out.good(),"damage trace");
}
#ifdef _WIN32
// Exercise the Windows private-name transition independently of the decoder.
void stageRepair(const fs::path& root) {
    namespace io=safeexport::detail;
    const auto folder=root/L"grades";
    require(fs::create_directory(folder),"stage directory");
    const auto target=(folder/L"existing.png").wstring();
    auto path=io::ShortTemporaryName((root/L"candidate").wstring(),0);
    io::TemporaryCleanup cleanup(path);
    const auto original=path;
    const auto identity=[](const std::wstring& name) {
        const auto h=CreateFileW(name.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,
                                 OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        require(h!=INVALID_HANDLE_VALUE,"file identity open");
        BY_HANDLE_FILE_INFORMATION info{};
        const auto ok=GetFileInformationByHandle(h,&info);
        require(CloseHandle(h) && ok && info.nNumberOfLinks==1,"private name count");
        return std::pair{info.nFileIndexHigh,info.nFileIndexLow};
    };
    {std::ofstream f(fs::path(target),std::ios::binary);f<<"prior";}
    {std::ofstream f(fs::path(path),std::ios::binary);f<<"verified";}
    cleanup.owned=true;
    const auto before=identity(path);
    require(!io::StageClosedRepair(path,(root/L"missing"/L"target.png").wstring()) &&
            path==original && identity(path)==before,"fallback lost original");
    require(io::StageClosedRepair(path,target) && !fs::exists(original) && identity(path)==before &&
            fs::path(path).parent_path()==folder,"closed repair did not follow file identity");
    const auto local=path;
    require(io::StageClosedRepair(path,target) && path==local && identity(path)==before,
            "local candidate relinked");
    bool exists=false;
    require(!io::Publish(path,target,exists) && exists && identity(path)==before,"overwrite");
    const auto fresh=io::CandidateName(target,1);
    require(io::Publish(path,fresh,exists) && !fs::exists(path) && identity(fresh)==before,"publication");
    cleanup.owned=false;
    std::string oldBytes,newBytes;
    std::ifstream{fs::path(target)}>>oldBytes;
    std::ifstream{fs::path(fresh)}>>newBytes;
    require(oldBytes=="prior" && newBytes=="verified","old or new content changed");
    auto input=io::OpenRead(fresh);
    const auto stale=(root/L"missing"/L"previous.png").wstring();
    for (const auto* hint : {&stale,&fresh}) {
        std::wstring privateName;
        io::TemporaryCleanup guard(privateName);
        require(io::WritePrivateRange(input.get(),0,8,original,privateName,guard,nullptr,
                [](FILE*) {return true;},hint),"exclusive private creation");
        require(guard.owned && fs::path(privateName).parent_path()==(hint==&stale ? root : folder) &&
                identity(privateName)!=before && identity(fresh)==before,"incorrect directory hint");
    }
}
#endif
int main(int argc,char** argv) {
    try {
#ifdef _WIN32
        if (argc==3 && std::string(argv[2])=="stage") {
            stageRepair(fs::absolute(argv[1]));
            return 0;
        }
#endif
        if (argc==3 && std::string(argv[2])=="damage") repairs(fs::absolute(argv[1]));
        else {require(argc==2,"Test directory");check(fs::absolute(argv[1]));}
    }
    catch (const std::exception& e) {std::cerr << e.what() << '\n';return 1;}
}
