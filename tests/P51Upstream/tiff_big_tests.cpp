#include "tiff.hpp"
#include "image_decode.hpp"
#include <iostream>
#include <stdexcept>
using Bytes=std::vector<std::uint8_t>;
void require(bool v,const char* m){if(!v)throw std::runtime_error(m);}
Bytes fixture(bool little){
    Bytes b{static_cast<std::uint8_t>(little?'I':'M'),static_cast<std::uint8_t>(little?'I':'M')};
    auto put=[&](std::uint64_t v,unsigned n){
        for(unsigned i=0;i<n;++i)b.push_back(static_cast<std::uint8_t>(v>>(8*(little?i:n-1-i))));
    };
    put(43,2);put(8,2);put(0,2);put(16,8);put(9,8);
    auto field=[&](unsigned tag,unsigned type,std::uint64_t v){
        put(tag,2);put(type,2);put(1,8);
        auto n=type==3?2u:type==4?4u:8u;put(v,n);if(n<8)put(0,8-n);
    };
    field(256,4,2);field(257,4,1);field(258,3,8);field(259,3,1);
    field(262,3,1);field(273,16,216);field(277,3,1);field(278,4,1);field(279,16,2);
    put(0,8);while(b.size()<216)b.push_back(0);b.push_back(17);b.push_back(205);return b;
}
int main(){try{
    unsigned good=0,bad=0;
    for(bool little:{false,true}){
        auto b=fixture(little);auto im=cpv::decode_image(b);
        require(im.width==2&&im.height==1&&im.pixels==Bytes{17,17,17,255,205,205,205,255},"BigTIFF exact");++good;
        for(std::size_t n=0;n<b.size();++n){
            bool rejected=false;try{(void)cpv::decode_tiff(std::span(b).first(n));}
            catch(const std::runtime_error&){rejected=true;}
            require(rejected,"truncated BigTIFF accepted");++bad;
        }
    }
    std::cout<<"Native BigTIFF: "<<good<<"/2 exact, "<<bad<<"/436 truncated rejected PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
