// Independent libjpeg encoder and Pillow 12.3.0/libjpeg RGB references.
// Test-only, no installed external codec required on CI runners.
#include "jpeg.hpp"
#include "deflate.hpp"
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string_view>
using Bytes=std::vector<std::uint8_t>;
struct Fixture{unsigned w,h,size;std::uint32_t jpgHash,rgbHash;std::string_view jpg,reference;};
constexpr Fixture fixtures[]={
{13,9,246,0x4eebb081u,0x3a4a61ecu,
"/9j/7gAOQWRvYmUAZAAAAAAA/9sAQwAFAwQEBAMFBAQEBQUFBgcMCAcHBwcPCwsJDBEPEhIRDxERExYcFxMUGhURERghGBodHR8fHxMXIiQiHiQcHh8e/8AAFAgACQANBEMRAE0RAFkRAEsRAP/EABgAAQEBAQEAAAAAAAAAAAAAAAYFBwME/8QAHxAAAQMEAwEAAAAAAAAAAAAAAAQFMQMiMkEhIzNC/9oADgRDAE0AWQBLAAA/AMZYU2PBtjk5TcEUbRFprKxDPA6bU3RAcVuXbkWKDRZiSK6G+Aow/J2ctnsR6FizY6bfAOK/UsUMCRXzP//Z",
"eNoFwedywQAAAOAX6XVRzk6NRKaIRCIXsUcUxd/2iDib1mpp7VExXrbfd3N13amg5gDpNpBh6Tb/wNYJDIwQZx8Fu6i7iaE1HK/it1f44QRr94h+jRoXmGWGARPcPiLAPuHuepAmiddIj0zeXwiNSuh2HuOatCxIYOa1TyjX0Af3fUiHxhs0qTBemXk8+56OPsOeNq8Z29xvn/pdYxYasGgvgLU5shGgFJ6Wee2F06ucaRewrnhgzjumPDQW4IGA94KedtBbFxlFZCsh3VkwqKJlKwKrkGMeBqdheBzGBhGyF6XaUboeY6sxvhI3nGLmv5htG7cv4+BvAv5OYKMU8ZmkOim6lebqaV6WhLJkUpOWQ+p5k3YtJGgmIV8SMcx4PzJM58XfzAZq2aCcE99z1mMW2Oecq5x7nkemr8QkTw0KdK/Atop8vSgoxVC5FHkr/QMj+HeS"},
{19,15,907,0x8cf92fedu,0x212edf0bu,
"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"}
};
Bytes decode64(std::string_view s){
    constexpr std::string_view alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    Bytes out;unsigned v=0,n=0;
    for(char c:s){if(c=='=')break;auto p=alphabet.find(c);if(p==alphabet.npos)throw std::runtime_error("base64");v=(v<<6)|static_cast<unsigned>(p);n+=6;if(n>=8){n-=8;out.push_back(static_cast<std::uint8_t>(v>>n));}}
    return out;
}
std::uint32_t hash(const Bytes& b){std::uint32_t h=2166136261u;for(auto v:b)h=(h^v)*16777619u;return h;}
void write(const std::filesystem::path& path,const Bytes& bytes){
    std::ofstream out(path,std::ios::binary|std::ios::trunc);
    out.write(reinterpret_cast<const char*>(bytes.data()),static_cast<std::streamsize>(bytes.size()));
    if(!out)throw std::runtime_error("oracle export");
}
int main(int argc,char** argv){try{
    if(argc>2)throw std::runtime_error("usage: jpeg_cmyk_oracle [directory]");
    if(argc==2)std::filesystem::create_directories(argv[1]);
    unsigned passed=0,index=0;
    for(const auto& f:fixtures){
        auto jpg=decode64(f.jpg);
        auto ref=cpv::deflate::inflate_zlib(decode64(f.reference),std::size_t(f.w)*f.h*3);
        if(jpg.size()!=f.size||hash(jpg)!=f.jpgHash||hash(ref)!=f.rgbHash)throw std::runtime_error("independent fixture integrity");
        auto im=cpv::decode_jpeg(jpg);
        if(im.width!=f.w||im.height!=f.h||im.pixels.size()!=std::size_t(f.w)*f.h*4)throw std::runtime_error("four-component dimensions");
        unsigned maximum=0;std::uint64_t sum=0;
        for(std::size_t i=0;i<std::size_t(f.w)*f.h;++i){
            if(im.pixels[i*4+3]!=255)throw std::runtime_error("alpha");
            for(unsigned k=0;k<3;++k){auto e=static_cast<unsigned>(std::abs(int(im.pixels[i*4+2-k])-int(ref[i*3+k])));maximum=std::max(maximum,e);sum+=e;}
        }
        double mean=double(sum)/ref.size();
        const unsigned limit=index?8:4;const double meanLimit=index?2.0:1.0;
        bool ok=maximum<=limit&&mean<=meanLimit;
        std::cout<<"Independent CMYK/YCCK reference "<<index<<" "<<f.w<<"x"<<f.h<<" max="<<maximum<<" mean="<<mean<<" "<<(ok?"PASS":"FAIL")<<std::endl;
        if(argc==2){
            auto dir=std::filesystem::path(argv[1]);write(dir/(std::to_string(index)+"-independent.jpg"),jpg);write(dir/(std::to_string(index)+"-reference.rgb"),ref);
        }
        ++index;passed+=ok;
    }
    std::cout<<"Independent libjpeg/Pillow CMYK/YCCK: "<<passed<<"/2 PASS\n";return passed==2?0:2;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
