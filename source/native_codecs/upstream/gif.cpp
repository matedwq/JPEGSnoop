#include "gif.hpp"
#include "asset_pack.hpp"
#include <algorithm>
#include <stdexcept>
#include <string_view>
#include <utility>
namespace cpv {
namespace {
using pack::Bytes;using pack::View;
using Pixel=std::array<std::uint8_t,4>;
constexpr std::size_t retainedLimit=128u*1024u*1024u;
[[noreturn]] void bad(){throw std::runtime_error("invalid or unsupported GIF");}
struct Cursor{
    View b;std::size_t p{};
    unsigned byte(){if(p==b.size())bad();return b[p++];}
    unsigned word(){auto lo=byte();return lo|(byte()<<8);}
    View take(std::size_t n){if(n>b.size()-p)bad();auto v=b.subspan(p,n);p+=n;return v;}
    bool done()const{return p==b.size();}
};
Bytes subblocks(Cursor& c){
    Bytes out;
    for(;;){auto n=c.byte();if(!n)return out;auto v=c.take(n);
        if(n>pack::limit-out.size())bad();out.insert(out.end(),v.begin(),v.end());}
}
void skipblocks(Cursor& c){for(;;){auto n=c.byte();if(!n)return;(void)c.take(n);}}
std::vector<Pixel> table(Cursor& c,unsigned packed){
    std::vector<Pixel> p(2u<<(packed&7));
    for(auto& v:p){auto r=c.byte(),g=c.byte(),b=c.byte();v={static_cast<std::uint8_t>(b),static_cast<std::uint8_t>(g),static_cast<std::uint8_t>(r),255};}
    return p;
}
}
Bytes decode_gif_lzw(View bytes,unsigned minimum,std::size_t expected){
    if(minimum<2||minimum>8||!expected||expected>pack::limit/4||bytes.size()>pack::limit)bad();
    const unsigned clear=1u<<minimum,eoi=clear+1;
    unsigned next=eoi+1,width=minimum+1,old=4096,first=0;
    std::array<std::uint16_t,4096> prefix{};
    std::array<std::uint8_t,4096> suffix{},stack{};
    Bytes out;out.reserve(expected);
    std::size_t pos=0;unsigned bits=0;std::uint32_t acc=0;
    auto code=[&]{
        while(bits<width){if(pos==bytes.size())bad();acc|=std::uint32_t(bytes[pos++])<<bits;bits+=8;}
        auto v=acc&((1u<<width)-1);acc>>=width;bits-=width;return v;
    };
    if(code()!=clear)bad();
    for(;;){
        const unsigned in=code();
        if(in==clear){next=eoi+1;width=minimum+1;old=4096;continue;}
        if(in==eoi){
            if(out.size()!=expected)bad();
            // The bit reader refills one byte at a time. Only the unused
            // high bits of the byte containing EOI can be padding.
            if(pos!=bytes.size())throw GifDataAfterEnd{};
            return out;
        }
        if(in>next||in>=4096||(old==4096&&in>=clear))bad();
        unsigned n=0,k=in;
        if(k==next){if(old==4096||next==4096)bad();stack[n++]=static_cast<std::uint8_t>(first);k=old;}
        while(k>=clear){
            if(k<=eoi||k>=next||n>=stack.size())bad();
            stack[n++]=suffix[k];k=prefix[k];
        }
        if(n>=stack.size())bad();
        first=k;stack[n++]=static_cast<std::uint8_t>(k);
        if(n>expected-out.size())bad();
        while(n)out.push_back(stack[--n]);
        if(old!=4096&&next<4096){
            prefix[next]=static_cast<std::uint16_t>(old);
            suffix[next]=static_cast<std::uint8_t>(first);
            ++next;if(next==(1u<<width)&&width<12)++width;
        }
        old=in;
    }
}
static Gif read_gif(View bytes,GifFrameSink* sink){
    if(bytes.size()<13||bytes.size()>pack::limit)bad();
    Cursor c{bytes};auto sig=c.take(6);
    const std::string_view version(reinterpret_cast<const char*>(sig.data()),sig.size());
    if(version!="GIF87a"&&version!="GIF89a")bad();
    Gif g;g.width=c.word();g.height=c.word();
    if(!g.width||!g.height||std::uint64_t(g.width)*g.height>pack::limit/4)bad();
    auto packed=c.byte(),bg=c.byte();(void)c.byte(); // pixel aspect ratio not applied
    std::vector<Pixel> global;
    if(packed&128){global=table(c,packed);if(bg>=global.size())bad();g.background=global[bg];}
    GifFrame control;bool pending=false;
    std::size_t retained=0,frameCount=0;
    while(!c.done()){
        auto tag=c.byte();
        if(tag==0x3b){
            if(!c.done()||pending||!frameCount)bad();
            return g;
        }
        if(tag==0x21){
            auto label=c.byte();
            if(label==0xf9){
                if(pending||c.byte()!=4)bad();
                auto flags=c.byte(),disposal=(flags>>2)&7;
                if((flags&0xe0)||disposal>3)bad();
                control={};control.dispose=static_cast<GifDispose>(disposal);
                control.user_input=(flags&2)!=0;control.delay_cs=static_cast<std::uint16_t>(c.word());
                auto t=c.byte();if(flags&1)control.transparent_index=static_cast<std::uint8_t>(t);
                if(c.byte()!=0)bad();pending=true;
            }else if(label==0xff){
                if(c.byte()!=11)bad();
                auto id=c.take(11);
                auto name=std::string_view(reinterpret_cast<const char*>(id.data()),id.size());
                if(name=="NETSCAPE2.0"||name=="ANIMEXTS1.0"){
                    if(g.loop_count||c.byte()!=3||c.byte()!=1)bad();
                    g.loop_count=static_cast<std::uint16_t>(c.word());
                    if(c.byte()!=0)bad();
                }else skipblocks(c);
            }else if(label==0x01){
                // Plain Text is a graphic rendering block, not metadata.
                // Reject until text rendering and GCE semantics are supported.
                bad();
            }else skipblocks(c);
            continue;
        }
        if(tag!=0x2c||frameCount>=4096)bad();
        GifFrame f=control;control={};pending=false;
        f.x=c.word();f.y=c.word();auto w=c.word(),h=c.word();
        if(!w||!h||f.x>g.width||f.y>g.height||w>g.width-f.x||h>g.height-f.y)bad();
        const auto count=std::size_t(w)*h;
        if(count>(retainedLimit-retained)/4)bad();
        auto flags=c.byte();if(flags&0x18)bad();
        std::vector<Pixel> local;if(flags&128)local=table(c,flags);
        const auto& palette=local.empty()?global:local;
        if(palette.empty()||(f.transparent_index&&*f.transparent_index>=palette.size()))bad();
        auto min=c.byte();auto compressed=subblocks(c);
        auto indices=decode_gif_lzw(compressed,min,count);
        f.image={w,h,Bytes(count*4)};std::size_t i=0;
        auto row=[&](unsigned y){
            for(unsigned x=0;x<w;++x){
                auto index=indices[i++];if(index>=palette.size())bad();
                auto pixel=palette[index];if(f.transparent_index&&index==*f.transparent_index)pixel[3]=0;
                std::copy(pixel.begin(),pixel.end(),f.image.pixels.data()+(std::size_t(y)*w+x)*4);
            }
        };
        if(flags&64){
            constexpr unsigned start[]={0,4,2,1},step[]={8,8,4,2};
            for(unsigned pass=0;pass<4;++pass)for(unsigned y=start[pass];y<h;y+=step[pass])row(y);
        }else for(unsigned y=0;y<h;++y)row(y);
        if(i!=count)bad();
        retained+=f.image.pixels.size();g.frames.push_back(std::move(f));
        ++frameCount;
        if(sink){
            sink->on_frame(g);
            g.frames.clear();
        }
    }
    bad();
}
Gif decode_gif(View bytes){return read_gif(bytes,nullptr);}
void visit_gif(View bytes,GifFrameSink& sink){(void)read_gif(bytes,&sink);}
}
