// Test-only whole-image parity, timing and deterministic large JPEG corpus.
// The separate scalar library deliberately has no AVX2 translation units.
#include "jpeg.hpp"
#include "jpeg_idct.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
namespace cpv {
Image decode_jpeg_scalar(std::span<const std::uint8_t>);
namespace jpeg_idct_scalar {bool avx2_available() noexcept;}
}
namespace fs=std::filesystem;
using Bytes=std::vector<std::uint8_t>;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
void segment(Bytes& b,unsigned m,const Bytes& p){
    const auto n=p.size()+2;require(n<=65535,"segment");
    b.insert(b.end(),{255,static_cast<std::uint8_t>(m),static_cast<std::uint8_t>(n>>8),static_cast<std::uint8_t>(n)});
    b.insert(b.end(),p.begin(),p.end());
}
struct Bits {
    Bytes& b;unsigned value=0,used=0;
    void put(unsigned v,unsigned n){
        while(n){value=(value<<1)|((v>>--n)&1u);if(++used==8){b.push_back(static_cast<std::uint8_t>(value));if(value==255)b.push_back(0);value=used=0;}}
    }
    void align(){while(used)put(1,1);}
    void dc(int d){
        unsigned mag=static_cast<unsigned>(d<0?-d:d),n=0;
        while(mag){mag>>=1;++n;}require(n<=11,"fixture DC category");put(n,4);
        if(n)put(d<0?unsigned(d+int((1u<<n)-1)):unsigned(d),n);
    }
    void ac(int d){
        unsigned n=static_cast<unsigned>(d<0?-d:d)>1?2u:1u;
        put(n,2);put(d<0?unsigned(d+int((1u<<n)-1)):unsigned(d),n);put(0,2);
    }
};
struct Case {unsigned w,h,hs,vs,ncomp;};
int dcValue(unsigned component,unsigned x,unsigned y){
    return int((x*7+y*11+component*19)%65)-32;
}
int acValue(unsigned component,unsigned x,unsigned y){
    constexpr int vals[]={-2,-1,1,2};return vals[(x*3+y+component)%4];
}
Bytes encode(Case c,bool progressive){
    Bytes b{255,216};
    segment(b,0xe0,{'J','F','I','F',0,1,1,0,0,1,0,1,0,0});
    Bytes q(65,24);q[0]=0;q[1]=8;segment(b,0xdb,q);
    Bytes frame{8,static_cast<std::uint8_t>(c.h>>8),static_cast<std::uint8_t>(c.h),static_cast<std::uint8_t>(c.w>>8),static_cast<std::uint8_t>(c.w),static_cast<std::uint8_t>(c.ncomp)};
    for(unsigned i=0;i<c.ncomp;++i)frame.insert(frame.end(),{static_cast<std::uint8_t>(i+1),static_cast<std::uint8_t>(i?0x11:(c.hs<<4)|c.vs),0});
    segment(b,progressive?0xc2:0xc0,frame);
    Bytes h{0};h.resize(17,0);h[4]=12;
    for(unsigned i=0;i<12;++i)h.push_back(static_cast<std::uint8_t>(i));
    Bytes ac{16};ac.resize(17,0);ac[2]=3;ac.insert(ac.end(),{0,1,2});
    h.insert(h.end(),ac.begin(),ac.end());segment(b,0xc4,h);
    constexpr unsigned interval=23;
    segment(b,0xdd,{0,static_cast<std::uint8_t>(interval)});
    Bytes sos{static_cast<std::uint8_t>(c.ncomp)};
    for(unsigned i=0;i<c.ncomp;++i)sos.insert(sos.end(),{static_cast<std::uint8_t>(i+1),0});
    sos.insert(sos.end(),{0,static_cast<std::uint8_t>(progressive?0:63),0});segment(b,0xda,sos);
    Bits bits{b};std::array<int,3> predictor{};unsigned mcu=0,rst=0;
    auto restart=[&]{
        if(mcu&&mcu%interval==0){bits.align();b.insert(b.end(),{255,static_cast<std::uint8_t>(208+rst)});rst=(rst+1)&7;predictor.fill(0);}
    };
    for(unsigned my=0;my<(c.h+8*c.vs-1)/(8*c.vs);++my)for(unsigned mx=0;mx<(c.w+8*c.hs-1)/(8*c.hs);++mx,++mcu){
        restart();
        for(unsigned i=0;i<c.ncomp;++i){
            const unsigned hx=i?1:c.hs,vy=i?1:c.vs;
            for(unsigned y=0;y<vy;++y)for(unsigned x=0;x<hx;++x){
                auto bx=mx*hx+x,by=my*vy+y;int dc=dcValue(i,bx,by);
                bits.dc(dc-predictor[i]);predictor[i]=dc;
                if(!progressive)bits.ac(acValue(i,bx,by));
            }
        }
    }
    bits.align();
    if(progressive)for(unsigned i=0;i<c.ncomp;++i){
        segment(b,0xda,{1,static_cast<std::uint8_t>(i+1),0,1,63,0});
        const unsigned hx=i?1:c.hs,vy=i?1:c.vs;
        const unsigned sw=(c.w*hx+c.hs-1)/c.hs,sh=(c.h*vy+c.vs-1)/c.vs;
        mcu=rst=0;
        for(unsigned y=0;y<(sh+7)/8;++y)for(unsigned x=0;x<(sw+7)/8;++x,++mcu){
            restart();bits.ac(acValue(i,x,y));
        }
        bits.align();
    }
    b.insert(b.end(),{255,217});return b;
}
struct Result {cpv::Image image;double ms;};
template<class F> Result measure(F fn,const Bytes& b){
    auto start=std::chrono::steady_clock::now();auto im=fn(b);
    auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    return {std::move(im),ms};
}
std::uint64_t hash(const Bytes& b){std::uint64_t h=14695981039346656037ull;for(auto v:b)h=(h^v)*1099511628211ull;return h;}
cpv::Image verify(const Bytes& b,const std::string& label){
    // Alternate timing order across repeated calls to reduce warmup bias.
    static unsigned order=0;
    Result scalar,automatic;
    if(order++%2){automatic=measure(cpv::decode_jpeg,b);scalar=measure(cpv::decode_jpeg_scalar,b);}
    else{scalar=measure(cpv::decode_jpeg_scalar,b);automatic=measure(cpv::decode_jpeg,b);}
    const auto& s=scalar.image;auto& a=automatic.image;
    require(s.width==a.width&&s.height==a.height&&s.pixels==a.pixels,"whole-image scalar/automatic mismatch");
    require(a.pixels.size()==std::size_t(a.width)*a.height*4,"whole-image dimensions");
    for(std::size_t i=3;i<a.pixels.size();i+=4)require(a.pixels[i]==255,"whole-image alpha");
    std::cout<<"JPEG whole image "<<label<<" "<<a.width<<"x"<<a.height<<" input="<<b.size()
             <<" scalar_ms="<<scalar.ms<<" auto_ms="<<automatic.ms
             <<" speedup="<<(automatic.ms>0?scalar.ms/automatic.ms:0)
             <<" BGRA_FNV64="<<std::hex<<hash(a.pixels)<<std::dec<<" exact PASS"<<std::endl;
    return std::move(a);
}
Bytes read(const fs::path& p){
    std::ifstream in(p,std::ios::binary|std::ios::ate);require(bool(in),"open fixture");
    auto n=in.tellg();require(n>0&&n<=std::streamoff(256u*1024u*1024u),"fixture size");
    Bytes b(static_cast<std::size_t>(n));in.seekg(0);
    require(bool(in.read(reinterpret_cast<char*>(b.data()),static_cast<std::streamsize>(b.size()))),"fixture read");return b;
}
void rejectBoth(const Bytes& b){
    unsigned rejected=0;
    for(auto fn:{cpv::decode_jpeg,cpv::decode_jpeg_scalar})
        try{(void)fn(b);}catch(const std::runtime_error&){++rejected;}
    require(rejected==2,"malformed JPEG must reject in both paths");
}
int main(int argc,char** argv){try{
    require(!cpv::jpeg_idct_scalar::avx2_available(),"forced scalar dispatch");
    std::cout<<"JPEG dispatch: scalar-only linked decoder confirmed; automatic AVX2 "<<(cpv::jpeg_idct::avx2_available()?"supported":"unavailable")<<std::endl;
    unsigned passed=0;
    if(argc==1){
        constexpr Case cases[]={{641,479,1,1,1},{1921,1081,1,1,3},{2561,1441,2,1,3},{4033,3025,2,2,3}};
        for(auto c:cases){
            auto b=encode(c,false),p=encode(c,true);
            auto a=verify(b,"generated-baseline"),z=verify(p,"generated-progressive");
            require(a.width==c.w&&a.height==c.h&&a.width==z.width&&a.height==z.height&&a.pixels==z.pixels,"large baseline/progressive parity");
            passed+=2;
            b.pop_back();p.pop_back();rejectBoth(b);rejectBoth(p);
        }
        std::cout<<"Large generated JPEG pairs: 4/4 BGRA exact; 8 truncated files rejected by both paths\n";
    }else{
        for(int i=1;i<argc;++i){
            const fs::path dir(argv[i]);std::vector<fs::path> paths;
            for(const auto& e:fs::directory_iterator(dir))if(e.is_regular_file()&&e.path().extension()==".jpg")paths.push_back(e.path());
            require(!paths.empty(),"no JPEG fixtures");
            std::sort(paths.begin(),paths.end());
            for(const auto& path:paths){(void)verify(read(path),dir.filename().string()+"/"+path.filename().string());++passed;}
        }
    }
    require(passed>0,"no whole-image checks");
    std::cout<<"JPEG full decode automatic/scalar: "<<passed<<"/"<<passed<<" exact PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
