#include "DeflatePrefix.h"
#include <algorithm>
#include <array>
#include <queue>
#include <utility>
#include <functional>
#include <stdexcept>
#include <vector>
namespace cpv::deflate {
namespace {
[[noreturn]] void bad(){throw std::runtime_error("invalid or oversized zlib/DEFLATE stream");}
constexpr unsigned lb[]={3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258};
constexpr unsigned le[]={0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0};
constexpr unsigned db[]={1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577};
constexpr unsigned de[]={0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13};
constexpr unsigned order[]={16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15};
struct Reader{
    View b;std::size_t p=0;
    unsigned get(unsigned n){if(n>16||p>b.size()*8||n>b.size()*8-p)bad();unsigned v=0;for(unsigned i=0;i<n;++i,++p)v|=unsigned((b[p/8]>>(p%8))&1u)<<i;return v;}
    void align(){p=(p+7)&~std::size_t(7);}
};
struct Tree{
    std::array<unsigned,16> count{},first{},offset{};
    std::vector<unsigned> symbols;
    unsigned max=0;
    explicit Tree(const std::vector<unsigned>& lengths,bool allowEmpty=false,bool allowSingle=true){
        for(auto n:lengths){if(n>15)bad();if(n){++count[n];max=std::max(max,n);}}
        if(!max){if(!allowEmpty)bad();return;}
        int left=1;unsigned code=0,off=0;
        for(unsigned n=1;n<=15;++n){left=left*2-static_cast<int>(count[n]);if(left<0)bad();code=(code+count[n-1])*2;first[n]=code;offset[n]=off;off+=count[n];}
        if(left && !(allowSingle&&max==1&&off==1))bad();
        symbols.resize(off);auto next=offset;
        for(unsigned s=0;s<lengths.size();++s)if(lengths[s])symbols[next[lengths[s]]++]=s;
    }
    unsigned read(Reader& r)const{
        unsigned code=0;
        for(unsigned n=1;n<=max;++n){code=(code<<1)|r.get(1);if(code>=first[n]&&code-first[n]<count[n])return symbols[offset[n]+code-first[n]];}
        bad();
    }
};
std::vector<unsigned> fixedLit(){std::vector<unsigned> n(288,8);for(unsigned i=144;i<256;++i)n[i]=9;for(unsigned i=256;i<280;++i)n[i]=7;return n;}
std::uint32_t adler(View b){std::uint32_t a=1,s=0;for(auto v:b){a=(a+v)%65521;s=(s+a)%65521;}return (s<<16)|a;}
void decodeBlock(Reader& r,const Tree& lit,const Tree& dist,Bytes& out,std::size_t expected,unsigned window){
    for(;;){
        unsigned s=lit.read(r);
        if(s<256){if(out.size()==expected)bad();out.push_back(static_cast<std::uint8_t>(s));continue;}
        if(s==256)return;
        if(s>285)bad();
        unsigned n=lb[s-257]+r.get(le[s-257]);
        unsigned d=dist.read(r);if(d>=30)bad();
        d=db[d]+r.get(de[d]);
        if(d>window||d>out.size()||n>expected-out.size())bad();
        for(unsigned j=0;j<n;++j)out.push_back(out[out.size()-d]);
    }
}
void dynamicBlock(Reader& r,Bytes& out,std::size_t expected,unsigned window){
    unsigned nl=r.get(5)+257,nd=r.get(5)+1,nc=r.get(4)+4;
    if(nl>286||nd>32)bad();
    std::vector<unsigned> cl(19);for(unsigned i=0;i<nc;++i)cl[order[i]]=r.get(3);
    Tree codes(cl,false,false);std::vector<unsigned> all;all.reserve(nl+nd);
    while(all.size()<nl+nd){
        auto s=codes.read(r);if(s<16){all.push_back(s);continue;}
        unsigned n=0,v=0;
        if(s==16){if(all.empty())bad();v=all.back();n=r.get(2)+3;}
        else if(s==17)n=r.get(3)+3;else if(s==18)n=r.get(7)+11;else bad();
        if(n>nl+nd-all.size())bad();all.insert(all.end(),n,v);
    }
    if(!all[256])bad();
    Tree lit(std::vector<unsigned>(all.begin(),all.begin()+nl));
    Tree dist(std::vector<unsigned>(all.begin()+nl,all.end()),true);
    decodeBlock(r,lit,dist,out,expected,window);
}
}
InflatedPrefix inflate_zlib_prefix(View input,std::size_t expected){
    if(input.size()<6||input.size()>pack::limit+pack::limit/4+65536||expected>pack::limit)bad();
    unsigned cmf=input[0],flg=input[1];
    if((cmf&15)!=8||(cmf>>4)>7||((cmf*256+flg)%31)||(flg&32))bad();
    unsigned window=1u<<((cmf>>4)+8);
    Reader r{input.subspan(2)};Bytes out;out.reserve(expected);
    bool final=false;
    while(!final){
        final=r.get(1)!=0;auto type=r.get(2);
        if(type==0){r.align();unsigned n=r.get(16),inv=r.get(16);if((n^65535u)!=inv||n>expected-out.size())bad();for(unsigned i=0;i<n;++i)out.push_back(static_cast<std::uint8_t>(r.get(8)));}
        else if(type==1){Tree lit(fixedLit()),dist(std::vector<unsigned>(32,5));decodeBlock(r,lit,dist,out,expected,window);}
        else if(type==2)dynamicBlock(r,out,expected,window);
        else bad();
    }
    if(out.size()!=expected)bad();
    const auto tail=std::size_t(2)+(r.p+7)/8;
    if(tail>input.size()||4>input.size()-tail)bad();
    std::uint32_t checksum=0;for(auto v:input.subspan(tail,4))checksum=(checksum<<8)|v;
    if(adler(out)!=checksum)bad();return {std::move(out),tail+4};
}
}
