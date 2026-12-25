// N0.2c2: coverage-guided testing of the actual native validation service.
// Linux test target only. No production entry point, decoder changes or external codec calls.
// GPL-2.0-or-later.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_app/NativePaths.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <fstream>
#include <vector>
#include <unistd.h>

namespace {
namespace app = jpegsnoop::app;
namespace codec = jpegsnoop::codecs;
using R = app::ValidationRoute;
void Check(bool value, const char* why) {
    if (!value) {
        std::fprintf(stderr,"N02_FUZZ_CONTRACT_FAILURE %s\n",why);
        std::abort();
    }
}
R ConfiguredRoute() {
    const auto* value=std::getenv("N02_FUZZ_ROUTE");
    Check(value!=nullptr,"missing route");
    for (const auto route : {R::png,R::apng,R::bmp,R::gif,R::webp,R::tiff,R::psd,R::psb})
        if (app::RouteInfo(route).name==value) return route;
    Check(false,"invalid route");return R::excluded;
}
struct PrivateInput {
    char path[sizeof("/tmp/jpegsnoop-n02-fuzz-XXXXXX")]="/tmp/jpegsnoop-n02-fuzz-XXXXXX";
    std::wstring wide;
    PrivateInput() {
        const int fd=mkstemp(path);
        Check(fd>=0,"private input creation");
        Check(close(fd)==0,"private input close");
        wide=app::Wide(path);
    }
    ~PrivateInput() { std::remove(path); }
    void Write(const std::uint8_t* data,std::size_t size) {
        FILE* f=std::fopen(path,"wb");Check(f!=nullptr,"input open");
        const auto written=size?std::fwrite(data,1,size,f):0;
        const int closed=std::fclose(f);
        Check(written==size && closed==0,"input write");
    }
    void Unchanged(const std::uint8_t* data,std::size_t size) const {
        std::ifstream file(path,std::ios::binary);
        Check(static_cast<bool>(file),"input disappeared");
        std::vector<char> actual(std::istreambuf_iterator<char>(file),{});
        Check(actual.size()==size && (!size || std::memcmp(actual.data(),data,size)==0),
              "source modified");
    }
};
}
extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t* data,std::size_t size) {
    Check(size<=16384,"fixed input envelope");
    static PrivateInput file;
    static const R route=ConfiguredRoute();
    file.Write(data,size);
    app::ImageValidation service;
    unsigned calls=0;
    const auto result=service.Verify(file.wide,route,[&]{++calls;return "PRESERVED_VERIFIER";});
    const auto stats=service.Statistics();
    const auto& n=result.native.evidence;
    const bool full=result.native.Complete();
    Check(result.route==route && result.native.family==app::RouteInfo(route).family,"route identity");
    Check(calls==(full?0u:1u) && result.usedFallback!=full &&
          result.status==(full?"DECODE_OK":"PRESERVED_VERIFIER"),"fallback cardinality");
    Check(stats.requests==1 && stats.admitted==1 && stats.inputBytesRead==size &&
          stats.maximumNativeConcurrency==1 && stats.fallbacks==calls,
          "admission and read counters");
    Check(stats.complete+stats.partial+stats.unavailable+stats.failed==1 &&
          stats.complete==(full?1u:0u),"status conservation");
    if (full) Check(app::HasCompletePixelEvidence(n),"contradictory FULL_DECODE");
    if (n.status==codec::Status::DECODE_FAILED)
        Check(n.reason==codec::Reason::MALFORMED_STRUCTURE,"unclassified decoder failure");
    file.Unchanged(data,size);
    return 0;
}
