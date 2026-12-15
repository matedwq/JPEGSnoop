#include "jpeg.hpp"
#include <algorithm>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <initializer_list>
using Bytes=std::vector<std::uint8_t>;
void check(bool ok,const char* name){if(!ok)throw std::runtime_error(name);}
void marker(Bytes& b,unsigned m,const Bytes& p){
    b.push_back(255);b.push_back(static_cast<std::uint8_t>(m));
    auto n=p.size()+2;b.push_back(static_cast<std::uint8_t>(n>>8));b.push_back(static_cast<std::uint8_t>(n));
    b.insert(b.end(),p.begin(),p.end());
}
struct Writer {
    Bytes& b;unsigned value=0,bits=0;
    void bit(unsigned v){value=(value<<1)|(v&1);if(++bits==8){b.push_back(static_cast<std::uint8_t>(value));if(value==255)b.push_back(0);value=bits=0;}}
    void put(unsigned v,unsigned n){while(n)bit(v>>--n);}
    void align(){while(bits)bit(1);}
};
// DC: code 0 -> category 0; code 10 -> category 4.
// AC: code 0 -> EOB; code 10 -> run0,size1; code 110 -> ZRL.
Bytes fixture(unsigned w,unsigned h,unsigned sampling=0x11,bool color=false,bool ac=false,bool restart=false,bool dc=false){
    Bytes b{255,216};
    Bytes q(65,8);q[0]=0;marker(b,0xdb,q);
    Bytes f{8,static_cast<std::uint8_t>(h>>8),static_cast<std::uint8_t>(h),static_cast<std::uint8_t>(w>>8),static_cast<std::uint8_t>(w),static_cast<std::uint8_t>(color?3:1),1,static_cast<std::uint8_t>(sampling),0};
    if(color)f.insert(f.end(),{2,0x11,0,3,0x11,0});
    marker(b,0xc0,f);
    Bytes tables{0,1,1};tables.resize(17,0);tables.insert(tables.end(),{0,4});
    Bytes at{0x10,1,1,1};at.resize(17,0);at.insert(at.end(),{0,1,0xf0});tables.insert(tables.end(),at.begin(),at.end());
    marker(b,0xc4,tables);
    if(restart)marker(b,0xdd,{0,1});
    Bytes scan{static_cast<std::uint8_t>(color?3:1),1,0};if(color)scan.insert(scan.end(),{2,0,3,0});scan.insert(scan.end(),{0,63,0});marker(b,0xda,scan);
    Writer out{b};unsigned sh=color?sampling>>4:1,sv=color?sampling&15:1;
    unsigned cols=(w+sh*8-1)/(sh*8),rows=(h+sv*8-1)/(sv*8),mcu=0,rst=0;
    for(unsigned y=0;y<rows;++y)for(unsigned x=0;x<cols;++x,++mcu){
        if(restart&&mcu){out.align();b.insert(b.end(),{255,static_cast<std::uint8_t>(0xd0+rst)});rst=(rst+1)&7;}
        for(unsigned j=0;j<sh*sv+(color?2:0);++j){
            bool nonzero=dc&&j==0&&(mcu==0||restart);
            if(nonzero){out.put(2,2);out.put(8,4);}else out.bit(0);
            if(ac&&j==0){out.put(2,2);out.bit(1);}
            out.bit(0);
        }
    }
    out.align();b.insert(b.end(),{255,217});return b;
}
void reject(const Bytes& b){try{(void)cpv::decode_jpeg(b);}catch(const std::runtime_error&){return;}throw std::runtime_error("accepted invalid JPEG");}
std::size_t findMarker(const Bytes& b,unsigned m){
    for(std::size_t i=0;i+1<b.size();++i)if(b[i]==255&&b[i+1]==m)return i;
    throw std::runtime_error("fixture marker missing");
}
int main(){
    try{
        unsigned valid=0,invalid=0;
        auto uniform=[&](Bytes b,unsigned w,unsigned h,unsigned v){
            auto im=cpv::decode_jpeg(b);check(im.width==w&&im.height==h&&im.pixels.size()==std::size_t(w)*h*4,"dimensions");
            for(std::size_t i=0;i<im.pixels.size();i+=4)check(im.pixels[i]==v&&im.pixels[i+1]==v&&im.pixels[i+2]==v&&im.pixels[i+3]==255,"uniform pixel");
            ++valid;
        };
        uniform(fixture(1,1),1,1,128);
        uniform(fixture(17,9),17,9,128);
        uniform(fixture(17,9,0x11,false,false,false,true),17,9,136);
        uniform(fixture(19,17,0x11,true),19,17,128);
        uniform(fixture(19,17,0x21,true),19,17,128);
        uniform(fixture(19,17,0x22,true),19,17,128);
        uniform(fixture(81,9,0x11,false,false,true,true),81,9,136);
        auto ac=cpv::decode_jpeg(fixture(8,8,0x11,false,true));
        // Analytical IDCT for F(1,0)=8: horizontal cosine, identical rows.
        constexpr unsigned row[]={129,129,129,128,128,127,127,127};
        for(unsigned y=0;y<8;++y)for(unsigned x=0;x<8;++x){
            auto i=(y*8+x)*4;check(ac.pixels[i]==row[x]&&ac.pixels[i+1]==row[x]&&ac.pixels[i+2]==row[x]&&ac.pixels[i+3]==255,"AC IDCT");
        }
        ++valid;
        // Non-neutral luma, neutral chroma; first luma block 136.
        auto col=cpv::decode_jpeg(fixture(16,16,0x22,true,false,false,true));
        check(col.pixels[0]==136&&col.pixels[1]==136&&col.pixels[2]==136,"color DC");++valid;
        auto b=fixture(17,9,0x22,true);
        for(std::size_t n=0;n<b.size();++n){reject(Bytes(b.begin(),b.begin()+n));++invalid;}
        auto bad=[&](Bytes v){reject(v);++invalid;};
        auto sof=findMarker(b,0xc0),dqt=findMarker(b,0xdb),dht=findMarker(b,0xc4),sos=findMarker(b,0xda);
        auto v=b;v[sof+1]=0xc2;bad(v);
        v=b;v[sof+4]=12;bad(v);
        v=b;v[sof+5]=v[sof+6]=0;bad(v);
        v=b;v[sof+5]=v[sof+6]=v[sof+7]=v[sof+8]=255;bad(v);
        v=b;v[sof+11]=0;bad(v);
        v=b;v[dqt+5]=0;bad(v);
        v=b;v[dht+5]=3;bad(v);
        v=b;v[sos+6]=0x44;bad(v);
        v=b;v[sos+4]=1;bad(v);
        v=b;v[v.size()-1]=0xd8;bad(v);
        v=fixture(17,9,0x11,false,false,true);v[findMarker(v,0xd0)+1]=0xd1;bad(v);
        std::cout<<"Native JPEG baseline: "<<valid<<" synthetic pixel fixtures PASS; "<<invalid<<" malformed/truncated cases rejected\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
