// Direct public recovery APIs from the native configuration. GPL-2.0-or-later.
#include "../source/native_app/RecoveredMedia.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_app/NativePaths.h"
#include "../source/JpegIntegrity.h"
#include "../source/PngRecovery.h"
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
int main(int argc,char** argv) {
    try { require(argc==2,"Test directory");check(fs::absolute(argv[1])); }
    catch (const std::exception& e) {std::cerr << e.what() << '\n';return 1;}
}
