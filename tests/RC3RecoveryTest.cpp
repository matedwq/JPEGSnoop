// GPL-2.0-or-later. Native recovery, independent of Windows shell services.
#include "../source/native_app/ReviewRecovery.h"
#include "../source/native_app/Admission.h"
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/RecoveredMedia.h"
#include "../source/native_app/ValidationEvidence.h"
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <thread>
#include <array>
#include <atomic>
#include <chrono>
#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#error Native verification is required
#endif

namespace fs=std::filesystem;
namespace app=jpegsnoop::app;
namespace ad=app::admission;
namespace rv=app::review;
using State=rv::State;
void require(bool condition) {
    if (!condition) throw std::runtime_error("RC3 recovery invariant failed");
}
void verifyAdmission(const fs::path& root,const char* baseline,const char* progressive) {
    // Leave 128 MiB. A sequential 24 MiB frame needs no coefficient planes.
    // A progressive request for the same geometry must still queue.
    auto& pool=ad::Decoders();
    using ad::MiB;
    std::atomic<unsigned> completed{0};
    std::jthread task;
    {
        ad::Permit pressure;
        require(pressure.Try(pool,{640*MiB,1}));
        task=std::jthread([&] {
            for (const auto name:{baseline,progressive}) {
                const auto x=app::VerifyMedia((root/name).wstring(),{app::ValidationRoute::jpeg,3072,2048});
                require(app::HasCompletePixelEvidence(x.evidence));
                ++completed;
            }
        });
        for (unsigned j=0;j<3000 && !pool.Snapshot().waiting;++j)
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        require(completed==1 && pool.Snapshot().waiting==1);
    }
    task.join();
    require(completed==2 && !pool.Snapshot().active && !pool.Snapshot().held.bytes);
}
int main(int argc,char** argv) {
    try {
        require(argc==6);
        const fs::path inputs=argv[1],out=argv[2],primary=out/"originals",review=out/"review";
        const rv::Range range{std::stoull(argv[3]),std::stoull(argv[4])};
        const bool indexed=std::string(argv[5])=="index";
        if (fs::exists(inputs/"sequential.jpg")) verifyAdmission(inputs,"sequential.jpg","progressive.jpg");
        if (fs::exists(inputs/"long-sequential.jpg")) {
            verifyAdmission(inputs,"long-sequential.jpg","long-progressive.jpg");
            ad::JpegMemo same;
            app::MediaRequest request{app::ValidationRoute::jpeg,93,71};
            request.sameInput=&same;
            std::array<std::uint64_t,4> digests{};
            for (unsigned i : {0u,1u,2u,3u,1u,3u,0u,2u}) {
                const auto file=inputs/("tile-"+std::to_string(i)+".jpg");
                const auto x=app::VerifyMedia(file.wstring(),request);
                require(app::HasCompletePixelEvidence(x.evidence));
                const auto digest=x.evidence.canvas_digest;
                if (digests[i]) require(digests[i]==digest);
                else digests[i]=digest;
            }
            require(same.Hits()==4 && digests[0]!=digests[1]);
        }
        for (const auto* dir:{"GIF","BMP"}) fs::create_directories(primary/dir);
        fs::create_directories(review);
        rv::Index db;
        unsigned saved=0,reused=0,skipped=0;
        const auto observe=[&](const rv::Result& r) {
            require(r.state!=State::ioError);
            if (r.state==State::saved) ++saved;
            if (r.state==State::reused) ++reused;
            if (r.state==State::outside) ++skipped;
        };
        for (const auto& entry:fs::directory_iterator(inputs)) {
            const auto& p=entry.path();
            if (!entry.is_regular_file() || p.extension()==".jpg") continue;
            modernscan::Index index;
            modernscan::Statistics stats;
            if (indexed) require(modernscan::ScanFile(p.wstring(),index,stats));
            const auto* hits=indexed ? &index : nullptr;
            const auto stem=(primary/p.filename()).wstring();
            const auto path=(review/p.filename()).wstring();
            modernwebp::Statistics ws;
            std::vector<modernwebp::Recovered> web;
            require(modernwebp::CarveFile(p.wstring(),stem,L"",true,ws,&web,hits));
            for (const auto& image:web) {
                const auto& x=image.inspection;
                const auto decoded=modernwebp::VerifyImage(image.path,x.width,x.height,x.animated,x.frames);
                modernwebp::RepairResult repair;
                if (x.riffLengthMismatch && x.containerOk)
                    require(modernwebp::AttemptRepair(image,stem+L".standard",repair,0,0,{},
                        app::ImageValidation::VerifyWebpCandidate));
                if (decoded!="DECODE_OK" && (repair.status=="UNVERIFIED" || repair.status=="NO_CHANGE"))
                    observe(rv::Webp(image,path+L".webp",range));
            }
            modernextra::Statistics es;
            std::vector<modernextra::Recovered> extra;
            const auto visitor=[&](FILE* input,rv::Size off,rv::Size left) {
                const auto prefix=path+L"."+std::to_wstring(off);
                observe(rv::Dib(input,off,left,prefix+L".bmp",prefix+L".ico",range,db));
                return true;
            };
            require(modernextra::CarveFile(p.wstring(),stem,L"",{"BMP","GIF"},es,&extra,
                hits,0,0,nullptr,visitor));
            for (const auto& image:extra) {
                if (image.inspection.format!="GIF") continue;
                const auto decoded=modernextra::VerifyImage(image.path);
                modernextra::RepairResult repair;
                if (image.inspection.repairable)
                    require(modernextra::AttemptRepair(image,stem+L".standard",repair));
                if (decoded!="DECODE_OK" && (repair.status=="UNVERIFIED" || repair.status=="NO_CHANGE"))
                    observe(rv::Gif(image,path+L".gif",range));
            }
        }
        const auto s=ad::Decoders().Snapshot();
        require(!s.active && !s.waiting && !s.held.bytes && !s.held.work &&
                s.peak.bytes<=ad::DecodeLimit.bytes && s.peak.work<=ad::DecodeLimit.work);
        std::cout<<saved<<" "<<reused<<" "<<skipped<<"\n";
    } catch (const std::exception& ex) {
        std::cerr<<ex.what()<<"\n";
        return 1;
    }
}
