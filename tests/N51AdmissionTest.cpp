// Native process admission, FIFO, Stop and immutable JPEG stress.
#include "../source/native_app/Admission.h"
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/RecoveredMedia.h"
#include "../source/ExtraImageRecovery.h"
#include "../source/PngRecovery.h"
#include "../source/TiffDngRecovery.h"
#include "../source/WebpRecovery.h"
#include "../source/native_app/NativePaths.h"
#include "../source/JpegIntegrity.h"
#include "../source/SafeExport.h"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <latch>
#include <stdexcept>
#include <thread>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#include <psapi.h>
#else
#include <sys/resource.h>
#endif
#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#error The recovery module under test must be the native configuration
#endif

namespace app=jpegsnoop::app;
namespace ad=app::admission;
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
using namespace std::chrono_literals;
void check(bool ok,const char* message) {if (!ok) throw std::runtime_error(message);}
template<class Test> bool until(Test condition) {
    const auto end=Clock::now()+15s;
    while (!condition()) {
        if (Clock::now()>=end) return false;
        std::this_thread::sleep_for(1ms);
    }
    return true;
}
bool empty(const ad::Statistics& s) {
    return !s.held.bytes && !s.held.work && !s.active && !s.waiting;
}
void ordering() {
    ad::Pool pool({64,96},3);
    ad::Permit invalid;
    check(!invalid.Try(pool,{0,1}) && !invalid.Try(pool,{1,0}) &&
        !invalid.Try(pool,{UINT64_MAX,1}) && !invalid.Wait(pool,{1,UINT64_MAX}),"cost overflow");
    std::atomic<unsigned> order{0};
    std::atomic<bool> bypass{false},first{false},second{false};
    std::jthread large,smallerJob;
    {
        ad::Permit held,reentrant;
        check(held.Try(pool,{32,32}) && !held.Try(pool,{1,1}) &&
              !reentrant.Wait(pool,{1,1}),"duplicate reservation");
        large=std::jthread([&] {
            ad::Permit ticket;
            first=ticket.Wait(pool,{64,96}) && ++order==1;
        });
        check(until([&]{return pool.Snapshot().waiting==1;}),"large job absent");
        smallerJob=std::jthread([&] {
            ad::Permit ticket;
            bypass=ticket.Try(pool,{1,1});
            second=ticket.Wait(pool,{1,1}) && ++order==2;
        });
        check(until([&]{return pool.Snapshot().waiting==2;}),"small job bypass");
    }
    large.join();smallerJob.join();
    check(!bypass && first && second && empty(pool.Snapshot()),"FIFO order or release");
    // Independently exhaust each dimension while leaving slots available.
    for (ad::Charge cost: {ad::Charge{64,1},ad::Charge{1,96}}) {
        ad::Permit full;
        check(full.Wait(pool,cost),"single budget");
        std::jthread attempt([&]{ad::Permit t; bypass=t.Try(pool,{1,1});});
        attempt.join();
        check(!bypass,"single budget bypass");
    }
    // Removing a blocked head must admit the now-eligible next job
    // even while the original reservation is still held.
    std::atomic<bool> stop{false},withdrawn{false},next{false};
    std::jthread head,tail;
    {
        ad::Permit firstJob;
        check(firstJob.Wait(pool,{32,32}),"head control");
        head=std::jthread([&]{ad::Permit t;withdrawn=!t.Wait(pool,{64,96},&stop);});
        check(until([&]{return pool.Snapshot().waiting==1;}),"missing cancellable head");
        tail=std::jthread([&]{ad::Permit t;next=t.Wait(pool,{1,1});});
        check(until([&]{return pool.Snapshot().waiting==2;}),"missing follower");
        stop=true;
        check(until([&]{return withdrawn && next;}),"did not remove cancelled head");
    }
    head.join();tail.join();
    ad::Permit cancelled;
    check(!cancelled.Wait(pool,{1,1},&stop) && pool.Snapshot().withdrawn==2 && empty(pool.Snapshot()),
          "Stop did not withdraw");
    try {
        ad::Permit unwind;
        check(unwind.Wait(pool,{64,96}),"exception control");
        throw 1;
    } catch (int) {}
    check(empty(pool.Snapshot()),"exception leaked capacity");
}

void group(unsigned count,const fs::path& root,std::uint64_t expected) {
    const auto valid=app::Wide((root/"valid.jpg").c_str());
    const auto dht=app::Wide((root/"missing_dht.jpg").c_str());
    std::latch start{1},release{1};
    std::atomic<unsigned> ready{0},success{0},largeBuffers{0};
    std::vector<std::jthread> threads;
    const auto oldWorkers=ad::Workers().Snapshot();
    const auto oldMedia=ad::Decoders().Snapshot();
    check(empty(oldWorkers) && empty(oldMedia),"cross-cohort leak");
    auto body=[&] {
        ad::Permit worker;
        if (!worker.Wait(ad::Workers(),ad::Worker)) return;
        safeexport::detail::CopyScratch buffer;
        if (buffer.size()==1024*1024) ++largeBuffers;
        else if (buffer.size()!=64*1024) return;
        auto marker=static_cast<unsigned char>(ready.fetch_add(1));
        buffer.data()[0]=marker;
        buffer.data()[buffer.size()-1]=static_cast<unsigned char>(marker^0xff);
        start.wait();
        app::MediaRequest request{app::ValidationRoute::jpeg,93,71,0,false,1};
        auto proof=app::VerifyMedia(valid,request);
        modernjpeg::IntegrityResult original;
        if (proof.evidence.complete() && proof.evidence.canvas_digest==expected &&
            modernjpeg::AnalyzeIntegrity(dht,original) && original.structureComplete &&
            !original.huffmanTables && original.decoder=="NATIVE_MJPEG_OK" &&
            original.decoderAcceptedAllRows && original.decodedRows==71 &&
            buffer[0]==marker && buffer[buffer.size()-1]==(marker^0xff)) ++success;
        release.wait();
    };
    bool full=false,cancelled=false;
    std::int64_t elapsed=0;
    try {
        for (unsigned i=0;i<count;++i) threads.emplace_back(body);
        check(until([&]{return ready==count;}),"workers never entered");
        const auto current=ad::Workers().Snapshot();
        full=current.active==count && current.held.bytes==ad::Worker.bytes*count && current.held.work==count;
        if (count==128) {
            std::atomic<bool> stop{false},done{false};
            std::jthread waiter([&]{
                ad::Permit extra;
                cancelled=!extra.Wait(ad::Workers(),ad::Worker,&stop);
                done=true;
            });
            const auto queued=until([&]{return ad::Workers().Snapshot().waiting==1;});
            const auto then=Clock::now();
            stop=true;
            waiter.join();
            elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-then).count();
            check(queued && done && cancelled && elapsed<2000,"Stop behind 128 workers");
        }
    } catch (...) {start.count_down();release.count_down();throw;}
    start.count_down();
    const auto decoded=until([&]{return success==count;});
    release.count_down();
    for (auto& t:threads) t.join();
    auto w=ad::Workers().Snapshot(),d=ad::Decoders().Snapshot();
    check(full && decoded && success==count && empty(w) && empty(d) &&
          largeBuffers==(std::min)(8u,count),"incomplete worker, buffer or decoder");
    check(w.granted-oldWorkers.granted==count && d.granted-oldMedia.granted==count*2 &&
          w.withdrawn-oldWorkers.withdrawn==unsigned(count==128),"reservation accounting");
    check(w.maximum==count && w.peak.bytes<=ad::WorkerLimit.bytes &&
          d.maximum<=ad::DecoderCount && d.peak.bytes<=ad::DecodeLimit.bytes &&
          d.peak.work<=ad::DecodeLimit.work,"process limits");
    std::cout << "{\"workers\":" << count << ",\"complete\":" << success.load()
              << ",\"decoders\":" << d.maximum << ",\"scratch\":" << w.peak.bytes+ad::SharedCopy
              << ",\"shared\":" << largeBuffers.load()
              << ",\"bytes\":" << d.peak.bytes << ",\"work\":" << d.peak.work
              << ",\"stop_ms\":" << elapsed << ",\"withdrawn\":" << w.withdrawn << "}\n";
}

void duplicateEvidence(const fs::path& root,std::uint64_t digest) {
    const auto src=root/"valid.jpg";
    const auto other=root.parent_path()/"second-output.jpg";
    check(fs::copy_file(src,other),"independent export copy");
    const auto valid=app::Wide(src.c_str());
    const auto copy=app::Wide(other.c_str());
    const auto size=fs::file_size(src);
    auto& decoders=ad::Decoders();
    const auto before=decoders.Snapshot();
    {
        ad::JpegMemo same;
        app::MediaRequest request{app::ValidationRoute::jpeg,93,71,0,false,1,size};
        request.sameInput=&same;
        modernjpeg::IntegrityResult a,b;
        check(modernjpeg::AnalyzeIntegrity(valid,a,&same) && a.decoderAcceptedAllRows &&
              same.Hits()==0,"initial JPEG verification");
        check(modernjpeg::AnalyzeIntegrity(copy,b,&same) && b.decoderAcceptedAllRows &&
              a.decodedRows==b.decodedRows && same.Hits()==1,"two independent exports");
        const auto held=decoders.Snapshot();
        check(held.held.bytes>=size && held.held.bytes<=8*ad::MiB && !held.active,"proof storage charge");
        {
            std::fstream out(other,std::ios::binary|std::ios::in|std::ios::out);
            out.seekp(-1,std::ios::end);
            out.put('\0');
            check(out.good(),"mutation");
        }
        check(fs::file_size(other)==size && !app::VerifyMedia(copy,request).evidence.complete() &&
              same.Hits()==1,"one changed byte at the same path and length");
        auto different=request;
        different.scans=2;
        check(!app::VerifyMedia(valid,different).evidence.complete() && same.Hits()==2,
              "cached evidence still requires matching scans");
        different=request;
        different.width=92;
        check(!app::VerifyMedia(valid,different).evidence.complete() && same.Hits()==2,
              "changed frame limit reused proof");
        {
            ad::Permit full;
            check(full.Try(decoders,ad::DecodeLimit) &&
                  decoders.Snapshot().held.bytes==ad::DecodeLimit.bytes,"proof blocked a decoder");
        }
        check(empty(decoders.Snapshot()),"evicted proof retained bytes");
        auto fresh=app::VerifyMedia(valid,request);
        check(fresh.evidence.complete() && fresh.evidence.canvas_digest==digest && same.Hits()==2,
              "actual decode required after eviction");
        ad::JpegMemo otherInput;
        request.sameInput=&otherInput;
        fresh=app::VerifyMedia(valid,request);
        check(fresh.evidence.complete() && fresh.evidence.canvas_digest==digest && otherInput.Hits()==0,
              "cross-input proof reuse");
    }
    const auto after=decoders.Snapshot();
    check(empty(after) && after.granted-before.granted==8 && after.peak.bytes<=ad::DecodeLimit.bytes,
          "duplicate verification did not preserve admission");
}

using R=app::ValidationRoute;
struct RasterCase {const char* name; R route;};
constexpr RasterCase samples[]={{"bmp",R::bmp},{"gif",R::gif},{"png",R::png},
    {"webp",R::webp},{"tiff",R::tiff},{"psd",R::psd},{"psb",R::psb}};

// Leave exactly one small reservation available. All seven complete
// rasters must fit. The last BMP fits the input limit, but its decoded
// frame exceeds the 8 MiB profile by a single row.
void rasterAdmission(const fs::path& root) {
    auto& pool=ad::Decoders();
    const auto before=pool.Snapshot();
    check(empty(before),"prior raster reservation");
    std::atomic<unsigned> fits{0};
    std::atomic<bool> large{false};
    ad::DecoderMetrics metrics;
    std::jthread worker;
    {
        ad::Permit held;
        check(held.Try(pool,{ad::DecodeLimit.bytes-ad::Primary.bytes,
              ad::DecodeLimit.work-ad::Primary.work}),"cannot reserve raster control");
        worker=std::jthread([&] {
            check(!ad::activeMetrics,"worker inherited another file's counters");
            ad::activeMetrics=&metrics;
            for (auto sample:samples) {
                const auto path=app::Wide((root/(std::string(sample.name)+".raster")).c_str());
                const auto proof=app::VerifyMedia(path,{sample.route,71,47});
                // Dimension-prefixed digest of 71*47 opaque grey pixels.
                if (proof.route==sample.route && proof.evidence.complete() &&
                    proof.evidence.canvas_digest==7320174212428729014ull) ++fits;
            }
            const auto proof=app::VerifyMedia(app::Wide((root/"large.raster").c_str()),{R::bmp,2048,1025});
            large=proof.evidence.complete() && proof.evidence.canvas_digest==13031910470328896432ull;
            ad::activeMetrics=nullptr;
        });
        check(until([&]{return pool.Snapshot().waiting==1 || large.load();}),"raster admission timeout");
        const auto boundary=pool.Snapshot();
        check(fits==7 && !large && boundary.waiting==1 && boundary.active==1 &&
              boundary.granted-before.granted==9,"small and exclusive raster boundary");
    }
    worker.join();
    const auto after=pool.Snapshot();
    check(large && empty(after) && after.granted-before.granted==10,"full raster re-admission");
    check(!ad::activeMetrics && metrics.waits==1 && metrics.profileReads==1 &&
          metrics.profileBytes==fs::file_size(root/"large.raster"),"waiting/re-read accounting");
    check(!app::VerifyMedia(app::Wide((root/"png.raster").c_str()),{R::png,72,47}).evidence.complete(),
          "bounded geometry mismatch accepted");
    check(!app::VerifyMedia(app::Wide((root/"webp.raster").c_str()),{R::webp,71,47,1,true}).evidence.complete(),
          "bounded timeline mismatch accepted");
    check(empty(pool.Snapshot()),"raster admission leak");
}

unsigned repeatedRasters(const fs::path& root) {
    constexpr auto digest=7320174212428729014ull;
    auto& pool=ad::Decoders();
    unsigned checked=0;
    for (auto [name,route]:samples) {
        check(empty(pool.Snapshot()),"cross-input raster charge");
        const auto src=root/(std::string(name)+".raster");
        const auto other=root.parent_path()/src.filename();
        check(fs::copy_file(src,other),"copy independent raster output");
        const auto valid=app::Wide(src.c_str()),copy=app::Wide(other.c_str());
        const auto size=fs::file_size(src);
        const auto family=app::RouteInfo(route).family;
        const auto webp=route==R::webp ? std::optional<app::WebpExpectation>({false,0}) : std::nullopt;
        app::ImageValidation primary;
        ad::RasterMemo same;
        app::MediaRequest request{route,71,47};
        request.repeated=&same;
        const auto first=app::VerifyMedia(valid,request);
        check(first.route==route && first.evidence.complete() && first.evidence.canvas_digest==digest &&
              !same.Hits(),"first raster decode");
        const auto held=pool.Snapshot();
        check(held.held.bytes>=size && held.held.bytes<=8*ad::MiB && !held.active,"raster charge");
        const auto second=primary.Validate(copy,family,71,47,webp,&same);
        check(second.admitted && second.Complete() && second.evidence.canvas_digest==digest &&
              same.Hits()==1 && primary.Statistics().inputBytesRead==size,"second raster inspection");
        {
            std::fstream file(other,std::ios::binary|std::ios::in|std::ios::out);
            file.put('\0');
            check(file.good(),"raster mutation");
        }
        check(fs::file_size(other)==size && !primary.Validate(copy,family,71,47,webp,&same).Complete() &&
              primary.Statistics().inputBytesRead==2*size && same.Hits()==1,"same-length raster change");
        check(!primary.Validate(valid,family,72,47,webp,&same).Complete() && same.Hits()==1,
              "changed raster geometry");
        const auto wrong=app::RouteInfo(route==R::bmp ? R::gif : R::bmp).family;
        check(!primary.Validate(valid,wrong,71,47,{},&same).Complete() && same.Hits()==1,"wrong family");
        if (webp)
            check(!primary.Validate(valid,family,71,47,app::WebpExpectation{true,1},&same).Complete() &&
                  same.Hits()==1,"changed timeline");
        {
            ad::Permit full;
            check(full.Try(pool,ad::DecodeLimit),"raster blocked exclusive admission");
        }
        check(empty(pool.Snapshot()),"raster eviction leak");
        // Use the exact Batch arguments in the opposite direction.
        const bool extra=route!=R::tiff && route!=R::webp && route!=R::png;
        const auto third=primary.Validate(valid,family,extra ? 0 : 71,extra ? 0 : 47,webp,&same);
        check(third.Complete() && third.evidence.canvas_digest==digest && same.Hits()==1,
              "raster decode after eviction");
        std::string detail;
        const bool ok=route==R::png ? modernpng::VerifyDefaultImage(valid,71,47,detail,&same)
                    : route==R::tiff ? moderntiff::VerifyImage(valid,71,47,false,&same)=="DECODE_OK"
                    : route==R::webp ? modernwebp::VerifyImage(valid,71,47,false,0,&same)=="DECODE_OK"
                    : modernextra::VerifyImage(valid,&same)=="DECODE_OK";
        check(ok && same.Hits()==2,"recovered raster verification");
        ad::RasterMemo independent;
        request.repeated=&independent;
        const auto fresh=app::VerifyMedia(valid,request);
        check(fresh.evidence.complete() && fresh.evidence.canvas_digest==digest && !independent.Hits(),
              "proof reused for another input");
        ++checked;
    }
    check(empty(pool.Snapshot()),"raster proof memory leak");
    ad::RasterMemo sequence;
    app::MediaRequest gif{R::gif,71,47};
    gif.repeated=&sequence;
    for (int i=0;i<2;++i) {
        const auto result=app::VerifyMedia(app::Wide((root/"two.gif").c_str()),gif);
        check(result.evidence.complete() && result.evidence.coverage.decoded_frames==2 &&
              !sequence.Hits() && empty(pool.Snapshot()),"animated GIF reused a still proof");
    }
    return checked;
}

int main(int argc,char** argv) {
    try {
        check(argc==2,"original fixture path");
        auto root=fs::absolute(argv[1]);
        ordering();
        auto proof=app::VerifyMedia(app::Wide((root/"valid.jpg").c_str()),{app::ValidationRoute::jpeg,93,71});
        check(proof.evidence.complete(),"real JPEG control");
        for (unsigned n:{1u,2u,4u,8u,16u,32u,64u,128u}) group(n,root,proof.evidence.canvas_digest);
        duplicateEvidence(root,proof.evidence.canvas_digest);
        rasterAdmission(root);
        const auto repeated=repeatedRasters(root);
#ifdef _WIN32
        PROCESS_MEMORY_COUNTERS info{};
        check(GetProcessMemoryInfo(GetCurrentProcess(),&info,sizeof(info))!=0,"memory measurement");
        const auto peak=info.PeakWorkingSetSize;
#else
        struct rusage info{};
        check(getrusage(RUSAGE_SELF,&info)==0,"memory measurement");
        const auto peak=static_cast<std::uint64_t>(info.ru_maxrss)*1024;
#endif
        check(peak && peak<2ull*1024*1024*1024,"process memory");
        std::cout << "{\"peak_rss\":" << peak << ",\"digest\":" << proof.evidence.canvas_digest
                  << ",\"shared_rasters\":7,\"exclusive_rasters\":1,\"repeated_rasters\":" << repeated << "}\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';return 1;
    }
}
