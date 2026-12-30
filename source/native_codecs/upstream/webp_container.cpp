#include "webp_container.hpp"
#include <stdexcept>
#include <cstring>
namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
constexpr std::size_t limit=256u*1024u*1024u;
constexpr unsigned max_chunks=65536,max_frames=4096;
[[noreturn]] void fail(const char* msg){throw WebpDataError(msg);}
bool tag(Bytes b,std::size_t p,const char* name){return p<=b.size()&&b.size()-p>=4&&std::memcmp(b.data()+p,name,4)==0;}
std::uint32_t le(Bytes b,std::size_t p,unsigned n){
    if(p>b.size()||n>b.size()-p||n>4)fail("WebP integer bounds");
    std::uint32_t v=0;for(unsigned i=0;i<n;++i)v|=std::uint32_t(b[p+i])<<(8*i);return v;
}
void canvas(std::uint32_t w,std::uint32_t h){
    if(!w||!h)fail("WebP empty canvas");
    if(std::uint64_t(w)*h>limit/4)throw WebpLimitError("WebP canvas budget");
}
struct Chunk{std::size_t header;WebpRange payload;};
struct Parser {
    Bytes b;unsigned chunks=0;
    Chunk next(std::size_t& p,std::size_t end){
        if(++chunks>max_chunks)throw WebpLimitError("WebP chunk limit");
        if(p>end||end-p<8)fail("WebP chunk header");
        const auto start=p;const auto n=std::size_t(le(b,p+4,4));p+=8;
        if(n>end-p)fail("WebP chunk bounds");
        const Chunk c{start,{p,n}};p+=n;
        if(n&1){if(p>=end||b[p]!=0)fail("WebP padding");++p;}
        return c;
    }
    bool is(Chunk c,const char* name){return tag(b,c.header,name);}
    Bytes data(Chunk c){return b.subspan(c.payload.offset,c.payload.size);}
    bool known(Chunk c){
        return is(c,"VP8X")||is(c,"VP8 ")||is(c,"VP8L")||is(c,"ALPH")||
               is(c,"ANIM")||is(c,"ANMF")||is(c,"ICCP")||is(c,"EXIF")||is(c,"XMP ");
    }
    void image(WebpFrame& f,Chunk c){
        if(f.image.size)fail("WebP duplicate image");
        const auto d=data(c);std::uint32_t w=0,h=0;
        if(is(c,"VP8L")){
            if(d.size()<6||d[0]!=0x2f)fail("WebP VP8L header");
            const auto bits=le(d,1,4);
            if(bits>>29)throw WebpProfileError("WebP VP8L version");
            w=(bits&0x3fff)+1;h=((bits>>14)&0x3fff)+1;
            f.alpha_hint=((bits>>28)&1)!=0;f.codec=WebpCodec::vp8l;
            if(f.alpha)fail("WebP ALPH with VP8L");
        }else{
            if(d.size()<11)fail("WebP VP8 header");
            const auto bits=le(d,0,3);
            if((bits&1)||((bits>>1)&7)>3||!(bits&16)||
               d[3]!=0x9d||d[4]!=1||d[5]!=0x2a||
               (bits>>5)==0||(bits>>5)>d.size()-10)fail("WebP VP8 keyframe");
            w=le(d,6,2)&0x3fff;h=le(d,8,2)&0x3fff;
            f.codec=WebpCodec::vp8;f.alpha_hint=f.alpha.has_value();
        }
        canvas(w,h);
        if(f.width&&(f.width!=w||f.height!=h))fail("WebP frame size mismatch");
        f.width=w;f.height=h;f.image=c.payload;
        if(f.alpha){
            const auto a=b.subspan(f.alpha->offset,f.alpha->size);
            if((a[0]&3)==0&&a.size()-1!=std::uint64_t(w)*h)fail("WebP raw alpha size");
        }
    }
    void alpha(WebpFrame& f,Chunk c){
        const auto d=data(c);
        if(f.alpha||f.image.size||d.size()<2||(d[0]&3)>1||((d[0]>>4)&3)>1||(d[0]&0xc0))fail("WebP ALPH header/order");
        f.alpha=c.payload;
    }
    WebpFrame frame(Chunk c,const WebpContainer& out){
        const auto d=data(c);if(d.size()<16)fail("WebP ANMF header");
        WebpFrame f;
        f.x=2*le(d,0,3);f.y=2*le(d,3,3);f.width=le(d,6,3)+1;f.height=le(d,9,3)+1;
        f.duration_ms=le(d,12,3);
        if(d[15]&0xfc)fail("WebP ANMF reserved bits");
        f.dispose_background=(d[15]&1)!=0;f.no_blend=(d[15]&2)!=0;
        canvas(f.width,f.height);
        if(std::uint64_t(f.x)+f.width>out.width||std::uint64_t(f.y)+f.height>out.height)fail("WebP frame rectangle");
        auto p=c.payload.offset+16;const auto end=c.payload.offset+c.payload.size;
        while(p<end){
            const auto sub=next(p,end);
            if(is(sub,"ALPH"))alpha(f,sub);
            else if(is(sub,"VP8 ")||is(sub,"VP8L"))image(f,sub);
            else if(known(sub))fail("WebP unexpected frame chunk");
        }
        if(!f.image.size)fail("WebP missing frame image");
        return f;
    }
    WebpContainer run(){
        if(b.size()>limit)throw WebpLimitError("WebP byte limit");
        if(!has_webp_signature(b)||le(b,4,4)!=b.size()-8||(b.size()&1))fail("WebP RIFF size/signature");
        WebpContainer out;WebpFrame still;bool anim=false,seen_image=false;
        std::uint8_t flags=0;std::size_t p=12;
        while(p<b.size()){
            const auto c=next(p,b.size());const auto d=data(c);
            if(is(c,"VP8X")){
                if(c.header!=12||out.extended||d.size()!=10||(d[0]&0xc1)||le(d,1,3))fail("WebP VP8X header/order");
                out.extended=true;flags=d[0];out.animated=(flags&2)!=0;out.alpha_flag=(flags&16)!=0;
                out.width=le(d,4,3)+1;out.height=le(d,7,3)+1;canvas(out.width,out.height);
            }else if(is(c,"ICCP")){
                if(!out.extended||out.icc||anim||seen_image||still.alpha||d.empty())fail("WebP ICCP order");
                out.icc=c.payload;
            }else if(is(c,"EXIF")||is(c,"XMP ")){
                auto& target=is(c,"EXIF")?out.exif:out.xmp;
                // Historical RIFF repairs include a complete unextended still
                // with appended metadata. Do not confer native coverage on it.
                if(!out.extended&&seen_image&&!d.empty())throw WebpProfileError("WebP metadata without VP8X");
                if(!out.extended||target||d.empty())fail("WebP metadata");
                target=c.payload;
            }else if(is(c,"ANIM")){
                if(!out.extended||!out.animated||anim||seen_image||d.size()!=6)fail("WebP ANIM order");
                anim=true;for(unsigned i=0;i<4;++i)out.background_bgra[i]=d[i];out.loop_count=static_cast<std::uint16_t>(le(d,4,2));
            }else if(is(c,"ANMF")){
                if(!anim||!out.animated)fail("WebP ANMF order");
                if(out.frames.size()>=max_frames)throw WebpLimitError("WebP frame limit");
                out.frames.push_back(frame(c,out));seen_image=true;
            }else if(is(c,"ALPH")){
                if(!out.extended||out.animated)fail("WebP unexpected ALPH");
                alpha(still,c);
            }else if(is(c,"VP8 ")||is(c,"VP8L")){
                if(out.animated||seen_image)fail("WebP unexpected still image");
                if(!out.extended&&c.header!=12)fail("WebP simple image order");
                image(still,c);seen_image=true;
            }
            // Unknown chunks are skipped only after checked size and padding.
        }
        if(!seen_image)fail("WebP missing image");
        if(out.extended){
            if(bool(flags&32)!=out.icc.has_value()||bool(flags&8)!=out.exif.has_value()||
               bool(flags&4)!=out.xmp.has_value()||out.animated!=anim)fail("WebP VP8X feature mismatch");
        }
        if(!out.animated){
            if(out.extended&&(out.width!=still.width||out.height!=still.height))fail("WebP canvas/image mismatch");
            out.width=still.width;out.height=still.height;out.frames.push_back(still);
        }
        // VP8L alpha_is_used is advisory. Do not reject based on this hint.
        for(const auto& f:out.frames)if(f.alpha&&!out.alpha_flag)fail("WebP missing ALPH feature flag");
        return out;
    }
};
}
bool has_webp_signature(std::span<const std::uint8_t> b) noexcept{
    return b.size()>=12&&tag(b,0,"RIFF")&&tag(b,8,"WEBP");
}
WebpContainer parse_webp(std::span<const std::uint8_t> b){return Parser{b}.run();}
}
