#include "webp_vp8.hpp"
#include <iostream>
#include <stdexcept>
using B=std::vector<std::uint8_t>;
void require(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
int main(){try{
    B zeros(64,0);
    cpv::Vp8Bool a(zeros);
    for(unsigned p=0;p<256;++p)require(!a.read(p),"zero arithmetic code");
    B ones(64,255);ones[0]=254;
    cpv::Vp8Bool b(ones);
    for(unsigned i=0;i<128;++i)require(b.read(128),"upper arithmetic code");
    unsigned rejected=0;
    auto reject=[&](B in){bool failed=false;try{(void)cpv::read_vp8_header(in);}catch(const std::runtime_error&){failed=true;}require(failed,"invalid VP8 accepted");++rejected;};
    B f{0x10,2,0,0x9d,1,0x2a,17,0,19,0}; // control=16
    f.resize(30,0);
    auto h=cpv::read_vp8_header(f);
    require(h.width==17&&h.height==19&&h.control.size==16&&h.coefficients.size()==1&&h.coefficients[0].offset==26&&h.coefficients[0].size==4,"basic VP8 header");
    require(!h.segmented&&!h.filter_level&&!h.quantizer&&!h.refresh_entropy,"zero control prefix");
    for(std::size_t i=0;i<26;++i)reject(B(f.begin(),f.begin()+i));
    auto x=f;x[0]|=1;reject(x);x=f;x[0]&=~16;reject(x);
    x=f;x[0]|=8;reject(x);x=f;x[3]=0;reject(x);x=f;x[6]=0;reject(x);
    x=f;x[1]=0;reject(x);x=f;x[0]=0x30;x[1]=0;reject(x);
    bool short_read=false;try{cpv::Vp8Bool q(std::span<const std::uint8_t>(zeros).first(1));for(int i=0;i<32;++i)(void)q.read();}catch(const std::runtime_error&){short_read=true;}
    require(short_read,"arithmetic reader crossed partition");
    std::cout<<"Native VP8 control prefix: arithmetic zero/one, header and "<<rejected<<" malformed cases PASS\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
