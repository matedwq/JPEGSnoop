// Runtime guarantees that cannot be exercised with small codec fixtures alone.
#include "../source/VideoRecovery.h"
#include "../source/SafeExport.h"
#include <array>
#include <cassert>
#include <filesystem>
#include <iostream>
#include <thread>

using U64=std::uint64_t;
namespace fs=std::filesystem;
void Put(const fs::path& path,const std::vector<unsigned char>& data) {
    int error=0;auto f=safeexport::detail::OpenNew(path.wstring(),error);
    assert(f && std::fwrite(data.data(),1,data.size(),f.get())==data.size());
}
int main(int argc,char**argv) {
    assert(argc==2);const fs::path root=fs::u8path(argv[1]);fs::create_directories(root);
    const U64 maximum=modernvideo::DefaultMaximum,minimum=modernvideo::DefaultMinimum;
    assert(maximum==21474836480ULL && minimum==2048);
    for(U64 bytes: {maximum-1,maximum,maximum+1,maximum+minimum-1,maximum*3+1,
                   U64(0xffffffff),U64(0x100000000),U64(0x100000001)}) {
        U64 left=bytes,sum=0,count=0;
        while(left) {
            U64 take=0;assert(modernvideo::NextPartSize(left,maximum,minimum,take));
            assert(take>=minimum && take<=maximum && take<=left);
            sum+=take;left-=take;++count;
        }
        assert(sum==bytes && count==bytes/maximum+(bytes%maximum!=0));
    }
    U64 take=0;
    assert(!modernvideo::NextPartSize(5999,4096,3000,take));
    assert(modernvideo::NextPartSize(6000,4096,3000,take) && take==3000);
    assert(!modernvideo::NextPartSize(2047,maximum,minimum,take));
    assert(!modernvideo::NextPartSize(10000,1000,2000,take));
    assert(modernvideo::NextPartSize(70000,0,2048,take) && take==70000);

    // Same sampled edges and size, different middle. A sampled hash alone
    // would silently lose the second source; the full compare must retain it.
    const auto a=root/"source-a",b=root/"source-b";
    std::vector<unsigned char> data(256*1024,0x61);Put(a,data);
    data[128*1024]=0x62;Put(b,data);
    modernvideo::ExactIndex cache;
    std::wstring first,second,third;bool reused=false;
    auto fa=safeexport::detail::OpenRead(a.wstring()),fb=safeexport::detail::OpenRead(b.wstring());
    assert(cache.Copy(fa.get(),0,data.size(),(root/"a.bin").wstring(),first,reused) && !reused);
    assert(cache.Copy(fb.get(),0,data.size(),(root/"b.bin").wstring(),second,reused) && !reused && first!=second);
    assert(cache.Copy(fb.get(),0,data.size(),(root/"b-again.bin").wstring(),third,reused) && reused && second==third);
    fs::remove(second);
    assert(cache.Copy(fb.get(),0,data.size(),(root/"b-replaced.bin").wstring(),third,reused) && !reused);
    // An existing destination remains intact when another source uses its name.
    std::wstring other;
    assert(cache.Copy(fa.get(),0,data.size(),first,other,reused) && !reused && first!=other);
    assert(fs::file_size(first)==data.size());
    // Reader failure removes temporary output and never publishes a short file.
    std::wstring failed;
    assert(!cache.Copy(fa.get(),0,data.size()+1,(root/"short.bin").wstring(),failed,reused));
    assert(failed.empty() && !fs::exists(root/"short.bin"));
    for(const auto& e:fs::directory_iterator(root))assert(e.path().extension()!=".writing");
    std::cout<<"PASS: 64-bit video ranges, exact cache collision/missing-copy handling, no overwrite and failed reads\n";
}
