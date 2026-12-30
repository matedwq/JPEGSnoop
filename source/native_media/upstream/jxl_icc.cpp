#include "jxl_internal.hpp"
#include <string_view>

namespace cpv::jxl {
namespace {
// ISO 18181-1, compressed ICC stream. Keep the instruction and residual
// cursors separate so neither can consume data from the next frame.
struct Input {
    Bytes bytes;
    Bytes slice(unsigned n){
        require(n<=bytes.size(),"JPEG XL truncated profile");
        auto result=bytes.first(n);bytes=bytes.subspan(n);return result;
    }
    unsigned byte(){return slice(1)[0];}
    unsigned number(){
        unsigned v=0;
        for(unsigned n=0;n<=28;n+=7){
            auto a=byte();require(n<28||a<16,"JPEG XL ICC integer");
            v|=(a&127)<<n;
            if(a<128)return v;
        }
        throw std::runtime_error("JPEG XL ICC length");
    }
};
unsigned kind(unsigned v,bool older){
    if((v|32)>='a'&&(v|32)<='z')return 0;
    if((v>='0'&&v<='9')||v=='.'||v==',')return 1;
    if(older)return v<16?2:v>240?3:4;
    if(v<16)return 2+std::min(v,2u);
    return v==255?6:v>240?5:7;
}
constexpr std::string_view tags="cprtwtptbkptrXYZgXYZbXYZkXYZrTRCgTRCbTRCkTRCchaddescchrmdmnddmddlumi";
constexpr std::string_view types="XYZ desctextmlucparacurvsf32gbd ";
}
List<uint8_t> profile(Bits& b){
    const auto count=b.wide();
    require(count>=3&&count<=4194304,"JPEG XL ICC stream size");
    List<uint8_t> packed(count);
    Model model(b,41);Stream stream(b,model);
    for(size_t i=0;i<count;++i){
        unsigned ctx=i<=128?0:1+kind(packed[i-1],false)+8*kind(packed[i-2],true);
        auto value=stream.take(ctx);
        require(value<256,"JPEG XL ICC byte");packed[i]=uint8_t(value);
    }
    stream.finish();
    Input data{packed};
    const unsigned length=data.number();
    require(length>=132&&length<=4194304,"JPEG XL ICC profile limit");
    Input commands{data.slice(data.number())};
    List<uint8_t> out;out.reserve(length);
    auto word=[&](unsigned v){for(int s=24;s>=0;s-=8)out.push_back(uint8_t(v>>s));};
    auto text=[&](std::string_view s){out.insert(out.end(),s.begin(),s.end());};
    auto copy=[&](unsigned n){auto src=data.slice(n);out.insert(out.end(),src.begin(),src.end());};
    word(length);word(0);word(0x04000000);text("mntrRGB XYZ ");
    out.resize(36);text("acsp");out.resize(68);word(0xf6d6);word(65536);word(0xd32d);out.resize(128);
    for(unsigned i=0;i<128;++i){
        if(i>=80&&i<84)out[i]=out[i-76];
        if(i==41){
            if(out[40]=='A')std::memcpy(out.data()+41,"PPL",3);
            if(out[40]=='M')std::memcpy(out.data()+41,"SFT",3);
        }
        if(i==42&&out[40]=='S'){
            if(out[41]=='G')std::memcpy(out.data()+42,"I ",2);
            if(out[41]=='U')std::memcpy(out.data()+42,"NW",2);
        }
        out[i]=uint8_t(out[i]+data.byte());
    }
    auto entries=commands.number();
    if(entries){
        require(--entries<=4096,"JPEG XL ICC directory");
        word(entries);
        unsigned offset=132+12*entries,size=0;
        while(true){
            unsigned op=commands.byte(),id=op&63;
            if(!id)break;
            require(id<=20&&out.size()+12<=length,"JPEG XL ICC tag");
            if(id==1)copy(4);
            else text(tags.substr(4*(id==2?7:id==3?3:id-4),4));
            if(op&64)offset=commands.number();
            if(op&128)size=commands.number();
            else if(id==3||id==20||(id>=5&&id<=10))size=20;
            require(offset<=length&&size<=length-offset,"JPEG XL ICC tag range");
            word(offset);word(size);
            if(id==2||id==3){
                for(char key:{'g','b'}){
                    if(id==3)offset+=size;
                    out.push_back(uint8_t(key));text(id==3?"XYZ":"TRC");word(offset);word(size);
                }
            }
            offset+=size;
        }
    }
    while(!commands.bytes.empty()){
        auto op=commands.byte();
        require(out.size()<=length,"JPEG XL ICC overflow");
        if(op==1)copy(commands.number());
        else if(op>=2&&op<=4){
            unsigned flags=op==4?commands.byte():op==3?3:1;
            unsigned width=1+(flags&3),order=(flags>>2)&3;
            unsigned stride=(flags&16)?commands.number():width;
            unsigned n=commands.number();
            require(width!=3&&order<3&&n<=length-out.size()&&stride>=width&&
                    (op!=4||stride<=out.size()/(order+1)),"JPEG XL ICC prediction");
            auto residual=data.slice(n);
            unsigned rows=(n+width-1)/width,extra=n%width;
            for(unsigned i=0;i<n;++i){
                unsigned c=i%width,base=i/width+c*rows;
                if(extra&&c>extra)base-=c-extra;
                unsigned v=0;
                if(op==4){
                    auto prev=[&](unsigned j){
                        auto pos=out.size()-c-stride*j;unsigned x=0;
                        for(unsigned k=0;k<width;++k)x=256*x+out[pos+k];
                        return x;
                    };
                    v=prev(1);
                    if(order>=1)v+=prev(1)-prev(2);
                    if(order==2)v+=prev(1)-2*prev(2)+prev(3);
                    v>>=8*(width-1-c);
                }
                out.push_back(uint8_t(v+residual[base]));
            }
        }else if(op==10){text("XYZ ");word(0);copy(12);}
        else if(op>=16&&op<24){text(types.substr(4*(op-16),4));word(0);}
        else throw std::runtime_error("JPEG XL ICC operation");
    }
    require(out.size()==length&&data.bytes.empty()&&!std::memcmp(out.data()+36,"acsp",4),"JPEG XL ICC extent");
    return out;
}
}
