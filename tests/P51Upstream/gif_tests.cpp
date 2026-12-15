#include "gif.hpp"
#include <array>
#include <algorithm>
#include <iostream>
#include <stdexcept>
#include <vector>
using Bytes=std::vector<std::uint8_t>;
void require(bool b,const char* s){if(!b)throw std::runtime_error(s);}
struct Codes{
    Bytes bytes;unsigned used=0,acc=0;
    void put(unsigned code,unsigned width){
        acc|=code<<used;used+=width;
        while(used>=8){bytes.push_back(static_cast<std::uint8_t>(acc));acc>>=8;used-=8;}
    }
    Bytes finish(){if(used)bytes.push_back(static_cast<std::uint8_t>(acc));return bytes;}
};
Bytes literals(const Bytes& indices,unsigned min=2){
    Codes c;unsigned clear=1u<<min,width=min+1;
    c.put(clear,width);
    // Encoder test emits only literals. After j literals, dictionary has
    // (clear+2)+(j-1) entries (up to 4096); code size grows at powers of two.
    for(std::size_t j=0;j<indices.size();++j){
        c.put(indices[j],width);
        if(j&&width<12&&clear+2+j==(1u<<width))++width;
    }
    c.put(clear+1,width);return c.finish();
}
void word(Bytes& b,unsigned x){b.push_back(static_cast<std::uint8_t>(x));b.push_back(static_cast<std::uint8_t>(x>>8));}
void blocks(Bytes& b,const Bytes& z){
    for(std::size_t p=0;p<z.size();){auto n=std::min<std::size_t>(7,z.size()-p);b.push_back(static_cast<std::uint8_t>(n));b.insert(b.end(),z.begin()+p,z.begin()+p+n);p+=n;}b.push_back(0);
}
Bytes fixture(){
    Bytes b{'G','I','F','8','9','a'};word(b,3);word(b,2);b.insert(b.end(),{0x81,0,0,0,0,0,255,0,0,0,255,0,0,0,255});
    b.insert(b.end(),{0x21,0xff,11,'N','E','T','S','C','A','P','E','2','.','0',3,1,2,0,0});
    b.insert(b.end(),{0x21,0xfe,3,'a','b','c',0});
    b.insert(b.end(),{0x21,0xf9,4,5,3,0,2,0,0x2c});
    word(b,0);word(b,0);word(b,3);word(b,2);b.push_back(0);
    b.push_back(2);blocks(b,literals({0,1,2,3,2,1}));
    b.insert(b.end(),{0x21,0xf9,4,12,7,0,0,0,0x2c});
    word(b,1);word(b,0);word(b,2);word(b,2);b.push_back(0x80);
    b.insert(b.end(),{50,60,70,80,90,100});b.push_back(2);blocks(b,literals({0,1,1,0}));
    b.push_back(0x3b);return b;
}
template<class F>void reject(F fn){try{fn();}catch(const std::runtime_error&){return;}throw std::runtime_error("invalid GIF accepted");}
int main(){try{
    unsigned lzw=0;
    for(unsigned min=2;min<=8;++min){
        Bytes want(6000);for(std::size_t i=0;i<want.size();++i)want[i]=static_cast<std::uint8_t>(i% (1u<<min));
        require(cpv::decode_gif_lzw(literals(want,min),min,want.size())==want,"LZW full dictionary and width transitions");++lzw;
    }
    Codes kw;kw.put(4,3);kw.put(0,3);kw.put(6,3);kw.put(5,3);
    require(cpv::decode_gif_lzw(kw.finish(),2,3)==Bytes{0,0,0},"KwKwK");++lzw;
    Codes reset;reset.put(4,3);reset.put(1,3);reset.put(2,3);reset.put(3,3);reset.put(4,4);reset.put(0,3);reset.put(5,3);
    require(cpv::decode_gif_lzw(reset.finish(),2,4)==Bytes{1,2,3,0},"clear after width growth");++lzw;
    auto b=fixture();auto g=cpv::decode_gif(b);
    require(g.width==3&&g.height==2&&g.frames.size()==2&&g.loop_count==2&&g.background&&*g.background==std::array<std::uint8_t,4>{0,0,0,255},"GIF header/loop");
    const auto& a=g.frames[0];const auto& f=g.frames[1];
    require(a.image.width==3&&a.image.height==2&&a.delay_cs==3&&a.transparent_index==2&&a.dispose==cpv::GifDispose::keep,"GIF first control");
    require(a.image.pixels==Bytes{0,0,0,255,0,0,255,255,0,255,0,0,255,0,0,255,0,255,0,0,0,0,255,255},"GIF first pixels");
    require(f.x==1&&f.y==0&&f.image.width==2&&f.image.height==2&&f.delay_cs==7&&!f.transparent_index&&f.dispose==cpv::GifDispose::previous,"GIF local rectangle");
    require(f.image.pixels==Bytes{70,60,50,255,100,90,80,255,100,90,80,255,70,60,50,255},"GIF local palette");
    unsigned rejected=0;
    for(std::size_t n=0;n<b.size();++n){reject([&]{(void)cpv::decode_gif(std::span(b).first(n));});++rejected;}
    auto bad=[&](Bytes v){reject([&]{(void)cpv::decode_gif(v);});++rejected;};
    auto v=b;v[0]='X';bad(v);v=b;v[6]=0;v[7]=0;bad(v);
    v=b;v.push_back(0);bad(v);
    v=b;v[11]=9;bad(v);
    auto z=literals({0,1,2});
    for(unsigned min:{1u,9u}){reject([&]{(void)cpv::decode_gif_lzw(z,min,3);});++rejected;}
    for(unsigned count:{2u,4u}){reject([&]{(void)cpv::decode_gif_lzw(z,2,count);});++rejected;}
    Codes invalid;invalid.put(4,3);invalid.put(0,3);invalid.put(7,3);
    auto broken=invalid.finish();reject([&]{(void)cpv::decode_gif_lzw(broken,2,4);});++rejected;
    std::cout<<"Native GIF LZW: "<<lzw<<"/9 exact PASS, full dictionary, 12-bit widths, KwKwK and clear\n";
    std::cout<<"Native GIF rectangles: 2/2 exact PASS; "<<rejected<<" invalid/truncated rejected\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
