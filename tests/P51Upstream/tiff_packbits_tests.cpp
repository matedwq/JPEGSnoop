#include "tiff_packbits.hpp"
#include <iostream>
#include <stdexcept>
using Bytes=std::vector<std::uint8_t>;
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
int main(){try{
    unsigned good=0,bad=0;
    for(unsigned code=0;code<256;++code){
        if(code==128)continue;
        Bytes in{128,static_cast<std::uint8_t>(code)},want;
        if(code<128){
            for(unsigned i=0;i<=code;++i)want.push_back(static_cast<std::uint8_t>(i*13+9));
            in.insert(in.end(),want.begin(),want.end());
        }else{in.push_back(77);want.assign(257-code,77);}
        in.push_back(128);
        require(cpv::decode_tiff_packbits(in,want.size(),1)==want,"PackBits control byte");++good;
    }
    Bytes mixed{128,0,7,255,9,128,2,1,2,3,128};
    require(cpv::decode_tiff_packbits(mixed,3,2)==Bytes{7,9,9,1,2,3},"mixed row boundary");++good;
    auto reject=[&](Bytes in,std::size_t w,std::size_t h){
        bool rejected=false;try{(void)cpv::decode_tiff_packbits(in,w,h);}catch(const std::runtime_error&){rejected=true;}
        require(rejected,"malformed PackBits accepted");++bad;
    };
    reject({},1,1);reject({128,128},1,1);reject({2,1,2},3,1);
    reject({255},2,1);reject({255,7},1,2);reject({1,7,8},1,2);
    reject({0,7,0,8},1,1);reject({0,7},2,1);reject({0,7},1,2);
    reject({0,7},0,1);reject({0,7},1,0);reject({0,7},268435457,1);
    reject({0,7},268435456,2);reject({128,0,7,128,1,8},1,2);
    for(std::size_t n=0;n<10;++n)reject(Bytes(mixed.begin(),mixed.begin()+n),3,2);
    std::cout<<"Native TIFF PackBits: "<<good<<"/256 exact, "<<bad<<"/24 malformed rejected PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
