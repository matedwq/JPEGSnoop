#include "png.hpp"
#include "deflate.hpp"
#include <iostream>
#include <stdexcept>
#include <string_view>
using cpv::pack::Bytes;using cpv::pack::View;
void check(bool ok){if(!ok)throw std::runtime_error("PNG test failed");}
void put32(Bytes& b,std::uint32_t x){for(int s=24;s>=0;s-=8)b.push_back(static_cast<std::uint8_t>(x>>s));}
std::uint32_t crc(View b){std::uint32_t c=0xffffffff;for(auto v:b){c^=v;for(int i=0;i<8;++i)c=(c>>1)^((c&1)?0xedb88320u:0);}return c^0xffffffffu;}
void chunk(Bytes& b,std::string_view tag,View data){
    put32(b,static_cast<std::uint32_t>(data.size()));auto p=b.size();
    b.insert(b.end(),tag.begin(),tag.end());b.insert(b.end(),data.begin(),data.end());put32(b,crc(View(b).subspan(p)));
}
Bytes fixture(unsigned channels,bool trns=false,bool badfilter=false,bool interlace=false,bool unknown=false){
    Bytes b{137,80,78,71,13,10,26,10},hdr;put32(hdr,3);put32(hdr,5);
    hdr.insert(hdr.end(),{8,static_cast<std::uint8_t>(channels==3?2:6),0,0,static_cast<std::uint8_t>(interlace)});
    chunk(b,"IHDR",hdr);
    if(trns)chunk(b,"tRNS",Bytes{0,10,0,11,0,12});
    if(unknown)chunk(b,"ABCD",Bytes{});
    Bytes filtered;
    for(unsigned y=0;y<5;++y){
        filtered.push_back(static_cast<std::uint8_t>(badfilter&&y==4?5:y));
        for(unsigned x=0;x<3*channels;++x){
            const int sample=10+int(y)*37+int(x);
            const int a=x>=channels?sample-int(channels):0,up=y?sample-37:0;
            int pred=0;
            if(y==1)pred=a;
            if(y==2)pred=up;
            if(y==3)pred=(a+up)/2;
            if(y==4)pred=x>=channels?a:up;
            filtered.push_back(static_cast<std::uint8_t>(sample-pred));
        }
    }
    auto z=cpv::deflate::encode_zlib(filtered);
    chunk(b,"IDAT",View(z).first(z.size()/2));chunk(b,"IDAT",View(z).subspan(z.size()/2));chunk(b,"IEND",{});
    return b;
}
template<class F>void rejects(F f){try{f();}catch(const std::runtime_error&){return;}throw std::runtime_error("malformed PNG accepted");}
int main(){try{
    for(unsigned channels:{3u,4u}){
        auto png=fixture(channels,channels==3);auto image=cpv::decode_png(png);
        check(image.width==3&&image.height==5&&image.pixels.size()==60);
        for(unsigned y=0;y<5;++y)for(unsigned x=0;x<3;++x){
            unsigned v=10+y*37+x*channels,d=(y*3+x)*4;
            check(image.pixels[d]==v+2&&image.pixels[d+1]==v+1&&image.pixels[d+2]==v);
            check(image.pixels[d+3]==(channels==4?v+3:(x==0&&y==0?0:255)));
        }
        for(std::size_t n=0;n<png.size();++n)rejects([&]{cpv::decode_png(View(png).first(n));});
        auto broken=png;broken[29]^=1;rejects([&]{cpv::decode_png(broken);});
        png.push_back(0);rejects([&]{cpv::decode_png(png);});
    }
    rejects([]{cpv::decode_png(fixture(4,false,true));});
    rejects([]{cpv::decode_png(fixture(4,false,false,true));});
    rejects([]{cpv::decode_png(fixture(4,false,false,false,true));});
    rejects([]{cpv::decode_png(fixture(4,true));});
    std::cout<<"Native PNG RGB/RGBA, 5 filters, alpha, tRNS, split IDAT and malformed input PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
