#include "jpeg.hpp"
#include <array>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <algorithm>
using Bytes=std::vector<std::uint8_t>;
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
void segment(Bytes& b,unsigned marker,const Bytes& p){
    const auto len=p.size()+2;
    b.insert(b.end(),{255,static_cast<std::uint8_t>(marker),static_cast<std::uint8_t>(len>>8),static_cast<std::uint8_t>(len)});
    b.insert(b.end(),p.begin(),p.end());
}
// One grayscale block. Independent Pillow/libjpeg check of 8, +/-512
// and nonzero AC 512 performed locally; expected values also follow IDCT.
Bytes fixture(unsigned q,bool negative=false,bool ac=false,bool wide=true,unsigned sof=0xc1,unsigned precision=8){
    Bytes b{255,216},table{static_cast<std::uint8_t>(wide?16:0)};
    for(unsigned i=0;i<64;++i){
        unsigned v=i==(ac?1u:0u)?q:1;
        if(wide)table.push_back(static_cast<std::uint8_t>(v>>8));
        table.push_back(static_cast<std::uint8_t>(v));
    }
    segment(b,0xdb,table);
    segment(b,sof,{static_cast<std::uint8_t>(precision),0,8,0,8,1,1,0x11,0});
    Bytes dc{0,1};dc.resize(17,0);dc.push_back(ac?0:1);
    Bytes at{16,1};if(ac)at.push_back(1);at.resize(17,0);
    if(ac)at.insert(at.end(),{1,0});else at.push_back(0);
    dc.insert(dc.end(),at.begin(),at.end());segment(b,0xc4,dc);
    segment(b,0xda,{1,1,0,0,63,0});
    b.insert(b.end(),{static_cast<std::uint8_t>(ac?0x37:negative?0x1f:0x5f),255,217});
    return b;
}
void verify(const Bytes& b,const std::array<unsigned,8>& row){
    const auto im=cpv::decode_jpeg(b);require(im.width==8&&im.height==8&&im.pixels.size()==256,"SOF1 dimensions");
    for(unsigned y=0;y<8;++y)for(unsigned x=0;x<8;++x){
        auto k=(y*8+x)*4;
        require(im.pixels[k]==row[x]&&im.pixels[k+1]==row[x]&&im.pixels[k+2]==row[x]&&im.pixels[k+3]==255,"SOF1 analytical pixels");
    }
}
void reject(const Bytes& b){
    try{(void)cpv::decode_jpeg(b);}catch(const std::runtime_error&){return;}
    throw std::runtime_error("accepted invalid extended JPEG");
}
int main(){try{
    auto uniform=[](unsigned v){std::array<unsigned,8> a{};a.fill(v);return a;};
    verify(fixture(8,false,false,false),uniform(129));
    verify(fixture(512),uniform(192));
    verify(fixture(512,true),uniform(64));
    verify(fixture(512,false,true),{217,203,178,146,110,78,53,39});
    // Arithmetic saturation stress, not a claim of reference parity for
    // nonphysical dequantized coefficients.
    verify(fixture(65535),uniform(255));
    verify(fixture(65535,true),uniform(0));
    unsigned invalid=0;
    auto b=fixture(512);
    for(std::size_t n=0;n<b.size();++n){reject(Bytes(b.begin(),b.begin()+n));++invalid;}
    auto bad=[&](Bytes bytes){reject(bytes);++invalid;};
    bad(fixture(0));bad(fixture(512,false,false,true,0xc0));bad(fixture(512,false,false,true,0xc1,12));
    auto v=b;v[6]=0x20;bad(v);
    v=b;v[6]=0x14;bad(v);
    std::cout<<"SOF1 8-bit samples: 6/6 analytical fixtures PASS (including genuine 16-bit DQT, AC and saturation); "<<invalid<<" invalid/truncated rejected\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
