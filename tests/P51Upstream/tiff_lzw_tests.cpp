#include "tiff_lzw.hpp"
#include <iostream>
#include <stdexcept>
using Bytes=std::vector<std::uint8_t>;
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
struct Bits {
    Bytes b;unsigned bits=0;std::uint32_t acc=0;
    void put(unsigned code,unsigned width){
        acc=(acc<<width)|code;bits+=width;
        while(bits>=8){bits-=8;b.push_back(static_cast<std::uint8_t>(acc>>bits));acc&=(1u<<bits)-1;}
    }
    Bytes finish(){if(bits)b.push_back(static_cast<std::uint8_t>(acc<<(8-bits)));return b;}
};
unsigned width_after(unsigned literals){
    // Fixed early-change boundaries derived from 258 initial free code,
    // with no dictionary insertion on the first data code.
    return literals>=1790?12:literals>=766?11:literals>=254?10:9;
}
int main(){try{
    unsigned good=0,bad=0;
    for(unsigned n:{1u,253u,254u,255u,765u,766u,767u,1789u,1790u,1791u,3839u,5000u}){
        Bits bits;bits.put(256,9);Bytes want;
        for(unsigned i=0;i<n;++i){auto v=static_cast<std::uint8_t>(i*29+7);bits.put(v,width_after(i));want.push_back(v);}
        bits.put(257,width_after(n));
        require(cpv::decode_tiff_lzw(bits.finish(),n)==want,"early-change literal stream");++good;
    }
    Bits kw;for(unsigned v:{256u,65u,258u,259u,257u})kw.put(v,9);
    require(cpv::decode_tiff_lzw(kw.finish(),6)==Bytes(6,65),"KwKwK chain");++good;
    Bits reset;reset.put(256,9);Bytes want;
    for(unsigned i=0;i<1800;++i){reset.put(i%256,width_after(i));want.push_back(static_cast<std::uint8_t>(i));}
    reset.put(256,12);reset.put(3,9);reset.put(257,9);want.push_back(3);
    auto valid=reset.finish();
    require(cpv::decode_tiff_lzw(valid,want.size())==want,"dictionary reset at 12 bits");++good;
    auto reject=[&](Bytes b,std::size_t n){
        bool rejected=false;try{(void)cpv::decode_tiff_lzw(b,n);}catch(const std::runtime_error&){rejected=true;}
        require(rejected,"invalid LZW accepted");++bad;
    };
    for(std::size_t i=0;i<valid.size();++i)reject(Bytes(valid.begin(),valid.begin()+i),want.size());
    reject(valid,0);reject(valid,268435457);reject(valid,want.size()-1);reject(valid,want.size()+1);
    auto trailing=valid;trailing.push_back(0);reject(trailing,want.size());
    for(auto codes:{std::vector<unsigned>{65,257},std::vector<unsigned>{256,258,257},
                    std::vector<unsigned>{256,65,260,257},std::vector<unsigned>{256,257}}){
        Bits b;for(auto c:codes)b.put(c,9);reject(b.finish(),1);
    }
    std::cout<<"Native TIFF LZW: "<<good<<"/14 exact, "<<bad<<" malformed/truncated rejected PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
