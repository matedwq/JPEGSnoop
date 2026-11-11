#include "../source/VideoRecovery.h"
#include <filesystem>
#include <cstdlib>
#include <cstdio>
int main(int argc,char**argv) {
    if(argc!=6 && argc!=7)return 64;
    namespace fs=std::filesystem;const auto input=fs::u8path(argv[1]),out=fs::u8path(argv[2]);fs::create_directories(out);
    std::vector<std::string> formats;std::string csv=argv[3];
    for(std::size_t at=0;at<csv.size();) {const auto end=csv.find(',',at);formats.push_back(csv.substr(at,end-at));if(end==std::string::npos)break;at=end+1;}
    modernvideo::Statistics stats;
    const bool okay=modernvideo::CarveFile(input.wstring(),(out/"video").wstring(),formats,stats,
        std::strtoull(argv[4],nullptr,10),std::strtoull(argv[5],nullptr,10),[&](const modernvideo::Recovered& r) {
            std::printf("part\t%s\t%s\t%s\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\t%u\t%u\n",
                fs::path(r.path).filename().u8string().c_str(),r.inspection.format.c_str(),modernvideo::CodecNames(r.inspection.codecs).c_str(),
                (unsigned long long)r.inspection.sourceOffset,(unsigned long long)r.inspection.bytes,(unsigned long long)r.partOffset,
                (unsigned long long)r.bytes,(unsigned long long)r.part,(unsigned long long)r.parts,r.inspection.complete,r.reused);
            return argc==6; // optional test mode: manifest observer fails
        });
    std::printf("stats\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\n",(unsigned long long)stats.inputBytes,
        (unsigned long long)stats.candidates,(unsigned long long)stats.rejected,(unsigned long long)stats.skippedSize,
        (unsigned long long)stats.streams,(unsigned long long)stats.parts,(unsigned long long)stats.reused,(unsigned long long)stats.exportedBytes);
    if(!okay){std::fprintf(stderr,"%s\n",stats.error.c_str());return 2;}return 0;
}
