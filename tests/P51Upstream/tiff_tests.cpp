#include "tiff.hpp"
#include "image_decode.hpp"
#include <iostream>
#include <filesystem>
#include <fstream>
#include <stdexcept>
using Bytes=std::vector<std::uint8_t>;
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
Bytes fixture(bool little,unsigned photo){
    const bool rgb=photo==2;
    Bytes b{static_cast<std::uint8_t>(little?'I':'M'),static_cast<std::uint8_t>(little?'I':'M')};
    auto put=[&](unsigned v,unsigned n){for(unsigned i=0;i<n;++i)b.push_back(static_cast<std::uint8_t>(v>>(8*(little?i:n-1-i))));};
    put(42,2);put(8,4);put(9,2);
    auto field=[&](unsigned tag,unsigned type,unsigned val){
        put(tag,2);put(type,2);put(1,4);put(val,type==3?2:4);if(type==3)put(0,2);
    };
    field(256,3,2);field(257,3,1);
    if(rgb){put(258,2);put(3,2);put(3,4);put(122,4);}else field(258,3,8);
    field(259,3,1);field(262,3,photo);
    field(273,4,rgb?128:122);field(277,3,rgb?3:1);field(278,4,1);field(279,4,rgb?6:2);
    put(0,4);require(b.size()==122,"fixture offset");
    if(rgb){put(8,2);put(8,2);put(8,2);b.insert(b.end(),{17,41,83,205,123,33});}
    else b.insert(b.end(),{17,205});
    return b;
}
int main(int argc,char** argv){try{
    unsigned good=0,bad=0;
    for(bool little:{false,true})for(unsigned photo:{0u,1u}){
        auto b=fixture(little,photo);auto im=cpv::decode_image(b);
        auto a=static_cast<std::uint8_t>(photo?17:238),c=static_cast<std::uint8_t>(photo?205:50);
        require(im.width==2&&im.height==1&&im.pixels==Bytes{a,a,a,255,c,c,c,255},"gray TIFF exact");++good;
        for(std::size_t n=0;n<b.size();++n){
            bool rejected=false;try{(void)cpv::decode_tiff(std::span(b).first(n));}catch(const std::runtime_error&){rejected=true;}
            require(rejected,"truncated TIFF accepted");++bad;
        }
    }
    for(bool little:{false,true}){
        auto im=cpv::decode_image(fixture(little,2));
        require(im.width==2&&im.height==1&&im.pixels==Bytes{83,41,17,255,33,123,205,255},"RGB TIFF exact");
    }
    if(argc==2){
        std::filesystem::path dir(argv[1]);std::filesystem::create_directories(dir);
        for(bool little:{false,true})for(unsigned photo:{0u,1u,2u}){
            auto b=fixture(little,photo);
            std::ofstream f(dir/((little?"II-":"MM-")+std::to_string(photo)+".tif"),std::ios::binary);
            f.write(reinterpret_cast<const char*>(b.data()),static_cast<std::streamsize>(b.size()));
            require(bool(f),"fixture export");
        }
    }else require(argc==1,"usage: tiff_tests [fixture-directory]");
    std::cout<<"Classic TIFF RGB: 2/2 exact PASS\n";
    std::cout<<"Classic TIFF grayscale: "<<good<<"/4 exact; "<<bad<<" truncated prefixes rejected PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
