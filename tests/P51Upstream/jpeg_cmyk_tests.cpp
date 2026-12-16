#include "jpeg.hpp"
#include <array>
#include <vector>
#include <stdexcept>
#include <iostream>
#include <filesystem>
#include <fstream>
#include <algorithm>
using Bytes=std::vector<std::uint8_t>;
using Four=std::array<unsigned,4>;
using Pixel=std::array<unsigned,3>;
void check(bool b,const char* s){if(!b)throw std::runtime_error(s);}
void segment(Bytes& b,unsigned m,const Bytes& data){
    auto n=data.size()+2;
    b.insert(b.end(),{255,static_cast<std::uint8_t>(m),static_cast<std::uint8_t>(n>>8),static_cast<std::uint8_t>(n)});
    b.insert(b.end(),data.begin(),data.end());
}
struct Writer{
    Bytes& b;unsigned v=0,n=0;
    void bit(unsigned x){v=(v<<1)|(x&1);if(++n==8){b.push_back(static_cast<std::uint8_t>(v));if(v==255)b.push_back(0);v=n=0;}}
    void put(unsigned x,unsigned count){while(count)bit(x>>--count);}
    void align(){while(n)bit(1);}
};
// Analytical constant planes. Q=8 makes DC coefficient = sample-128.
Bytes fixture(Four values,int transform,bool multi=false,bool progressive=false,bool named=true){
    Bytes b{255,216};
    if(transform>=0)segment(b,0xee,{'A','d','o','b','e',0,100,0,0,0,0,static_cast<std::uint8_t>(transform)});
    Bytes q(65,8);q[0]=0;segment(b,0xdb,q);
    const Four ids=named?Four{'C','M','Y','K'}:Four{1,2,3,4};
    Bytes frame{8,0,8,0,8,4};
    for(auto id:ids)frame.insert(frame.end(),{static_cast<std::uint8_t>(id),0x11,0});
    segment(b,progressive?0xc2:0xc0,frame);
    // DC categories 0..8 all have canonical 4-bit codes 0..8.
    Bytes h{0};h.resize(17,0);h[4]=9;
    for(unsigned i=0;i<9;++i)h.push_back(static_cast<std::uint8_t>(i));
    Bytes ac{16,1};ac.resize(17,0);ac.push_back(0);h.insert(h.end(),ac.begin(),ac.end());
    segment(b,0xc4,h);
    auto scan=[&](unsigned first,unsigned count){
        Bytes s{static_cast<std::uint8_t>(count)};
        for(unsigned i=first;i<first+count;++i)s.insert(s.end(),{static_cast<std::uint8_t>(ids[i]),0});
        s.insert(s.end(),{0,static_cast<std::uint8_t>(progressive?0:63),0});segment(b,0xda,s);
        Writer w{b};
        for(unsigned i=first;i<first+count;++i){
            const int d=int(values[i])-128;unsigned mag=static_cast<unsigned>(d<0?-d:d),n=0;
            while(mag){++n;mag>>=1;}
            w.put(n,4);if(n)w.put(d<0?unsigned(d+int((1u<<n)-1)):unsigned(d),n);
            if(!progressive)w.bit(0);
        }
        w.align();
    };
    if(multi)for(unsigned i=0;i<4;++i)scan(i,1);else scan(0,4);
    if(progressive)for(auto id:ids){
        segment(b,0xda,{1,static_cast<std::uint8_t>(id),0,1,63,0});
        Writer w{b};w.bit(0);w.align();
    }
    b.insert(b.end(),{255,217});return b;
}
void verify(const Bytes& b,Pixel rgb){
    auto im=cpv::decode_jpeg(b);check(im.width==8&&im.height==8&&im.pixels.size()==256,"CMYK dimensions");
    for(std::size_t i=0;i<im.pixels.size();i+=4)
        check(im.pixels[i]==rgb[2]&&im.pixels[i+1]==rgb[1]&&im.pixels[i+2]==rgb[0]&&im.pixels[i+3]==255,"CMYK analytical pixels");
}
void reject(const Bytes& b){try{(void)cpv::decode_jpeg(b);}catch(const std::runtime_error&){return;}throw std::runtime_error("accepted malformed four-component JPEG");}
int main(int argc,char** argv){try{
    check(argc<=2,"usage: jpeg_cmyk_tests [export-directory]");
    if(argc==2)std::filesystem::create_directories(argv[1]);
    struct Case{Four values;int transform;Pixel rgb;bool named;};
    const Case cases[]={
        {{255,255,255,255},0,{255,255,255},true},
        {{255,0,0,255},0,{255,0,0},true},
        {{128,64,255,128},0,{64,32,128},true},
        {{255,255,255,0},0,{0,0,0},true},
        {{0,255,255,0},-1,{255,0,0},true},
        {{127,191,0,127},-1,{64,32,128},true},
        {{0,128,128,255},2,{255,255,255},false},
        {{255,128,128,255},2,{0,0,0},false},
        {{128,128,128,128},2,{64,64,64},false},
        {{100,128,192,255},2,{65,201,155},false}
    };
    unsigned passed=0,rejected=0;
    for(unsigned i=0;i<std::size(cases);++i){
        auto c=cases[i];
        for(bool multi:{false,true})for(bool prog:{false,true}){
            auto b=fixture(c.values,c.transform,multi,prog,c.named);verify(b,c.rgb);++passed;
            if(argc==2&&!multi&&!prog&&c.transform>=0){
                auto path=std::filesystem::path(argv[1])/(std::to_string(i)+".jpg");
                std::ofstream out(path,std::ios::binary);out.write(reinterpret_cast<const char*>(b.data()),static_cast<std::streamsize>(b.size()));check(bool(out),"export");
            }
        }
    }
    for(auto b:{fixture({128,64,255,128},0,true,true),fixture({100,128,192,255},2,true,false,false)})
        for(std::size_t n=0;n<b.size();++n){reject(Bytes(b.begin(),b.begin()+n));++rejected;}
    reject(fixture({0,0,0,0},1));++rejected;
    reject(fixture({0,0,0,0},-1,false,false,false));++rejected;
    std::cout<<"Native CMYK/YCCK: "<<passed<<"/40 analytical pixel cases PASS; "<<rejected<<" invalid/truncated rejected\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
