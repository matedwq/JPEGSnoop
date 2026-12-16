#include "apng.hpp"
#include "png.hpp"
#include "deflate.hpp"
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string_view>
using cpv::pack::Bytes;using cpv::pack::View;
void require(bool b,const char* why){if(!b)throw std::runtime_error(why);}
void put32(Bytes& b,std::uint32_t v){for(int i=24;i>=0;i-=8)b.push_back(static_cast<std::uint8_t>(v>>i));}
void put16(Bytes& b,unsigned v){b.push_back(static_cast<std::uint8_t>(v>>8));b.push_back(static_cast<std::uint8_t>(v));}
std::uint32_t crc(View b){std::uint32_t c=0xffffffff;for(auto v:b){c^=v;for(int i=0;i<8;++i)c=(c>>1)^((c&1)?0xedb88320u:0);}return c^0xffffffffu;}
void chunk(Bytes& b,std::string_view tag,View d){
    put32(b,static_cast<std::uint32_t>(d.size()));auto p=b.size();
    b.insert(b.end(),tag.begin(),tag.end());b.insert(b.end(),d.begin(),d.end());put32(b,crc(View(b).subspan(p)));
}
Bytes pixels(unsigned w,unsigned h,unsigned seed,bool indexed){
    Bytes b;
    for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
        auto v=(x+3*y+seed)%4;
        if(indexed){
            b.insert(b.end(),{static_cast<std::uint8_t>(v*50),static_cast<std::uint8_t>(255-v*20),static_cast<std::uint8_t>(v*70),static_cast<std::uint8_t>(v?255:73)});
        }else b.insert(b.end(),{static_cast<std::uint8_t>(x*13+seed),static_cast<std::uint8_t>(y*17+seed),static_cast<std::uint8_t>(x+y+seed*31),static_cast<std::uint8_t>((x+3*y+seed)*37)});
    }
    return b;
}
Bytes compressed(unsigned w,unsigned h,unsigned seed,bool indexed,bool adam){
    auto bgra=pixels(w,h,seed,indexed);Bytes raw;
    auto passOf=[](unsigned x,unsigned y){if(y%2)return 6u;if(x%2)return 5u;if(y%4)return 4u;if(x%4)return 3u;if(y%8)return 2u;if(x%8)return 1u;return 0u;};
    for(unsigned p=0;p<(adam?7u:1u);++p)for(unsigned y=0;y<h;++y){
        Bytes row;unsigned i=0;
        for(unsigned x=0;x<w;++x)if(!adam||passOf(x,y)==p){
            if(indexed){
                if(i%4==0)row.push_back(0);
                row.back()|=static_cast<std::uint8_t>(((x+3*y+seed)%4)<<(6-2*(i%4)));++i;
            }else{
                auto k=(std::size_t(y)*w+x)*4;
                row.insert(row.end(),{bgra[k+2],bgra[k+1],bgra[k],bgra[k+3]});
            }
        }
        if(!row.empty()){raw.push_back(0);raw.insert(raw.end(),row.begin(),row.end());}
    }
    return cpv::deflate::encode_zlib(raw);
}
enum Fault {good,missingActl,zeroCount,wrongCount,tooMany,wrongSeq,duplicateSeq,wrongRect,wrongDispose,wrongBlend,missingData,brokenStream,lateActl,duplicateActl,wrongDefault,splitIdat,extraFrame,missingFrame};
Bytes fixture(bool poster,bool indexed,bool adam,Fault fault=good){
    Bytes b{137,80,78,71,13,10,26,10},hdr;
    put32(hdr,7);put32(hdr,5);hdr.insert(hdr.end(),{static_cast<std::uint8_t>(indexed?2:8),static_cast<std::uint8_t>(indexed?3:6),0,0,static_cast<std::uint8_t>(adam)});chunk(b,"IHDR",hdr);
    if(indexed){
        Bytes pal;for(unsigned v=0;v<4;++v)pal.insert(pal.end(),{static_cast<std::uint8_t>(v*70),static_cast<std::uint8_t>(255-v*20),static_cast<std::uint8_t>(v*50)});
        chunk(b,"PLTE",pal);chunk(b,"tRNS",Bytes{73});
    }
    Bytes ctl;put32(ctl,fault==zeroCount?0:fault==wrongCount?3:fault==tooMany?4097:2);put32(ctl,3);
    if(fault!=missingActl&&fault!=lateActl)chunk(b,"acTL",ctl);
    if(fault==duplicateActl)chunk(b,"acTL",ctl);
    unsigned seq=0;
    auto fctl=[&](unsigned w,unsigned h,unsigned x,unsigned y,unsigned delay,unsigned den,unsigned dispose,unsigned blend){
        Bytes f;put32(f,seq++);put32(f,w);put32(f,h);put32(f,x);put32(f,y);put16(f,delay);put16(f,den);
        f.push_back(static_cast<std::uint8_t>(dispose));f.push_back(static_cast<std::uint8_t>(blend));chunk(b,"fcTL",f);
    };
    auto fd=[&](View bytes){
        Bytes f;put32(f,fault==wrongSeq?seq+1:fault==duplicateSeq?seq-1:seq);++seq;
        f.insert(f.end(),bytes.begin(),bytes.end());chunk(b,"fdAT",f);
    };
    auto id=compressed(7,5,1,indexed,adam);
    if(!poster)fctl(fault==wrongDefault?6:7,5,0,0,3,0,2,0);
    chunk(b,"IDAT",View(id).first(id.size()/2));
    if(fault==splitIdat)chunk(b,"tEXt",Bytes{'a',0,'b'});
    chunk(b,"IDAT",View(id).subspan(id.size()/2));
    if(fault==lateActl)chunk(b,"acTL",ctl);
    if(poster){
        fctl(3,2,2,1,3,0,2,1);auto z=compressed(3,2,2,indexed,adam);fd(z);
    }
    if(fault!=missingFrame){
        fctl(2,3,fault==wrongRect?6:4,2,7,30,fault==wrongDispose?3:2,fault==wrongBlend?2:1);
        auto z=compressed(2,3,3,indexed,adam);
        if(fault==brokenStream)z.back()^=1;
        if(fault!=missingData){fd(View(z).first(z.size()/2));fd(View(z).subspan(z.size()/2));}
    }
    if(fault==extraFrame){fctl(1,1,0,0,1,1,0,0);fd(compressed(1,1,0,indexed,adam));}
    chunk(b,"IEND",{});return b;
}
void reject(View b){try{(void)cpv::decode_apng(b);}catch(const std::runtime_error&){return;}throw std::runtime_error("invalid APNG accepted");}
int main(int argc,char** argv){try{
    require(argc<=2,"usage: apng_tests [export-directory]");
    if(argc==2)std::filesystem::create_directories(argv[1]);
    unsigned passed=0,rejected=0;
    for(bool poster:{false,true})for(bool indexed:{false,true})for(bool adam:{false,true}){
        auto b=fixture(poster,indexed,adam);auto a=cpv::decode_apng(b);
        require(a.width==7&&a.height==5&&a.plays==3&&a.default_is_frame==!poster&&a.frames.size()==2,"APNG metadata");
        require(poster?a.poster.pixels==pixels(7,5,1,indexed):a.poster.pixels.empty(),"APNG default image");
        auto& f=a.frames[0];auto& g=a.frames[1];
        require(f.image.width==(poster?3:7)&&f.image.height==(poster?2:5)&&f.x==(poster?2:0)&&f.y==(poster?1:0)&&f.image.pixels==pixels(poster?3:7,poster?2:5,poster?2:1,indexed),"APNG frame 0");
        require(g.image.width==2&&g.image.height==3&&g.x==4&&g.y==2&&g.image.pixels==pixels(2,3,3,indexed),"APNG frame 1");
        require(f.delay_num==3&&f.delay_den==100&&f.dispose==cpv::ApngDispose::background&&f.blend==(poster?cpv::ApngBlend::over:cpv::ApngBlend::source),"APNG first control");
        require(g.delay_num==7&&g.delay_den==30&&g.dispose==cpv::ApngDispose::previous&&g.blend==cpv::ApngBlend::over,"APNG second control");
        for(std::size_t n=0;n<b.size();++n){reject(View(b).first(n));++rejected;}
        try{(void)cpv::decode_png(b);throw std::logic_error("static decoder accepted APNG");}catch(const std::runtime_error&){}
        if(argc==2){
            auto name="poster"+std::to_string(poster)+"-indexed"+std::to_string(indexed)+"-adam"+std::to_string(adam)+".png";
            std::ofstream out(std::filesystem::path(argv[1])/name,std::ios::binary);out.write(reinterpret_cast<const char*>(b.data()),static_cast<std::streamsize>(b.size()));require(bool(out),"export");
        }
        ++passed;
    }
    for(auto f:{missingActl,zeroCount,wrongCount,tooMany,wrongSeq,duplicateSeq,wrongRect,wrongDispose,wrongBlend,missingData,brokenStream,lateActl,duplicateActl,wrongDefault,splitIdat,extraFrame,missingFrame}){reject(fixture(false,false,false,f));++rejected;}
    auto bad=fixture(false,false,false);bad[29]^=1;reject(bad);++rejected;
    bad=fixture(false,false,false);bad.push_back(0);reject(bad);++rejected;
    std::cout<<"Native APNG rectangle decode: "<<passed<<"/8 exact PASS; "<<rejected<<" invalid/truncated rejected\n";
    require(passed==8,"APNG fixture count");return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
