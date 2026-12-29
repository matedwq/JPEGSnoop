#include "apng.hpp"
#include "png.hpp"
#include "asset_pack.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
using pack::Bytes;using pack::View;
constexpr std::array<std::uint8_t,8> sig{137,80,78,71,13,10,26,10};
constexpr std::size_t retainedLimit=128u*1024u*1024u;
[[noreturn]] void bad(){throw std::runtime_error("invalid or unsupported APNG");}
std::uint32_t be32(View b,std::size_t p){
    if(p>b.size()||b.size()-p<4)bad();
    return (std::uint32_t(b[p])<<24)|(std::uint32_t(b[p+1])<<16)|(std::uint32_t(b[p+2])<<8)|b[p+3];
}
std::uint16_t be16(View b,std::size_t p){
    if(p>b.size()||b.size()-p<2)bad();
    return static_cast<std::uint16_t>((unsigned(b[p])<<8)|b[p+1]);
}
void put32(Bytes& b,std::uint32_t v){for(int i=24;i>=0;i-=8)b.push_back(static_cast<std::uint8_t>(v>>i));}
void set32(Bytes& b,std::size_t p,std::uint32_t v){for(unsigned i=0;i<4;++i)b[p+i]=static_cast<std::uint8_t>(v>>(24-8*i));}
std::uint32_t crc(View b){
    std::uint32_t c=0xffffffffu;
    for(auto v:b){c^=v;for(unsigned i=0;i<8;++i)c=(c>>1)^((c&1)?0xedb88320u:0);}
    return c^0xffffffffu;
}
constexpr std::uint32_t IHDR=0x49484452,PLTE=0x504c5445,TRNS=0x74524e53,IDAT=0x49444154,IEND=0x49454e44;
constexpr std::uint32_t ACTL=0x6163544c,FCTL=0x6663544c,FDAT=0x66644154;
void chunk(Bytes& b,std::uint32_t tag,View data){
    if(b.size()>pack::limit-12||data.size()>pack::limit-b.size()-12)bad();
    put32(b,static_cast<std::uint32_t>(data.size()));auto start=b.size();
    put32(b,tag);b.insert(b.end(),data.begin(),data.end());put32(b,crc(View(b).subspan(start)));
}
}
bool has_apng_control(View b) noexcept{
    if(b.size()<sig.size()||!std::equal(sig.begin(),sig.end(),b.begin()))return false;
    for(std::size_t p=8;p<=b.size()&&b.size()-p>=12;){
        auto n=be32(b,p),t=be32(b,p+4);
        if(t==ACTL||t==FCTL||t==FDAT)return true;
        if(n>b.size()-p-12||t==IEND)return false;
        p+=std::size_t(n)+12;
    }
    return false;
}
namespace {
Apng read_apng(View b,ApngFrameSink* sink){
    if(b.size()<sig.size()||b.size()>pack::limit||!std::equal(sig.begin(),sig.end(),b.begin()))bad();
    Apng result;
    Bytes header,palette,transparency,defaultData,frameData;
    bool havePalette=false,haveTransparency=false,haveActl=false,haveIdat=false,idatClosed=false,ended=false;
    bool defaultDecoded=false,active=false,frameUsesIdat=false;
    std::uint32_t declared=0,delivered=0;std::uint64_t nextSequence=0;
    std::size_t retained=0;
    ApngFrame frame;
    auto append=[](Bytes& out,View data){
        if(data.size()>pack::limit-out.size())bad();
        out.insert(out.end(),data.begin(),data.end());
    };
    // Reuse the already qualified static PNG path rather than implement a
    // second inflate/filter/color/Adam7 decoder. Only a frame-sized synthetic
    // PNG is assembled in memory; nothing is written to the source.
    auto decode=[&](std::uint32_t w,std::uint32_t h,Bytes& compressed){
        if(!w||!h||compressed.empty())bad();
        const auto count=std::uint64_t(w)*h;
        if(count>pack::limit/4||count>(retainedLimit-retained)/4)bad();
        Bytes png(sig.begin(),sig.end()),ihdr=header;
        set32(ihdr,0,w);set32(ihdr,4,h);
        chunk(png,IHDR,ihdr);
        if(havePalette)chunk(png,PLTE,palette);
        if(haveTransparency)chunk(png,TRNS,transparency);
        chunk(png,IDAT,compressed);chunk(png,IEND,{});
        Bytes().swap(compressed);
        auto im=decode_png(png);
        retained+=im.pixels.size();return im;
    };
    auto deliver=[&]{
        if(delivered>=declared)bad();
        if(sink)sink->on_frame(result,frame);
        else result.frames.push_back(std::move(frame));
        frame={};++delivered;active=false;
    };
    auto finishDefault=[&]{
        if(defaultDecoded)return;
        if(!haveIdat)bad();
        if(result.default_is_frame){
            if(!active||!frameUsesIdat)bad();
            frame.image=decode(result.width,result.height,defaultData);
            deliver();
        }else{
            auto poster=decode(result.width,result.height,defaultData);
            if(sink)sink->on_poster(result,poster);
            else result.poster=std::move(poster);
        }
        defaultDecoded=true;
    };
    auto finishFrame=[&]{
        if(!active)return;
        if(frameUsesIdat){finishDefault();return;}
        if(delivered>=declared)bad();
        const auto w=frame.image.width,h=frame.image.height;
        frame.image=decode(w,h,frameData);
        deliver();
    };
    auto sequence=[&](View payload){
        if(payload.size()<4||nextSequence>0xffffffffull||be32(payload,0)!=nextSequence)bad();
        ++nextSequence;
    };
    for(std::size_t p=8;p<b.size();){
        if(b.size()-p<12)bad();
        const std::size_t n=be32(b,p);
        if(n>0x7fffffffu||n>b.size()-p-12)bad();
        auto t=be32(b,p+4);auto data=b.subspan(p+8,n);
        if(crc(b.subspan(p+4,n+4))!=be32(b,p+8+n))bad();
        for(unsigned i=0;i<4;++i){auto c=b[p+4+i];if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')))bad();}
        if(b[p+6]&32)bad();
        if(header.empty()&&t!=IHDR)bad();
        if(haveIdat&&t!=IDAT)idatClosed=true;
        switch(t){
        case IHDR:
            if(!header.empty()||n!=13)bad();
            result.width=be32(data,0);result.height=be32(data,4);
            if(!result.width||!result.height||std::uint64_t(result.width)*result.height>pack::limit/4)bad();
            header.assign(data.begin(),data.end());break;
        case PLTE:
            if(havePalette||haveIdat||haveTransparency||!n||n>768||n%3)bad();
            havePalette=true;palette.assign(data.begin(),data.end());break;
        case TRNS:
            if(haveTransparency||haveIdat||!n||n>256)bad();
            haveTransparency=true;transparency.assign(data.begin(),data.end());break;
        case ACTL:
            if(haveActl||haveIdat||n!=8)bad();
            declared=be32(data,0);result.plays=be32(data,4);
            if(!declared||declared>4096||result.plays>0x7fffffffu)bad();
            haveActl=true;
            if(!sink)result.frames.reserve(declared);
            break;
        case FCTL:{
            // Both acTL and a default-image fcTL must precede IDAT.
            // PNG permits either relative order before that first IDAT.
            if(n!=26||(!haveActl&&(haveIdat||active)))bad();
            sequence(data);
            if(haveIdat)finishDefault();
            finishFrame();
            if(haveActl&&delivered>=declared)bad();
            auto w=be32(data,4),h=be32(data,8),x=be32(data,12),y=be32(data,16);
            if(!w||!h||x>result.width||y>result.height||w>result.width-x||h>result.height-y||data[24]>2||data[25]>1)bad();
            if(!haveIdat){
                if(result.default_is_frame||x||y||w!=result.width||h!=result.height)bad();
                result.default_is_frame=true;
            }
            frame={};frame.image.width=w;frame.image.height=h;frame.x=x;frame.y=y;
            frame.delay_num=be16(data,20);frame.delay_den=be16(data,22);
            if(!frame.delay_den)frame.delay_den=100;
            frame.dispose=static_cast<ApngDispose>(data[24]);frame.blend=static_cast<ApngBlend>(data[25]);
            // First-frame PREVIOUS is interpreted as BACKGROUND by APNG.
            if(!delivered&&frame.dispose==ApngDispose::previous)frame.dispose=ApngDispose::background;
            active=true;frameUsesIdat=!haveIdat;break;
        }
        case IDAT:
            if(!haveActl||idatClosed||defaultDecoded)bad();
            append(defaultData,data);haveIdat=true;break;
        case FDAT:
            if(!haveActl||!haveIdat||!active||frameUsesIdat||n<4)bad();
            sequence(data);append(frameData,data.subspan(4));break;
        case IEND:
            if(n||!haveActl||!haveIdat||p+12!=b.size())bad();
            finishDefault();finishFrame();
            if(delivered!=declared)bad();
            ended=true;break;
        default:if(!(b[p+4]&32))bad();break;
        }
        if(ended)break;
        p+=n+12;
    }
    if(!ended)bad();
    return result;
}
}
Apng decode_apng(View b){return read_apng(b,nullptr);}
void visit_apng(View b,ApngFrameSink& sink){(void)read_apng(b,&sink);}
}
