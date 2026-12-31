// Windows diagnostic only. Same-volume publication of closed PNG files.
// Distinguish directory depth and rename cost on Actions volumes.
// No product or acceptance decisions use this program.
#include "../source/SafeExport.h"
#include <array>
#include <filesystem>
#include <fstream>
#include <chrono>
#include <thread>
#include <iostream>
#include <stdexcept>
#include <iterator>
namespace fs=std::filesystem;
namespace d=safeexport::detail;
using Clock=std::chrono::steady_clock;
using Bytes=std::vector<unsigned char>;
void require(bool ok){if(!ok)throw std::runtime_error("I/O control mismatch");}
Bytes load(const fs::path& p) {
    std::ifstream f(p,std::ios::binary);
    require(f.good());
    return Bytes(std::istreambuf_iterator<char>(f), {});
}
double took(Clock::time_point p){return std::chrono::duration<double>(Clock::now()-p).count();}
constexpr unsigned workers=8,files=256;
enum Plan{cross,local,shallow,links,handle,last};
bool publish(const std::wstring& from, const std::wstring& dest, Plan plan){
    bool exists=false;
    if(plan==links) {
        if(!CreateHardLinkW(dest.c_str(),from.c_str(),nullptr))return false;
        require(DeleteFileW(from.c_str())!=0);
        return true;
    }
    if(plan==handle){
        auto file=CreateFileW(from.c_str(),DELETE|SYNCHRONIZE,FILE_SHARE_READ,nullptr,
            OPEN_EXISTING,FILE_FLAG_WRITE_THROUGH,nullptr);
        require(file!=INVALID_HANDLE_VALUE);
        const auto count=dest.size()*sizeof(wchar_t);
        Bytes buffer(sizeof(FILE_RENAME_INFO)+count);
        auto* rn=reinterpret_cast<FILE_RENAME_INFO*>(buffer.data());
        rn->ReplaceIfExists=FALSE;
        rn->FileNameLength=static_cast<DWORD>(count);
        std::memcpy(rn->FileName,dest.c_str(),count);
        const bool success=SetFileInformationByHandle(file,FileRenameInfo,rn,static_cast<DWORD>(buffer.size()))!=0;
        require(CloseHandle(file)!=0);
        return success;
    }
    return d::Publish(from,dest,exists);
}
void run(const fs::path& root,const Bytes& sample,unsigned round,Plan plan) {
    const auto base=root/("b"+std::to_string(round))/L"EXTRACTED"/L"!repair"/L"PNG";
    const auto final=plan==shallow?base:base/L"02_partial"/L"50-100pct";
    const auto stage=plan==local?final:base;
    require(fs::create_directories(final));
    std::array<fs::path,files> names;
    for(unsigned i=0;i<files;++i)
        names[i]=final/(std::to_wstring(10000000+i)+L"_p0123.bin.png.export.000001.partial.png.recovered.export.iend.export.png");
    struct Durations{double write{},read{},publish{};};
    std::array<Durations,workers> times{};
    std::array<std::thread,workers> threads;
    auto start=Clock::now();
    for(unsigned i=0;i<workers;++i) threads[i]=std::thread([&,i]{
        Bytes input(sample.size());
        for(unsigned j=i;j<files;j+=workers){
            auto t=Clock::now();
            auto temp=d::ShortTemporaryName((stage/L"x").wstring(),0);
            int e=0;auto f=d::OpenNew(temp,e);
            require(f&&std::fwrite(sample.data(),1,sample.size(),f.get())==sample.size());
            require(!std::fflush(f.get()) && !std::fclose(f.release()));
            times[i].write+=took(t);
            t=Clock::now();
            for(unsigned n=0;n<2;++n){
                auto g=d::OpenRead(temp);
                require(g&&std::fread(input.data(),1,input.size(),g.get())==input.size()&&input==sample);
            }
            times[i].read+=took(t);
            t=Clock::now();
            require(GetFileAttributesW(final.c_str())!=INVALID_FILE_ATTRIBUTES);
            require(publish(temp,names[j].wstring(),plan));
            times[i].publish+=took(t);
        }
    });
    for(auto& t:threads)t.join();
    double wall=took(start);
    Durations all;
    for(auto& d:times){all.write+=d.write;all.read+=d.read;all.publish+=d.publish;}
    for(auto& p:names)require(load(p)==sample);
    auto tmp=d::ShortTemporaryName((stage/L"x").wstring(),0);
    int e=0;auto f=d::OpenNew(tmp,e);
    require(f && !std::fclose(f.release()));
    require(!publish(tmp,names[0].wstring(),plan)&&fs::exists(tmp)&&load(names[0])==sample);
    require(fs::remove(tmp));
    std::cout<<"PNG_TRIAL "<<round<<" "<<plan<<" "<<wall<<" "<<all.write<<" "<<all.read<<" "<<all.publish<<std::endl;
}
int main(){
    auto sample=load("sample.png");
    require(sample.size()>20000);
    for(unsigned round=0;round<8;++round){
        for(unsigned j=0;j<last;++j){
            const auto p=static_cast<Plan>(((round&1?last-1-j:j)+round/2)%last);
            run(fs::absolute("_probe"+std::to_string(p)),sample,round,p);
        }
    }
}