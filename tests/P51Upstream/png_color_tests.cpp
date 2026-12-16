#include "png.hpp"
#include "image_decode.hpp"
#include "deflate.hpp"
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string_view>
using cpv::pack::Bytes;using cpv::pack::View;
void require(bool ok,const char* name){if(!ok)throw std::runtime_error(name);}
void put32(Bytes& b,std::uint32_t x){for(int s=24;s>=0;s-=8)b.push_back(static_cast<std::uint8_t>(x>>s));}
std::uint32_t crc(View b){std::uint32_t c=0xffffffff;for(auto v:b){c^=v;for(int i=0;i<8;++i)c=(c>>1)^((c&1)?0xedb88320u:0);}return c^0xffffffffu;}
void chunk(Bytes& b,std::string_view tag,View data){
    put32(b,static_cast<std::uint32_t>(data.size()));auto p=b.size();
    b.insert(b.end(),tag.begin(),tag.end());b.insert(b.end(),data.begin(),data.end());put32(b,crc(View(b).subspan(p)));
}
struct Case{unsigned color,depth,channels;};
constexpr Case cases[]={{0,1,1},{0,2,1},{0,4,1},{0,8,1},{0,16,1},{2,8,3},{2,16,3},{3,1,1},{3,2,1},{3,4,1},{3,8,1},{4,8,2},{4,16,2},{6,8,4},{6,16,4}};
unsigned value(Case c,unsigned x,unsigned y,unsigned k){return (x*257u+y*17u+k*131u)&((1u<<c.depth)-1);}
Bytes fixture(Case c,bool trns=false,unsigned fault=0,bool adam=false,unsigned w=9,unsigned h=5){
    Bytes b{137,80,78,71,13,10,26,10},hdr;put32(hdr,w);put32(hdr,h);
    hdr.insert(hdr.end(),{static_cast<std::uint8_t>(c.depth),static_cast<std::uint8_t>(c.color),0,0,static_cast<std::uint8_t>(adam?1:0)});chunk(b,"IHDR",hdr);
    if(c.color==3&&fault!=1){
        Bytes pal;unsigned count=fault==2?1:1u<<c.depth;
        for(unsigned i=0;i<count;++i)pal.insert(pal.end(),{static_cast<std::uint8_t>(i*17),static_cast<std::uint8_t>(255-i),static_cast<std::uint8_t>(i*3)});
        chunk(b,"PLTE",pal);
    }
    if(trns){
        Bytes alpha;
        if(c.color==3)alpha={13};
        else for(unsigned k=0;k<(c.color==0?1u:3u);++k){unsigned v=value(c,0,0,k);alpha.push_back(static_cast<std::uint8_t>(v>>8));alpha.push_back(static_cast<std::uint8_t>(v));}
        chunk(b,"tRNS",alpha);
    }
    Bytes raw;
    // Select pass membership by pixel coordinate, independently of decoder
    // pass extent arithmetic. Pack each row independently.
    auto passOf=[](unsigned x,unsigned y){
        if(y%2)return 6u;if(x%2)return 5u;if(y%4)return 4u;
        if(x%4)return 3u;if(y%8)return 2u;if(x%8)return 1u;return 0u;
    };
    for(unsigned pass=0;pass<(adam?7u:1u);++pass)for(unsigned y=0;y<h;++y){
        std::vector<unsigned> values;
        for(unsigned x=0;x<w;++x)if(!adam||passOf(x,y)==pass)
            for(unsigned k=0;k<c.channels;++k)values.push_back(value(c,x,y,k));
        if(values.empty())continue;
        raw.push_back(0);Bytes bytes((values.size()*c.depth+7)/8);
        for(std::size_t i=0;i<values.size();++i){
            unsigned v=values[i];
            if(c.depth==16){bytes[i*2]=static_cast<std::uint8_t>(v>>8);bytes[i*2+1]=static_cast<std::uint8_t>(v);}
            else if(c.depth==8)bytes[i]=static_cast<std::uint8_t>(v);
            else{auto bit=i*c.depth;bytes[bit/8]|=static_cast<std::uint8_t>(v<<(8-c.depth-bit%8));}
        }
        raw.insert(raw.end(),bytes.begin(),bytes.end());
    }
    if(fault==3&&!raw.empty())raw.pop_back();
    if(fault==4)raw.push_back(0);
    if(fault==5&&!raw.empty())raw[0]=5;
    auto z=cpv::deflate::encode_zlib(raw);chunk(b,"IDAT",z);chunk(b,"IEND",{});return b;
}
void reject(const Bytes& b){try{(void)cpv::decode_png(b);}catch(const std::runtime_error&){return;}throw std::runtime_error("invalid PNG accepted");}
int main(int argc,char** argv){try{
    require(argc<=2,"usage: png_color_tests [export-directory]");
    if(argc==2)std::filesystem::create_directories(argv[1]);
    unsigned count=0,rejected=0,adamCount=0;
    for(auto c:cases)for(bool trns:{false,true}){
        if(trns&&(c.color==4||c.color==6))continue;
        auto b=fixture(c,trns);auto im=cpv::decode_png(b);
        auto dispatched=cpv::decode_image(b);
        require(dispatched.width==im.width&&dispatched.height==im.height&&dispatched.pixels==im.pixels,"PNG signature dispatch");
        require(im.width==9&&im.height==5&&im.pixels.size()==180,"PNG dimensions");
        unsigned max=(1u<<c.depth)-1;
        auto scale=[&](unsigned v){return (v*255+max/2)/max;};
        for(unsigned y=0;y<5;++y)for(unsigned x=0;x<9;++x){
            auto g=value(c,x,y,0);std::array<unsigned,4> want{};
            if(c.color==3)want={unsigned(static_cast<std::uint8_t>(g*3)),255-g,unsigned(static_cast<std::uint8_t>(g*17)),trns&&g==0?13u:255u};
            else if(c.color==0||c.color==4)want={scale(g),scale(g),scale(g),c.color==4?scale(value(c,x,y,1)):trns&&g==0?0u:255u};
            else{
                auto v=value(c,x,y,1),z=value(c,x,y,2);
                want={scale(z),scale(v),scale(g),c.color==6?scale(value(c,x,y,3)):trns&&g==value(c,0,0,0)&&v==value(c,0,0,1)&&z==value(c,0,0,2)?0u:255u};
            }
            for(unsigned k=0;k<4;++k)require(im.pixels[(y*9+x)*4+k]==want[k],"PNG color/sample mismatch");
        }
        ++count;
        auto interlaced=fixture(c,trns,0,true);
        auto ai=cpv::decode_png(interlaced);
        dispatched=cpv::decode_image(interlaced);
        require(dispatched.width==ai.width&&dispatched.height==ai.height&&dispatched.pixels==ai.pixels,"Adam7 signature dispatch");
        require(ai.width==im.width&&ai.height==im.height&&ai.pixels==im.pixels,"Adam7 vs noninterlaced exact");
        ++adamCount;
        if(argc==2)for(bool adam:{false,true}){
            auto name="type"+std::to_string(c.color)+"-depth"+std::to_string(c.depth)+"-trns"+std::to_string(trns)+"-adam"+std::to_string(adam)+".png";
            auto path=std::filesystem::path(argv[1])/name;
            const auto& data=adam?interlaced:b;
            std::ofstream out(path,std::ios::binary|std::ios::trunc);
            out.write(reinterpret_cast<const char*>(data.data()),static_cast<std::streamsize>(data.size()));require(bool(out),"PNG fixture export");
        }
        for(std::size_t n=0;n<interlaced.size();++n){reject(Bytes(interlaced.begin(),interlaced.begin()+n));++rejected;}
        for(const auto& dims: {std::array<unsigned,2>{1,1},std::array<unsigned,2>{1,9},std::array<unsigned,2>{9,1},std::array<unsigned,2>{2,3},std::array<unsigned,2>{17,19}}){
            auto plain=cpv::decode_png(fixture(c,trns,0,false,dims[0],dims[1]));
            auto adam=cpv::decode_png(fixture(c,trns,0,true,dims[0],dims[1]));
            require(plain.width==adam.width&&plain.height==adam.height&&plain.pixels==adam.pixels,"Adam7 small/odd dimensions");
            ++adamCount;
        }
        for(std::size_t n=0;n<b.size();++n){reject(Bytes(b.begin(),b.begin()+n));++rejected;}
    }
    reject(fixture({3,2,1},false,1));++rejected;
    reject(fixture({3,2,1},false,2));++rejected;
    reject(fixture({6,8,4},true));++rejected;
    reject(fixture({2,4,3}));++rejected;
    for(unsigned fault:{3u,4u,5u}){reject(fixture({6,8,4},false,fault,true));++rejected;}
    reject(fixture({3,2,1},false,1,true));++rejected;
    reject(fixture({3,2,1},false,2,true));++rejected;
    require(adamCount==156,"Adam7 matrix count");
    std::cout<<"Native PNG signature dispatch: 52/52 exact PASS\n";
    std::cout<<"Native Adam7: "<<adamCount<<"/156 exact PASS\n";
    std::cout<<"Native PNG color/depth: "<<count<<"/26 exact PASS; "<<rejected<<" invalid/truncated rejected\n";
    require(count==26,"PNG matrix count");return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
