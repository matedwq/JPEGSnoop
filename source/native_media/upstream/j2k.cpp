#include "j2k.hpp"
#include "heif_icc.hpp"
#include "heif_direct.hpp"
#include "heif_parallel.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <tuple>
#include <stdexcept>

namespace cpv {
namespace {
using Byte=std::uint8_t;
using View=std::span<const Byte>;
using Bytes=std::vector<Byte>;
[[noreturn]] void bad(){throw std::runtime_error("Invalid or unsupported JPEG 2000");}
struct ShortInput final:std::runtime_error {
    ShortInput():std::runtime_error("Invalid or unsupported JPEG 2000"){}
};
struct Cursor{
    View data;
    View take(std::size_t n){
        if(n>data.size())throw ShortInput{};
        auto v=data.first(n);data=data.subspan(n);return v;
    }
    unsigned byte(){return take(1)[0];}
    unsigned word(){auto a=byte();return a*256+byte();}
    unsigned big(){auto a=word();return a*65536+word();}
    Cursor box(unsigned& tag){
        auto n=big();tag=big();
        if(n==1){if(big()!=0)bad();n=big();if(n<16)bad();return {take(n-16)};}
        if(n&&n<8)bad();
        return {take(n?n-8:data.size())};
    }
};
struct Header{
    Cursor& src;
    unsigned bits=0,v=0;
    unsigned read(unsigned n=1){
        unsigned result=0;
        while(n--){
            if(!bits){bits=v==255?7:8;v=src.byte();if(bits==7&&v>=128)bad();}
            result=result*2+((v>>--bits)&1);
        }
        return result;
    }
    void align(){if(v==255&&src.byte()!=0)bad();}
    unsigned passes(){
        if(!read())return 1;
        if(!read())return 2;
        auto a=read(2);if(a<3)return 3+a;
        a=read(5);return a<31?6+a:37+read(7);
    }
};
// Tag trees persist across quality layers. A parent supplies a lower
// bound for the first inclusion layer (or the number of zero planes).
struct Tree{
    struct Node{unsigned low=0,value=256;};
    std::vector<Node> nodes;
    unsigned w,h;
    Tree(unsigned x,unsigned y):w(x),h(y){
        for(;;){
            nodes.resize(nodes.size()+x*y);
            if(x*y<=1)break;
            x=(x+1)/2;y=(y+1)/2;
        }
    }
    unsigned decode(Header& bits,unsigned index,unsigned limit){
        unsigned x=index%w,y=index/w,a=w,b=h,n=0,offset=0;
        unsigned path[20];
        for(;;){
            path[n++]=offset+y*a+x;
            if(a*b==1)break;
            offset+=a*b;a=(a+1)/2;b=(b+1)/2;x/=2;y/=2;
        }
        unsigned low=0;
        while(n){
            auto& node=nodes[path[--n]];
            node.low=std::max(node.low,low);
            while(node.low<limit&&node.low<node.value){
                if(bits.read())node.value=node.low;
                else ++node.low;
            }
            low=node.low;
        }
        return low;
    }
};
// Binary arithmetic decoder, ISO/IEC 15444-1 Annex C.
struct MQ{
    struct State{unsigned qe,mps,lps;};
    static constexpr State states[]={
#include "mq_states.inc"
    };
    unsigned state[19]{},sign[19]{},a=32768,c,count=0,last,padding=0;
    View data;
    unsigned next(){
        if(data.empty()){if(++padding>64)bad();return 255;}
        auto v=data.front();data=data.subspan(1);return v;
    }
    void load(){
        auto b=next();
        count=last==255&&b<=143?7:8;
        if(last==255&&b>143&&b!=255)bad();
        c+=b<<(16-count);last=b;
    }
    void reset(){
        std::fill_n(state,19,0u);
        std::fill_n(sign,19,0u);
        state[0]=4;state[17]=3;state[18]=46;
    }
    explicit MQ(View src):data(src){
        reset();
        last=next();c=last<<16;load();c<<=7;count-=7;
    }
    unsigned bit(unsigned context){
        auto& s=state[context];
        const auto t=states[s];
        unsigned result=sign[context];
        a-=t.qe;
        bool lps;
        if((c>>16)<t.qe){
            lps=a>=t.qe;a=t.qe;
        }else{
            c-=t.qe<<16;
            if(a>=32768)return result;
            lps=a<t.qe;
        }
        if(lps){
            result^=1;
            if(s==0||s==6||s==14)sign[context]^=1;
            s=t.lps;
        }else s=t.mps;
        do{
            if(!count)load();
            a*=2;c*=2;--count;
        }while(a<32768);
        return result;
    }
};
struct Block{
    unsigned passes=0,zero=0,lengthBits=3,bytes=0,cleanup=0;
    Bytes stream;
};
// Direct 7-bit lookup derived from ITU-T T.814 (2019), Annex C.
// Packed as length, significance, U offset, omitted bits and implicit ones.
constexpr std::uint16_t htCodes[2][8][128]={
    {
        {
            0x0013,0x0055,0x0023,0x0036,0x0043,0x8af6,0x000c,0x8def,0x0013,0x01de,0x0023,0x5fff,0x0043,0x02be,0x002d,0x15af,
            0x0013,0x001d,0x0023,0x44a6,0x0043,0x4ce6,0x000c,0xcce7,0x0013,0x2efe,0x0023,0x99ff,0x0043,0x004e,0x0065,0x139f,
            0x0013,0x0055,0x0023,0x44ae,0x0043,0x8ce6,0x000c,0x11ef,0x0013,0x4ffe,0x0023,0xcfff,0x0043,0x00ce,0x002d,0x003f,
            0x0013,0x001d,0x0023,0x1fff,0x0043,0x88d6,0x000c,0x005f,0x0013,0x8ffe,0x0023,0x4ef7,0x0043,0x88c6,0x0065,0x118f,
            0x0013,0x0055,0x0023,0x0036,0x0043,0x8af6,0x000c,0x45ef,0x0013,0x01de,0x0023,0x22f7,0x0043,0x02be,0x002d,0x22bf,
            0x0013,0x001d,0x0023,0x44a6,0x0043,0x4ce6,0x000c,0x11df,0x0013,0x2efe,0x0023,0x007f,0x0043,0x004e,0x0065,0x229f,
            0x0013,0x0055,0x0023,0x44ae,0x0043,0x8ce6,0x000c,0x006f,0x0013,0x4ffe,0x0023,0xabff,0x0043,0x00ce,0x002d,0x00b7,
            0x0013,0x001d,0x0023,0x6eff,0x0043,0x88d6,0x000c,0x2ad7,0x0013,0x8ffe,0x0023,0x0077,0x0043,0x88c6,0x0065,0x2297,
        },
        {
            0x0002,0x0065,0x0044,0x02be,0x0002,0x4ce6,0x0014,0x007f,0x0002,0x2afe,0x0024,0x002e,0x0002,0x00ce,0x000c,0x006f,
            0x0002,0x01de,0x0044,0x0036,0x0002,0x88d6,0x0014,0x11ef,0x0002,0x8af6,0x0024,0x001e,0x0002,0x88c6,0x000c,0x118f,
            0x0002,0x0065,0x0044,0x00b6,0x0002,0x88e6,0x0014,0x88ff,0x0002,0x8bfe,0x0024,0x44a6,0x0002,0x004e,0x000c,0x005f,
            0x0002,0x4efe,0x0044,0x44ae,0x0002,0x0056,0x0014,0x0077,0x0002,0x45ee,0x0024,0x2296,0x0002,0x009e,0x000c,0x003f,
            0x0002,0x0065,0x0044,0x02be,0x0002,0x4ce6,0x0014,0x1fff,0x0002,0x2afe,0x0024,0x002e,0x0002,0x00ce,0x000c,0x11df,
            0x0002,0x01de,0x0044,0x0036,0x0002,0x88d6,0x0014,0x22f7,0x0002,0x8af6,0x0024,0x001e,0x0002,0x88c6,0x000c,0x22bf,
            0x0002,0x0065,0x0044,0x00b6,0x0002,0x88e6,0x0014,0x4ef7,0x0002,0x8bfe,0x0024,0x44a6,0x0002,0x004e,0x000c,0x2ad7,
            0x0002,0x4efe,0x0044,0x44ae,0x0002,0x0056,0x0014,0x8def,0x0002,0x45ee,0x0024,0x2296,0x0002,0x009e,0x000c,0x15af,
        },
        {
            0x0002,0x002d,0x0044,0x0036,0x0002,0x88ee,0x0014,0x23ff,0x0002,0x11fe,0x0024,0x44a6,0x0002,0x00d6,0x000c,0x005f,
            0x0002,0x13be,0x0044,0x15ae,0x0002,0x0066,0x0014,0x006f,0x0002,0x02f6,0x0024,0x118e,0x0002,0x00ce,0x000c,0x003f,
            0x0002,0x002d,0x0044,0x45ae,0x0002,0x44e6,0x0014,0x0077,0x0002,0x1ffe,0x0024,0x001e,0x0002,0x0056,0x000c,0x55af,
            0x0002,0x47fe,0x0044,0x119e,0x0002,0x02de,0x0014,0x47bf,0x0002,0x4cee,0x0024,0x8fff,0x0002,0x004e,0x000c,0x2297,
            0x0002,0x002d,0x0044,0x0036,0x0002,0x88ee,0x0014,0x007f,0x0002,0x11fe,0x0024,0x44a6,0x0002,0x00d6,0x000c,0x88c7,
            0x0002,0x13be,0x0044,0x15ae,0x0002,0x0066,0x0014,0x8ce7,0x0002,0x02f6,0x0024,0x118e,0x0002,0x00ce,0x000c,0x00b7,
            0x0002,0x002d,0x0044,0x45ae,0x0002,0x44e6,0x0014,0x1def,0x0002,0x1ffe,0x0024,0x001e,0x0002,0x0056,0x000c,0x22bf,
            0x0002,0x47fe,0x0044,0x119e,0x0002,0x02de,0x0014,0x22df,0x0002,0x4cee,0x0024,0x22f7,0x0002,0x004e,0x000c,0x239f,
        },
        {
            0x0003,0x4dee,0x4ffd,0xcfff,0x000c,0x119e,0x002d,0x88c7,0x0003,0x23de,0x0045,0x0077,0x0015,0x15ae,0xaafe,0x27bf,
            0x0003,0x44e6,0x8ffd,0x44f7,0x000c,0x46be,0x0025,0x2ad7,0x0003,0x0056,0x55ad,0x99ef,0x1ffd,0x001e,0x5ffe,0x26b7,
            0x0003,0x1dee,0x4ffd,0x6eff,0x000c,0x17be,0x002d,0x1bdf,0x0003,0x88d6,0x0045,0x5def,0x0015,0x44a6,0x2ffe,0x66bf,
            0x0003,0x0066,0x8ffd,0x2ef7,0x000c,0x45ae,0x0025,0x11cf,0x0003,0x004e,0x55ad,0x8ce7,0x1ffd,0x118e,0x8cf6,0x0037,
            0x0003,0x4dee,0x4ffd,0x3fff,0x000c,0x119e,0x002d,0x11df,0x0003,0x23de,0x0045,0x8def,0x0015,0x15ae,0xaafe,0x2297,
            0x0003,0x44e6,0x8ffd,0x007f,0x000c,0x46be,0x0025,0x89cf,0x0003,0x0056,0x55ad,0x006f,0x1ffd,0x001e,0x5ffe,0x44b7,
            0x0003,0x1dee,0x4ffd,0x9bff,0x000c,0x17be,0x002d,0x005f,0x0003,0x88d6,0x0045,0xcdef,0x0015,0x44a6,0x2ffe,0x003f,
            0x0003,0x0066,0x8ffd,0x4ef7,0x000c,0x45ae,0x0025,0x37bf,0x0003,0x004e,0x55ad,0x8bdf,0x1ffd,0x118e,0x8cf6,0x239f,
        },
        {
            0x0002,0x0055,0x0044,0x04be,0x0002,0x01ee,0x0014,0x11ef,0x0002,0x27fe,0x0024,0x002e,0x0002,0x8ad6,0x000c,0x2bdf,
            0x0002,0x004e,0x0044,0x0036,0x0002,0x0066,0x0014,0x0077,0x0002,0x8cf6,0x0024,0x2296,0x0002,0x88c6,0x000c,0x003f,
            0x0002,0x0055,0x0044,0x00b6,0x0002,0x88e6,0x0014,0x007f,0x0002,0x19fe,0x0024,0x001e,0x0002,0x2ad6,0x000c,0xaad7,
            0x0002,0x8bfe,0x0044,0x00ae,0x0002,0x00de,0x0014,0x4ce7,0x0002,0x44f6,0x0024,0x4fff,0x0002,0x229e,0x000c,0x118f,
            0x0002,0x0055,0x0044,0x04be,0x0002,0x01ee,0x0014,0x99ff,0x0002,0x27fe,0x0024,0x002e,0x0002,0x8ad6,0x000c,0x005f,
            0x0002,0x004e,0x0044,0x0036,0x0002,0x0066,0x0014,0x006f,0x0002,0x8cf6,0x0024,0x2296,0x0002,0x88c6,0x000c,0x44a7,
            0x0002,0x0055,0x0044,0x00b6,0x0002,0x88e6,0x0014,0x2ef7,0x0002,0x19fe,0x0024,0x001e,0x0002,0x2ad6,0x000c,0x44bf,
            0x0002,0x8bfe,0x0044,0x00ae,0x0002,0x00de,0x0014,0x00cf,0x0002,0x44f6,0x0024,0x67ff,0x0002,0x229e,0x000c,0x139f,
        },
        {
            0x0003,0x0066,0x0045,0x9dff,0x2ffd,0x46be,0x1ffe,0x99df,0x0003,0x2ad6,0x0015,0x66f7,0x4ffd,0x002e,0x2ef6,0x37bf,
            0x0003,0x89de,0x0025,0x007f,0x8ffd,0x0036,0x67fe,0x88cf,0x0003,0x88c6,0x000d,0x5def,0x0055,0x2296,0x89ee,0x44a7,
            0x0003,0x2bde,0x0045,0xcfff,0x2ffd,0x22b6,0x004e,0x005f,0x0003,0xaad6,0x0015,0x1def,0x4ffd,0x001e,0x4dee,0x46b7,
            0x0003,0x8ad6,0x0025,0xaef7,0x8ffd,0x44ae,0x8ef6,0x17bf,0x0003,0x239e,0x000d,0x4ce7,0x0055,0xafff,0x88e6,0x139f,
            0x0003,0x0066,0x0045,0x77ff,0x2ffd,0x46be,0x1ffe,0x3bdf,0x0003,0x2ad6,0x0015,0x0077,0x4ffd,0x002e,0x2ef6,0x003f,
            0x0003,0x89de,0x0025,0x4ef7,0x8ffd,0x0036,0x67fe,0x66bf,0x0003,0x88c6,0x000d,0x006f,0x0055,0x2296,0x89ee,0x339f,
            0x0003,0x2bde,0x0045,0x57ff,0x2ffd,0x22b6,0x004e,0x19cf,0x0003,0xaad6,0x0015,0x99ef,0x4ffd,0x001e,0x4dee,0x15af,
            0x0003,0x8ad6,0x0025,0xcef7,0x8ffd,0x44ae,0x8ef6,0x27bf,0x0003,0x239e,0x000d,0x1bdf,0x0055,0x3fff,0x88e6,0x118f,
        },
        {
            0x0003,0x45ee,0x2ffd,0x118e,0x000c,0x46be,0x8ffe,0xcce7,0x0003,0x19de,0x0025,0x22f7,0x0015,0x2296,0x3ffe,0x88c7,
            0x0003,0x0066,0x0045,0x007f,0x000c,0x11ae,0xcffe,0x8ad7,0x0003,0x0056,0x001d,0x8cef,0x1ffd,0x139e,0x66fe,0x46b7,
            0x0003,0x8ce6,0x2ffd,0x5fff,0x000c,0x0036,0x4ffe,0xabdf,0x0003,0x22d6,0x0025,0x0077,0x0015,0x239e,0xaefe,0x37bf,
            0x0003,0x2bde,0x0045,0x55ef,0x000c,0x002e,0x17be,0x11cf,0x0003,0x004e,0x001d,0x4ce7,0x1ffd,0x339e,0x8ef6,0x44a7,
            0x0003,0x45ee,0x2ffd,0x118e,0x000c,0x46be,0x8ffe,0x99df,0x0003,0x19de,0x0025,0x2ef7,0x0015,0x2296,0x3ffe,0x66bf,
            0x0003,0x0066,0x0045,0x4ef7,0x000c,0x11ae,0xcffe,0x89cf,0x0003,0x0056,0x001d,0x006f,0x1ffd,0x139e,0x66fe,0x22b7,
            0x0003,0x8ce6,0x2ffd,0x9bff,0x000c,0x0036,0x4ffe,0x005f,0x0003,0x22d6,0x0025,0x1def,0x0015,0x239e,0xaefe,0x003f,
            0x0003,0x2bde,0x0045,0xcef7,0x000c,0x002e,0x17be,0x27bf,0x0003,0x004e,0x001d,0x8bdf,0x1ffd,0x339e,0x8ef6,0x45af,
        },
        {
            0x1ffc,0x1dee,0xaffd,0x006f,0x8ffc,0x000e,0xfffd,0x47bf,0x4ffc,0x17be,0x3ffd,0x3bdf,0x2ffc,0xaef7,0x8ef6,0x44a7,
            0x1ffc,0x22d6,0x0005,0x8bdf,0x8ffc,0x007f,0xcffe,0x003f,0x4ffc,0x11ae,0x5ffd,0x57bf,0x2ffc,0x8def,0x2ef6,0x339f,
            0x1ffc,0x2bde,0xaffd,0x88e7,0x8ffc,0xbfff,0xfffd,0x37bf,0x4ffc,0x00b6,0x3ffd,0x005f,0x2ffc,0x66f7,0x9ffe,0x139f,
            0x1ffc,0x00ce,0x0005,0xabdf,0x8ffc,0xdfff,0x6ffe,0x0037,0x4ffc,0x0016,0x5ffd,0x88c7,0x2ffc,0xcdef,0x4dee,0x2297,
            0x1ffc,0x1dee,0xaffd,0x4ce7,0x8ffc,0x000e,0xfffd,0x27bf,0x4ffc,0x17be,0x3ffd,0x99df,0x2ffc,0xcef7,0x8ef6,0x0027,
            0x1ffc,0x22d6,0x0005,0x0057,0x8ffc,0x7fff,0xcffe,0x002f,0x4ffc,0x11ae,0x5ffd,0x004f,0x2ffc,0x5def,0x2ef6,0x001f,
            0x1ffc,0x2bde,0xaffd,0x0067,0x8ffc,0xefff,0xfffd,0x66bf,0x4ffc,0x00b6,0x3ffd,0x8ad7,0x2ffc,0x0077,0x9ffe,0x239f,
            0x1ffc,0x00ce,0x0005,0x1bdf,0x8ffc,0x4ef7,0x6ffe,0x45af,0x4ffc,0x0016,0x5ffd,0x0047,0x2ffc,0x99ef,0x4dee,0x118f,
        },
    },
    {
        {
            0x000b,0x0035,0x0023,0x00ee,0x0043,0x88c5,0x0013,0x44a6,0x000b,0x0055,0x0023,0x88d6,0x0043,0x001d,0x0013,0x006f,
            0x000b,0x0065,0x0023,0x00ce,0x0043,0x002d,0x0013,0x2296,0x000b,0x004d,0x0023,0x00be,0x0043,0x01fe,0x0013,0x003f,
            0x000b,0x0035,0x0023,0x88e6,0x0043,0x88c5,0x0013,0x118e,0x000b,0x0055,0x0023,0x00ae,0x0043,0x001d,0x0013,0x0077,
            0x000b,0x0065,0x0023,0x00de,0x0043,0x002d,0x0013,0x11ff,0x000b,0x004d,0x0023,0x009e,0x0043,0x04f6,0x0013,0x2ad7,
            0x000b,0x0035,0x0023,0x00ee,0x0043,0x88c5,0x0013,0x44a6,0x000b,0x0055,0x0023,0x88d6,0x0043,0x001d,0x0013,0x44f7,
            0x000b,0x0065,0x0023,0x00ce,0x0043,0x002d,0x0013,0x2296,0x000b,0x004d,0x0023,0x00be,0x0043,0x01fe,0x0013,0x005f,
            0x000b,0x0035,0x0023,0x88e6,0x0043,0x88c5,0x0013,0x118e,0x000b,0x0055,0x0023,0x00ae,0x0043,0x001d,0x0013,0x4ce7,
            0x000b,0x0065,0x0023,0x00de,0x0043,0x002d,0x0013,0x007f,0x000b,0x004d,0x0023,0x009e,0x0043,0x04f6,0x0013,0x00b7,
        },
        {
            0x0001,0x0044,0x0001,0x002e,0x0001,0x000c,0x0001,0x006f,0x0001,0x0014,0x0001,0x004e,0x0001,0x0025,0x0001,0x003f,
            0x0001,0x0044,0x0001,0x0066,0x0001,0x000c,0x0001,0x88c7,0x0001,0x0014,0x0001,0x007f,0x0001,0x001d,0x0001,0x2297,
            0x0001,0x0044,0x0001,0x04fe,0x0001,0x000c,0x0001,0x005f,0x0001,0x0014,0x0001,0x00df,0x0001,0x0025,0x0001,0x0037,
            0x0001,0x0044,0x0001,0x0056,0x0001,0x000c,0x0001,0x44a7,0x0001,0x0014,0x0001,0x0077,0x0001,0x001d,0x0001,0x119f,
            0x0001,0x0044,0x0001,0x002e,0x0001,0x000c,0x0001,0x00e7,0x0001,0x0014,0x0001,0x004e,0x0001,0x0025,0x0001,0x00b7,
            0x0001,0x0044,0x0001,0x0066,0x0001,0x000c,0x0001,0x00cf,0x0001,0x0014,0x0001,0x00f7,0x0001,0x001d,0x0001,0x239f,
            0x0001,0x0044,0x0001,0x04fe,0x0001,0x000c,0x0001,0x00d7,0x0001,0x0014,0x0001,0x44ff,0x0001,0x0025,0x0001,0x00af,
            0x0001,0x0044,0x0001,0x0056,0x0001,0x000c,0x0001,0x00bf,0x0001,0x0014,0x0001,0x00ef,0x0001,0x001d,0x0001,0x118f,
        },
        {
            0x0001,0x0014,0x0001,0x002e,0x0001,0x0045,0x0001,0x00df,0x0001,0x000c,0x0001,0x007f,0x0001,0x0066,0x0001,0x003f,
            0x0001,0x0014,0x0001,0x8fff,0x0001,0x0025,0x0001,0x00bf,0x0001,0x000c,0x0001,0x00ef,0x0001,0x0056,0x0001,0x139f,
            0x0001,0x0014,0x0001,0x2296,0x0001,0x0045,0x0001,0x005f,0x0001,0x000c,0x0001,0x44f7,0x0001,0x2ad6,0x0001,0x0037,
            0x0001,0x0014,0x0001,0x15ff,0x0001,0x0025,0x0001,0x004f,0x0001,0x000c,0x0001,0x00e7,0x0001,0x001e,0x0001,0x229f,
            0x0001,0x0014,0x0001,0x002e,0x0001,0x0045,0x0001,0x2bdf,0x0001,0x000c,0x0001,0x04f7,0x0001,0x0066,0x0001,0x00b7,
            0x0001,0x0014,0x0001,0x27ff,0x0001,0x0025,0x0001,0x00cf,0x0001,0x000c,0x0001,0x006f,0x0001,0x0056,0x0001,0x44a7,
            0x0001,0x0014,0x0001,0x2296,0x0001,0x0045,0x0001,0x8ad7,0x0001,0x000c,0x0001,0x0077,0x0001,0x2ad6,0x0001,0x00af,
            0x0001,0x0014,0x0001,0x44ff,0x0001,0x0025,0x0001,0x88c7,0x0001,0x000c,0x0001,0xaad7,0x0001,0x001e,0x0001,0x118f,
        },
        {
            0x0002,0x8ffe,0x0014,0x002e,0x0002,0x005e,0x0045,0x66ff,0x0002,0x00e6,0x000c,0x118e,0x0002,0x004e,0x001d,0x8ad7,
            0x0002,0x007e,0x0014,0x139e,0x0002,0x0056,0x0025,0x3bdf,0x0002,0x2bde,0x000c,0x5fff,0x0002,0x0036,0x15be,0x45af,
            0x0002,0x2ffe,0x0014,0x2296,0x0002,0x22d6,0x0045,0x44f7,0x0002,0x0066,0x000c,0x4fff,0x0002,0x003e,0x001d,0x44bf,
            0x0002,0x04ee,0x0014,0x239e,0x0002,0x00ce,0x0025,0x006f,0x0002,0x88de,0x000c,0xafff,0x0002,0x11ae,0x1ffe,0x44a7,
            0x0002,0x8ffe,0x0014,0x002e,0x0002,0x005e,0x0045,0x8cf7,0x0002,0x00e6,0x000c,0x118e,0x0002,0x004e,0x001d,0x88c7,
            0x0002,0x007e,0x0014,0x139e,0x0002,0x0056,0x0025,0x44ef,0x0002,0x2bde,0x000c,0x8aff,0x0002,0x0036,0x15be,0x00b7,
            0x0002,0x2ffe,0x0014,0x2296,0x0002,0x22d6,0x0045,0x0077,0x0002,0x0066,0x000c,0x2ef7,0x0002,0x003e,0x001d,0x27bf,
            0x0002,0x04ee,0x0014,0x239e,0x0002,0x00ce,0x0025,0x1bdf,0x0002,0x88de,0x000c,0x37ff,0x0002,0x11ae,0x1ffe,0x339f,
        },
        {
            0x0001,0x0044,0x0001,0x02f6,0x0001,0x0065,0x0001,0x4ce7,0x0001,0x0024,0x0001,0x23ff,0x0001,0x000d,0x0001,0x88c7,
            0x0001,0x0044,0x0001,0x0036,0x0001,0x0015,0x0001,0x00d7,0x0001,0x0024,0x0001,0x22f7,0x0001,0x0056,0x0001,0x00af,
            0x0001,0x0044,0x0001,0x44a6,0x0001,0x0065,0x0001,0xcce7,0x0001,0x0024,0x0001,0x007f,0x0001,0x000d,0x0001,0x00b7,
            0x0001,0x0044,0x0001,0x002e,0x0001,0x0015,0x0001,0x00cf,0x0001,0x0024,0x0001,0x00ef,0x0001,0x03fe,0x0001,0x2297,
            0x0001,0x0044,0x0001,0x02f6,0x0001,0x0065,0x0001,0x8ce7,0x0001,0x0024,0x0001,0x11ff,0x0001,0x000d,0x0001,0x003f,
            0x0001,0x0044,0x0001,0x0036,0x0001,0x0015,0x0001,0x00bf,0x0001,0x0024,0x0001,0x0077,0x0001,0x0056,0x0001,0x001f,
            0x0001,0x0044,0x0001,0x44a6,0x0001,0x0065,0x0001,0x005f,0x0001,0x0024,0x0001,0x00df,0x0001,0x000d,0x0001,0x009f,
            0x0001,0x0044,0x0001,0x002e,0x0001,0x0015,0x0001,0x004f,0x0001,0x0024,0x0001,0x006f,0x0001,0x03fe,0x0001,0x118f,
        },
        {
            0x0002,0x8af6,0x0024,0x88c6,0x0002,0x006e,0x0065,0x3fff,0x0002,0xcffe,0x0015,0x009e,0x0002,0x005e,0x002d,0x8def,
            0x0002,0x8ffe,0x0024,0x0036,0x0002,0x02be,0x0045,0x99ff,0x0002,0x0076,0x007d,0x001e,0x0002,0x0056,0x000d,0x00cf,
            0x0002,0x2ffe,0x0024,0x003e,0x0002,0x44e6,0x0065,0x67ff,0x0002,0x1ffe,0x0015,0x44a6,0x0002,0x00d6,0x002d,0x8ce7,
            0x0002,0x4ffe,0x0024,0x44ae,0x0002,0x01de,0x0045,0x4ef7,0x0002,0x45ee,0x007d,0x118e,0x0002,0x004e,0x000d,0x2297,
            0x0002,0x8af6,0x0024,0x88c6,0x0002,0x006e,0x0065,0xafff,0x0002,0xcffe,0x0015,0x009e,0x0002,0x005e,0x002d,0x11df,
            0x0002,0x8ffe,0x0024,0x0036,0x0002,0x02be,0x0045,0x22f7,0x0002,0x0076,0x007d,0x001e,0x0002,0x0056,0x000d,0x22bf,
            0x0002,0x2ffe,0x0024,0x003e,0x0002,0x44e6,0x0065,0x5dff,0x0002,0x1ffe,0x0015,0x44a6,0x0002,0x00d6,0x002d,0x00b7,
            0x0002,0x4ffe,0x0024,0x44ae,0x0002,0x01de,0x0045,0x11ef,0x0002,0x45ee,0x007d,0x118e,0x0002,0x004e,0x000d,0x15af,
        },
        {
            0x0003,0x007e,0x000c,0x118e,0x0024,0x88c6,0x0055,0x4def,0x0003,0x2ad6,0x002d,0x67ff,0x0014,0x229e,0x005e,0xaad7,
            0x0003,0x0076,0x000c,0x5fff,0x0024,0x0036,0x0045,0xcce7,0x0003,0x00ce,0x0065,0x44f7,0x0014,0x001e,0x8ffe,0x13bf,
            0x0003,0x8ef6,0x000c,0x1fff,0x0024,0x003e,0x0055,0x4ce7,0x0003,0x22be,0x002d,0x1def,0x0014,0x44a6,0x4ffe,0x15af,
            0x0003,0x006e,0x000c,0x2ef7,0x0024,0x44ae,0x0045,0x22df,0x0003,0x004e,0x0065,0x8cef,0x0014,0x2296,0x2ffe,0x22b7,
            0x0003,0x007e,0x000c,0x118e,0x0024,0x88c6,0x0055,0x1bdf,0x0003,0x2ad6,0x002d,0x33ff,0x0014,0x229e,0x005e,0x8ad7,
            0x0003,0x0076,0x000c,0x9bff,0x0024,0x0036,0x0045,0x8adf,0x0003,0x00ce,0x0065,0x4ef7,0x0014,0x001e,0x8ffe,0x46b7,
            0x0003,0x8ef6,0x000c,0xcfff,0x0024,0x003e,0x0055,0x8ce7,0x0003,0x22be,0x002d,0xaef7,0x0014,0x44a6,0x4ffe,0x47bf,
            0x0003,0x006e,0x000c,0xafff,0x0024,0x44ae,0x0045,0x2bdf,0x0003,0x004e,0x0065,0x44ef,0x0014,0x2296,0x2ffe,0x139f,
        },
        {
            0x007b,0xaffe,0x1ffd,0x001e,0x0004,0x23de,0x003d,0x11ef,0x007b,0x45ee,0x2ffd,0x4ef7,0x006d,0x17be,0xcffe,0x37bf,
            0x007b,0x3ffe,0x8ffd,0x118e,0x0004,0x004e,0x002d,0x1bdf,0x007b,0x00e6,0x005d,0x8def,0x4ffd,0x0036,0x9bfe,0x45af,
            0x007b,0x67fe,0x1ffd,0x0016,0x0004,0x0056,0x003d,0x00cf,0x007b,0x00d6,0x2ffd,0x7fff,0x006d,0x0026,0x5ffe,0x47bf,
            0x007b,0x0076,0x8ffd,0x000e,0x0004,0x0046,0x002d,0x88c7,0x007b,0x0066,0x005d,0x2ef7,0x4ffd,0x11ae,0x8af6,0x119f,
            0x007b,0xaffe,0x1ffd,0x001e,0x0004,0x23de,0x003d,0x1def,0x007b,0x45ee,0x2ffd,0xbfff,0x006d,0x17be,0xcffe,0x44bf,
            0x007b,0x3ffe,0x8ffd,0x118e,0x0004,0x004e,0x002d,0x27bf,0x007b,0x00e6,0x005d,0x22f7,0x4ffd,0x0036,0x9bfe,0x44a7,
            0x007b,0x67fe,0x1ffd,0x0016,0x0004,0x0056,0x003d,0x11df,0x007b,0x00d6,0x2ffd,0xffff,0x006d,0x0026,0x5ffe,0x239f,
            0x007b,0x0076,0x8ffd,0x000e,0x0004,0x0046,0x002d,0x00b7,0x007b,0x0066,0x005d,0x8bdf,0x4ffd,0x11ae,0x8af6,0x2297,
        },
    },
};
// T.814 section 7.3. An HT cleanup segment contains three bit streams.
// MEL traverses the suffix forwards, VLC backwards, and sign/magnitude
// samples are read from the separate little-endian prefix.
struct Cleanup {
    View src;
    unsigned split,melPos,vlcPos,magPos=0;
    unsigned melByte=0,melLeft=0,run=0,state=0;
    bool one=false;
    unsigned vlcByte,vlcBuffer,vlcLeft,magByte=0,magBuffer=0,magLeft=0;
    explicit Cleanup(View bytes):src(bytes){
        unsigned n=unsigned(src.size());
        if(n<2||n>65534)bad();
        unsigned tail=16*src[n-1]+(src[n-2]&15);
        if(tail<2||tail>4079||tail>n)bad();
        split=melPos=n-tail;
        vlcPos=n-2;
        vlcByte=src[n-2]|15;
        vlcBuffer=vlcByte>>4;
        vlcLeft=(vlcBuffer&7)==7?3:4;
        vlcBuffer&=(1u<<vlcLeft)-1;
    }
    unsigned melBit(){
        if(!melLeft){
            melLeft=melByte==255?7:8;
            if(melPos>=src.size())bad();
            melByte=melPos+1==src.size()?255:src[melPos];
            if(melPos+2==src.size())melByte|=15;
            ++melPos;
        }
        return (melByte>>--melLeft)&1;
    }
    bool mel(){
        if(!run&&!one){
            constexpr unsigned k[]{0,0,0,1,1,1,2,2,2,3,3,4,5};
            auto e=k[state];
            if(melBit()){
                run=1u<<e;
                if(state<12)++state;
            }else{
                for(unsigned i=0;i<e;++i)run=2*run+melBit();
                if(state)--state;
                one=true;
            }
        }
        if(run){--run;return false;}
        one=false;return true;
    }
    void fill(){
        if(vlcLeft>=7||vlcPos==split)return;
        unsigned v=src[--vlcPos];
        unsigned n=vlcByte>0x8f&&(v&127)==127?7:8;
        vlcByte=v;vlcBuffer|=(v&((1u<<n)-1))<<vlcLeft;vlcLeft+=n;
    }
    unsigned vlc(unsigned n){
        if(vlcLeft<n)fill();
        if(vlcLeft<n)bad();
        unsigned v=vlcBuffer&((1u<<n)-1);
        vlcBuffer>>=n;vlcLeft-=n;return v;
    }
    unsigned prefix(){
        if(vlc(1))return 1;
        if(vlc(1))return 2;
        return vlc(1)?3:5;
    }
    unsigned magnitude(unsigned n){
        while(magLeft<n){
            if(magPos>split)bad();
            unsigned count=magByte==255?7:8;
            magByte=magPos==split?255:src[magPos];
            if(count==7&&magByte>127&&magPos<split)bad();
            ++magPos;
            magBuffer|=(magByte&((1u<<count)-1))<<magLeft;
            magLeft+=count;
        }
        unsigned v=magBuffer&((1u<<n)-1);
        magBuffer>>=n;magLeft-=n;
        return v;
    }
    // The refinement segment is shared by forward significance groups
    // and reverse magnitude bits. Newly significant samples participate
    // immediately in propagation, but never consume a magnitude bit.
    static void refine(View data,bool both,unsigned shift,unsigned w,unsigned h,float* dst,
                       unsigned pitch,float step,bool exact){
        if(data.empty())return;
        if(!shift||shift>=24)bad();
        unsigned f=0,b=unsigned(data.size()),front=0,back=0,last=255,fl=0,bl=0;
        auto sp=[&](){
            if(!fl){
                fl=f&&f<=data.size()&&data[f-1]==255?7:8;
                front=f<data.size()?data[f++]:0;
                if(fl==7&&front>127)bad();
            }
            --fl;auto v=front&1;front>>=1;return v;
        };
        auto mr=[&](){
            if(!bl){
                back=b?data[--b]:0;
                bl=last>0x8f&&(back&127)==127?7:8;
                last=back;
            }
            --bl;auto v=back&1;back>>=1;return v;
        };
        float unit=step*float(1u<<(shift-1));
        float midpoint=exact&&shift==1?0.f:.5f;
        for(unsigned y=0;y<h;y+=4)for(unsigned x=0;x<w;x+=4){
            float* signs[16];unsigned count=0;
            for(unsigned i=x;i<std::min(x+4,w);++i)for(unsigned j=y;j<std::min(y+4,h);++j){
                auto& sample=dst[j*pitch+i];
                if(sample!=0){
                    if(both)sample+=(sample<0?-unit:unit)*(float(mr())+midpoint-1);
                    continue;
                }
                bool neighbour=false;
                for(unsigned v=j?j-1:0;v<std::min(j+2,h)&&!neighbour;++v)
                    for(unsigned u=i?i-1:0;u<std::min(i+2,w);++u)
                        if(dst[v*pitch+u]!=0){neighbour=true;break;}
                if(neighbour&&sp()){
                    sample=unit*(1+midpoint);
                    signs[count++]=&sample;
                }
            }
            for(unsigned k=0;k<count;++k)if(sp())*signs[k]=-*signs[k];
        }
    }

    void decode(unsigned skipped,unsigned planes,unsigned w,unsigned h,float* dst,unsigned pitch,float step,bool exact){
        if(skipped>=planes||planes>24||w>64||h>64)bad();
        unsigned shift=planes-1-skipped;
        const auto scale=step*float(1u<<shift);
        float midpoint=exact&&!shift?0.f:.5f;
        // The preceding row of exponents also identifies significant neighbours.
        unsigned north[68]{},south[68]{};
        for(unsigned y=0;y<h;y+=2){
            unsigned west=0;
            for(unsigned x=0;x<w;x+=4){
                unsigned codes[2]{},u[2]{};
                unsigned count=x+2<w?2:1;
                for(unsigned j=0;j<count;++j){
                    unsigned i=x+2*j;
                    unsigned ctx=y?unsigned(north[i]||north[i+1])+2*unsigned(west>=4)+4*unsigned(north[i+2]||north[i+3])
                                  :unsigned((west&3)!=0)+((west&12)>>1);
                    if(ctx||mel()){
                        fill();
                        unsigned v=htCodes[y!=0][ctx][vlcBuffer&127];
                        vlc(v&7);
                        codes[j]=v>>3;
                    }
                    west=codes[j]&15;
                }
                bool pair=!y&&(codes[0]&codes[1]&16);
                bool high=pair&&mel();
                if(codes[0]&16)u[0]=prefix();
                if(codes[1]&16)u[1]=pair&&!high&&u[0]>2?1+vlc(1):prefix();
                for(unsigned j=0;j<count;++j){
                    unsigned t=codes[j],rho=t&15;
                    unsigned i=x+2*j;
                    auto a=north+i;
                    unsigned bound=1;
                    if(y&&std::popcount(rho)>1)
                        bound=std::max(2u,std::max({a[0],a[1],a[2],a[3]}))-1;
                    bound+=u[j]+(high?2:0);
                    if(u[j]>=3)bound+=vlc(u[j]==3?1:5);
                    if(bound>skipped+2)bad();
                    for(unsigned k=0;k<4;++k){
                        if(!(rho&(1u<<k)))continue;
                        unsigned xx=i+k/2,yy=y+(k&1);
                        if(xx>=w||yy>=h)bad();
                        unsigned n=bound-((t>>(5+k))&1);
                        unsigned value=magnitude(n)|(((t>>(9+k))&1)<<n);
                        auto mag=(value>>1)+1;
                        if(k&1)south[xx+1]=std::bit_width(2*mag-1);
                        dst[yy*pitch+xx]=(value&1?-scale:scale)*(mag+midpoint);
                    }
                }
            }
            std::copy_n(south,w+2,north);
            std::fill_n(south,w+2,0u);
        }
    }
};

struct Band{
    unsigned kind,x,y,w,h,nx,ny;
    Tree inclusion,zero;
    std::vector<Block> blocks;
    Band(unsigned k,unsigned u,unsigned v,unsigned width,unsigned height,unsigned bw,unsigned bh):
        kind(k),x(u),y(v),w(width),h(height),nx((w+bw-1)/bw),ny((h+bh-1)/bh),
        inclusion(nx,ny),zero(nx,ny),blocks(nx*ny){}
    void packet(Header& bits,unsigned layer,bool ht){
        for(unsigned j=0;j<blocks.size();++j){
            auto& block=blocks[j];
            block.bytes=0;
            if(!block.passes){
                if(inclusion.decode(bits,j,layer+1)>layer)continue;
                block.zero=zero.decode(bits,j,32);if(block.zero>=32)bad();
            }else if(!bits.read())continue;
            auto n=bits.passes();
            block.passes+=n;if(block.passes>64)bad();
            while(bits.read())if(++block.lengthBits>24)bad();
            if(ht){
                if(block.passes!=n)bad();
                unsigned extra=(n-1)%3;
                block.cleanup=bits.read(block.lengthBits+std::bit_width(n-extra)-1);
                if(block.cleanup<2)bad();
                block.bytes=block.cleanup+(extra?bits.read(block.lengthBits+extra-1):0);
            }else block.bytes=bits.read(block.lengthBits+std::bit_width(n)-1);
        }
    }
};
// One coefficient border lets the context model use the same stencil
// on both sides of the block, including shortened final stripes.
struct Stripe{
    struct Sample{int sign=0;unsigned value=0;bool visited=false,refined=false;};
    std::array<Sample,66*66> grid{};
    unsigned kind;
    MQ mq;
    static constexpr int stride=66;
    unsigned context(Sample* p)const{
        int a=!!p[-1].sign+!!p[1].sign,b=!!p[-stride].sign+!!p[stride].sign;
        int d=!!p[-stride-1].sign+!!p[-stride+1].sign+!!p[stride-1].sign+!!p[stride+1].sign;
        if(kind==3){
            int t=a+b;
            if(!d)return std::min(2,t);
            if(d==1)return 3+std::min(2,t);
            return d==2?6+!!t:8;
        }
        if(kind==1)std::swap(a,b);
        if(a==2)return 8;
        if(a==1)return b?7:5+!!d;
        return b?2+b:std::min(2,d);
    }
    void significant(Sample* p,unsigned mask){
        int a=std::clamp(p[-1].sign+p[1].sign,-1,1);
        int b=std::clamp(p[-stride].sign+p[stride].sign,-1,1);
        bool flip=a<0||(!a&&b<0);
        if(flip){a=-a;b=-b;}
        p->sign=(mq.bit(a?12+b:9+b)^flip)?-1:1;
        p->value=mask;
    }
    void decode(const Block& block,unsigned planes,unsigned w,unsigned h,float* dst,unsigned pitch,float step,bool reversible,bool reset){
        if(block.zero>=planes)bad();
        planes-=block.zero;
        if(block.passes>3*planes-2)bad();
        unsigned mask=1u<<(planes-1);
        for(unsigned pass=0;pass<block.passes;++pass){
            // RESET restores probability contexts only. Keep the MQ interval.
            if(pass && reset)mq.reset();
            auto mode=pass%3;
            if(mode==1)mask>>=1;
            for(unsigned y=0;y<h;y+=4)for(unsigned x=0;x<w;++x){
                auto* start=grid.data()+(y+1)*stride+x+1;
                unsigned n=std::min(4u,h-y),k=0;
                if(!mode&&n==4){
                    bool run=true;
                    for(unsigned j=0;j<4&&run;++j){
                        auto* p=start+j*stride;
                        run=!p->sign&&!p->visited&&!context(p);
                    }
                    if(run){
                        if(!mq.bit(17))continue;
                        k=mq.bit(18)*2;k+=mq.bit(18);
                        significant(start+k*stride,mask);++k;
                    }
                }
                for(;k<n;++k){
                    auto p=start+k*stride;
                    if(mode==1){
                        if(!p->sign)if(auto ctx=context(p)){
                            p->visited=true;
                            if(mq.bit(ctx))significant(p,mask);
                        }
                    }else if(mode==2){
                        if(p->sign&&!p->visited){
                            if(mq.bit(p->refined?16:14+!!context(p)))p->value+=mask;
                            p->refined=true;
                        }
                    }else{
                        if(!p->sign&&!p->visited&&mq.bit(context(p)))significant(p,mask);
                        p->visited=false;
                    }
                }
            }
        }
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
            auto& p=grid[(y+1)*stride+x+1];
            auto half=(p.visited||block.passes%3!=2)?mask:mask*2;
            dst[y*pitch+x]=p.sign*step*(p.value+(reversible?float(half/2):half*0.5f));
        }
    }
};
void lift(float* data,unsigned n,unsigned stride,float* temp,bool reversible){
    if(n<2)return;
    const auto low=(n+1)/2;
    for(unsigned i=0;i<n;++i)temp[1+i]=data[(i/2+(i%2)*low)*stride];
    auto v=temp+1;
    auto update=[&](unsigned start,float factor){
        v[-1]=v[1];v[n]=v[n-2];
        for(auto i=start;i<n;i+=2){
            float sum=v[int(i)-1]+v[i+1];
            if(!reversible)v[i]-=factor*sum;
            else if(!start)v[i]-=std::floor((sum+2)*0.25f);
            else v[i]+=std::floor(sum*0.5f);
        }
    };
    if(reversible){update(0,0);update(1,0);}
    else{
        for(unsigned i=0;i<n;++i)v[i]*=i%2?1.625732422f:1.230174105f;
        update(0,0.443506852f);update(1,0.882911076f);
        update(0,-0.05298011854f);update(1,-1.586134342f);
    }
    for(unsigned i=0;i<n;++i)data[i*stride]=v[i];
}
unsigned down(unsigned n,unsigned levels){return (n+(1u<<levels)-1)>>levels;}
struct Decoder{
    unsigned width=0,height=0,tw=0,th=0,components=0,levels=0,bw=0,bh=0,order=0,layers=0;
    unsigned reduce=0;
    unsigned subX[4]{},subY[4]{},precision=0,opacity=0;
    View profile;
    bool sycc=false,separated=false;
    CmykIcc ink;
    std::array<unsigned,9> precinct{};
    bool reversible=false,mct=false,reset=false,ht=false,cap=false,sop=false,eph=false;
    struct Quantization {
        unsigned guard{};
        std::array<unsigned,25> exponent{};
        std::array<float,25> step{};
    };
    std::array<Quantization,4> quant{};
    View palette;
    Image out;
    void tile(Cursor src,unsigned x,unsigned y,bool prefix=false){
        unsigned w=std::min(width-x,tw),h=std::min(height-y,th);
        using Bands=std::vector<Band>;
        std::array<std::array<std::vector<Bands>,9>,4> bands;
        unsigned objects=0;
        for(unsigned c=0;c<components;++c)for(unsigned r=0;r<=levels;++r){
            auto a=down(w,levels-r+subX[c]),b=down(h,levels-r+subY[c]);
            unsigned pw=1u<<(precinct[r]&15),ph=1u<<(precinct[r]>>4);
            auto& packets=bands[c][r];
            for(unsigned py=0;py<b;py+=ph)for(unsigned px=0;px<a;px+=pw){
                if(++objects>65536||objects*layers>524288)bad();
                auto& list=packets.emplace_back();
                auto add=[&](unsigned k,unsigned u,unsigned v,unsigned dx,unsigned dy){
                    unsigned ox=px>>(r!=0),oy=py>>(r!=0);
                    if(ox<dx&&oy<dy)list.emplace_back(k,u+ox,v+oy,
                        std::min(dx-ox,pw>>(r!=0)),std::min(dy-oy,ph>>(r!=0)),bw,bh);
                };
                if(!r)add(0,0,0,a,b);
                else{
                    auto u=(a+1)/2,v=(b+1)/2;
                    add(1,u,0,a/2,v);add(2,0,v,u,b/2);add(3,u,v,a/2,b/2);
                }
            }
        }
        unsigned sequence=0,lastDataLevel=0;
        auto packet=[&](unsigned c,unsigned r,unsigned l,std::size_t pos){
            auto& list=bands[c][r][pos];
            if(sop&&src.data.size()>=2&&src.data[0]==255&&src.data[1]==0x91){
                src.take(2);
                if(src.word()!=4||src.word()!=(sequence&65535))bad();
            }
            ++sequence;
            Header bits{src};
            const bool present=bits.read()!=0;
            if(present){
                for(auto& band:list)band.packet(bits,l,ht);
            }
            bits.align();
            if(eph&&src.word()!=0xff92)bad();
            if(present){
                for(auto& band:list)for(auto& block:band.blocks)if(block.bytes){
                    auto segment=src.take(block.bytes);
                    if(prefix)lastDataLevel=r;
                    if(r<=levels-reduce)block.stream.insert(block.stream.end(),segment.begin(),segment.end());
                }
            }
        };
        if(prefix){
            // In single-layer LRCP/RLCP, each fully received resolution
            // is independent of all later packets. Keep the same level
            // across every component. Never pass a short codeblock to MQ.
            unsigned complete=0;
            try{
                for(;complete<=levels;++complete)
                    for(unsigned c=0;c<components;++c)
                        for(std::size_t pos=0;pos<bands[c][complete].size();++pos)
                            packet(c,complete,0,pos);
            }catch(const ShortInput&){
                if(!complete)throw;
                src.data={};
            }
            if(complete>levels){
                // A damaged tail can decode as empty packet headers while
                // leaving excess bytes. Drop the entire last data-bearing
                // resolution too. All preceding blocks must pass MQ.
                if(src.data.empty()||!lastDataLevel)bad();
                complete=lastDataLevel;
                src.data={};
            }
            reduce=std::max(reduce,levels+1-complete);
            out.width=down(width,reduce);out.height=down(height,reduce);
            out.pixels.resize(out.width*out.height*4);
        }else if(order>=3||(order==2&&(subX[1]||subY[1]))){
            // Subsampled RPCL, PCRL and CPRL visit precinct origins on the reference grid.
            // A single clipped precinct starts at the tile boundary.
            // Multiple precincts still require alignment on that axis.
            struct Position{unsigned x,y,c,r;std::size_t index;};
            std::vector<Position> positions;
            positions.reserve(objects);
            for(unsigned c=0;c<components;++c)for(unsigned r=0;r<=levels;++r){
                const auto dx=1u<<((precinct[r]&15)+levels-r+subX[c]);
                const auto dy=1u<<((precinct[r]>>4)+levels-r+subY[c]);
                if((x%dx&&w>dx-x%dx)||(y%dy&&h>dy-y%dy))bad();
                const auto cols=(w+dx-1)/dx;
                for(unsigned i=0;i<bands[c][r].size();++i)
                    positions.push_back({(i%cols)*dx,(i/cols)*dy,c,r,i});
            }
            auto key=[&](const Position& p){
                if(order==2)return std::tuple{p.r,p.y,p.x,p.c};
                return order==3?std::tuple{p.y,p.x,p.c,p.r}:std::tuple{p.c,p.y,p.x,p.r};
            };
            std::sort(positions.begin(),positions.end(),[&](auto a,auto b){return key(a)<key(b);});
            for(auto p:positions)for(unsigned l=0;l<layers;++l)packet(p.c,p.r,l,p.index);
        }else if(order==2){
            // RPCL precinct positions align for equal component sampling.
            for(unsigned r=0;r<=levels;++r)for(std::size_t pos=0;pos<bands[0][r].size();++pos)
                for(unsigned c=0;c<components;++c)for(unsigned l=0;l<layers;++l)
                    packet(c,r,l,pos);
        }else for(unsigned i=0;i<layers*(levels+1);++i)for(unsigned c=0;c<components;++c){
            unsigned r=order?i/layers:i%(levels+1),l=order?i%layers:i/(levels+1);
            for(std::size_t pos=0;pos<bands[c][r].size();++pos)packet(c,r,l,pos);
        }
        if(!src.data.empty())bad();
        const auto pitch=down(w,reduce),rows=down(h,reduce);
        std::array<std::vector<float>,4> p;
        heif_parallel_for(0,components,pitch*rows>=(512u<<10)?3:1,[&](std::size_t c){
            std::vector<float> temp(std::max(pitch,rows)+2);
            const auto& [guard,exponent,step]=quant[c];
            p[c].resize(pitch*rows);
            auto* base=p[c].data();
            for(unsigned r=0;r<=levels-reduce;++r){
                for(auto& list:bands[c][r])for(auto& band:list){
                    unsigned q=r?(r-1)*3+band.kind:0;
                    for(unsigned j=0;j<band.blocks.size();++j){
                        const auto& block=band.blocks[j];
                        if(!block.passes)continue;
                        unsigned u=j%band.nx*bw,v=j/band.nx*bh;
                        auto dst=base+(band.y+v)*pitch+band.x+u;
                        if(ht){
                            View stream=block.stream;
                            unsigned skipped=block.zero+(block.passes-1)/3,planes=exponent[q]+guard-1;
                            unsigned cols=std::min(bw,band.w-u),lines=std::min(bh,band.h-v);
                            if(block.cleanup>stream.size())bad();
                            Cleanup(stream.first(block.cleanup)).decode(skipped,planes,cols,lines,dst,pitch,step[q],reversible);
                            Cleanup::refine(stream.subspan(block.cleanup),block.passes%3==0,planes-1-skipped,
                                            cols,lines,dst,pitch,step[q],reversible);
                        }else Stripe{{},band.kind,MQ(block.stream)}.decode(block,exponent[q]+guard-1,
                            std::min(bw,band.w-u),std::min(bh,band.h-v),dst,pitch,step[q],reversible,reset);
                    }
                }
                if(!r)continue;
                auto a=down(w,levels-r+subX[c]),b=down(h,levels-r+subY[c]);
                for(unsigned j=0;j<b;++j)lift(base+j*pitch,a,1,temp.data(),reversible);
                for(unsigned j=0;j<a;++j)lift(base+j,b,pitch,temp.data(),reversible);
            }
        });
        const auto mid=1u<<(precision-1),maximum=2*mid-1;
        auto sample=[&](float a){
            const auto code=unsigned(int(std::nearbyint(std::clamp(a,-float(mid),float(mid-1))))+int(mid));
            return Byte((code*255+maximum/2)/maximum);
        };
        for(unsigned v=0;v<rows;++v)for(unsigned u=0;u<pitch;++u){
            auto i=v*pitch+u;
            auto* dst=out.pixels.data()+4*(((y>>reduce)+v)*out.width+(x>>reduce)+u);
            float a=p[0][i],b=a,d=a;
            if(components>=3){
                unsigned ci=(v>>subY[1])*pitch+(u>>subX[1]);
                b=p[1][ci];d=p[2][ci];
                if((sycc&&!mct)||subX[1]||subY[1]){
                    a=std::clamp(a,-float(mid),float(mid-1));b=std::clamp(b,-float(mid),float(mid-1));d=std::clamp(d,-float(mid),float(mid-1));
                    // sYCC maps reconstructed integer samples after IDWT and level shift.
                    a=std::nearbyint(a);b=std::nearbyint(b);d=std::nearbyint(d);
                    float red=a+1.402f*d,green=a-0.344136f*b-0.714136f*d;
                    d=a+1.772f*b;a=red;b=green;
                }
                if(mct){
                    float g=reversible?a-std::floor((b+d)/4):a-0.34413f*b-0.71414f*d;
                    float red=reversible?g+d:a+1.402f*d;
                    d=reversible?g+b:a+1.772f*b;a=red;b=g;
                }
            }
            if(separated){
                auto coverage=[&](float value){
                    return (std::nearbyint(std::clamp(value,-float(mid),float(mid-1)))+mid)/double(maximum);
                };
                const double k=coverage(p[3][i]);
                if(ink)ink.store(dst,coverage(a),coverage(b),coverage(d),k);
                else for(unsigned c=0;c<3;++c)
                    dst[2-c]=Byte(255*(1-coverage(p[c][i]))*(1-k)+.5);
                dst[3]=255;
                continue;
            }
            if(palette.empty()){dst[0]=sample(d);dst[1]=sample(b);dst[2]=sample(a);}
            else{
                unsigned index=sample(a)*3;if(index+3>palette.size())bad();
                for(unsigned j=0;j<3;++j)dst[j]=palette[index+2-j];
            }
            dst[3]=components%2?255:sample(p[components-1][i]);
            if(opacity==2){
                for(unsigned c=0;c<3;++c)
                    dst[c]=dst[3]?Byte(std::min(255,(dst[c]*255+dst[3]/2)/dst[3])):0;
            }
        }
    }
    void parse(Cursor src,unsigned edge,bool sizeOnly=false,bool* partial=nullptr){
        if(partial)*partial=false;
        unsigned alphaIndex=0;
        if(src.data[0]!=255){
            bool map=false;
            auto readMap=[&](Cursor box){
                if(map||box.data.size()!=12)bad();
                for(unsigned i=0;i<3;++i)if(box.big()!=256+i)bad();
                map=true;
            };
            unsigned tag=0,count=0;
            while(!src.data.empty()){
                if(++count>1024)bad();
                auto body=src.box(tag);
                if(tag==0x6a703263){src=body;break;}
                // Some JPX writers place the component map directly after
                // jp2h. Accept only the unambiguous three-column RGB map.
                if(tag==0x636d6170&&!palette.empty()){
                    // A few extracted JP2 files have an intact palette and
                    // first mapping but uninitialised remaining descriptors.
                    // Only a viewer may infer the two missing RGB columns.
                    // Each decoded index must still point inside the palette.
                    if(partial&&!map&&body.data.size()==12){
                        Cursor entries=body;
                        const auto first=entries.big(),second=entries.big(),third=entries.big();
                        if(first==256&&((second&0xff00)!=256||(third&0xff00)!=256)){
                            *partial=true;map=true;continue;
                        }
                    }
                    readMap(body);continue;
                }
                if(tag!=0x6a703268)continue;
                while(!body.data.empty()){
                    if(++count>1024)bad();
                    auto box=body.box(tag);
                    if(tag==0x70636c72){
                        unsigned n=box.word();
                        if(!n||n>256||box.big()!=0x03070707)bad();
                        palette=box.take(n*3);
                    }else if(tag==0x636d6170){
                        readMap(box);
                    }else if(tag==0x63646566){
                        // Standard channel order, with optional trailing straight
                        // or premultiplied opacity for the entire image.
                        unsigned n=box.word();
                        if(n>4)bad();
                        while(n--){
                            auto index=box.word(),kind=box.word(),association=box.word();
                            if((kind==1||kind==2)&&!association){
                                if(opacity||index>3)bad();
                                opacity=kind;
                                alphaIndex=index;
                            }
                        }
                    }else if(tag==0x636f6c72){
                        unsigned method=box.byte();
                        if((method==2||method==3)&&box.data.size()>=130){
                            const auto bytes=box.data.subspan(2);
                            Cursor space{bytes.subspan(16)};
                            auto signature=space.big();
                            if(signature!=0x52474220&&signature!=0x47524159&&signature!=0x434d594b)bad();
                            if(profile.empty()){
                                profile=bytes;
                                separated=signature==0x434d594b;
                            }
                            continue;
                        }
                        if(method!=1)bad();
                        box.take(2);auto color=box.big();
                        if(color!=12&&color!=16&&color!=17&&color!=18)bad();
                        if(profile.empty()){
                            sycc=color==18;
                            separated=color==12;
                        }
                    }
                }
            }
            if(tag!=0x6a703263||map!=!palette.empty())bad();
        }
        if(src.word()!=0xff4f)bad();
        View quantization,coding;
        std::array<View,4> componentQ{};
        precinct.fill(255);
        auto marker=src.word();
        for(unsigned count=0;marker!=0xff90;marker=src.word()){
            if(++count>1024)bad();
            auto length=src.word();Cursor s{src.take(length-2)};
            if(marker==0xff51){
                if(width)bad();
                s.word();width=s.big();height=s.big();
                if(s.big()||s.big())bad();
                tw=s.big();th=s.big();
                if(s.big()||s.big())bad();
                components=s.word();
                if(!components||components>4||(!palette.empty()&&components!=1)||
                   (opacity&&(components%2||alphaIndex+1!=components)))bad();
                for(unsigned j=0;j<components;++j){
                    // The inverse wavelet already delivers centred values.
                    // Level-shift both signed and unsigned components into
                    // the display range only after the colour transform.
                    const unsigned descriptor=s.byte();
                    unsigned bits=(descriptor&127)+1;
                    if((descriptor&128)&&(!palette.empty()||(opacity&&j==alphaIndex)))bad();
                    if(!j)precision=bits;
                    if(bits!=precision||bits>16||(!palette.empty()&&bits!=8))bad();
                    unsigned sx=s.byte(),sy=s.byte();
                    if(!sx||!sy||sx>2||sy>2||(!j&&(sx!=1||sy!=1)))bad();
                    subX[j]=sx-1;subY[j]=sy-1;
                }
                if(subX[1]!=subX[2]||subY[1]!=subY[2]||subX[3]||subY[3])bad();
                if(!width||!height||width>32768||height>32768||!tw||!th||tw>32768||th>32768||
                   width*height>40u*1024*1024||
                   // One BGRA output plus one float plane per component.
                   // Preserve the former worst case of 32 Mi pixels x 5.
                   std::uint64_t(width)*height*(components+1)>(160ull<<20))bad();
            }else if(marker==0xff50){
                if(cap||s.big()!=0x00020000)bad();
                s.word();cap=true;
            }else if(marker==0xff52){
                coding=s.data;auto flags=s.byte();if(!width||layers||flags>7)bad();
                sop=(flags&2)!=0;eph=(flags&4)!=0;
                order=s.byte();layers=s.word();auto transform=s.byte();mct=transform==1;
                levels=s.byte();auto a=s.byte(),b=s.byte();
                if(order>4||!layers||layers>64||transform>1||(mct&&components<3)||
                   levels>8||a>4||b>4)bad();
                auto style=s.byte();
                ht=style==64;reset=style==2;
                if((style&&!ht&&!reset)||(ht&&!cap))bad();
                bw=4u<<a;bh=4u<<b;
                auto filter=s.byte();if(filter>1)bad();
                reversible=filter==1;
                if(flags&1)for(unsigned i=0;i<=levels;i++){
                    unsigned v=s.byte();
                    if(i&&(!(v&15)||!(v>>4)))bad();
                    precinct[i]=v;
                }
            }else if(marker==0xff5c){
                if(!quantization.empty()||s.data.empty())bad();
                quantization=s.data;continue;
            }else if(marker==0xff53 || marker==0xff5d){
                const auto c=s.byte();
                if(c>=components)bad();
                if(marker==0xff5d){
                    // QCC overrides QCD even if the quantizers precede COD.
                    if(s.data.empty()||!componentQ[c].empty())bad();
                    componentQ[c]=s.data;
                }else{
                    if(coding.size()<5||s.byte()!=(coding.front()&1))bad();
                    const auto defaults=coding.subspan(5);
                    if(!std::ranges::equal(defaults,s.data))bad();
                }
                continue;
            }else if(marker==0xff64||marker==0xff55)continue;
            else bad();
            if(!s.data.empty())bad();
        }
        if(separated){
            if(components!=4||opacity||!palette.empty()||mct||subX[1]||subY[1])bad();
            if(!sizeOnly&&!profile.empty())ink=read_cmyk_icc(profile);
        }
        if(sycc&&components<3)bad();
        if(!layers||quantization.empty()||((subX[1]||subY[1])&&(tw<width||th<height||mct)))bad();
        auto readQuant=[&](View bytes,Quantization& dest){
            auto& [guard,exponent,step]=dest;
            Cursor s{bytes};
            auto q=s.byte();guard=q>>5;
            if((q&31)!=(reversible?0u:2u))bad();
            for(unsigned i=0;i<=3*levels;++i){
                auto v=reversible?s.byte()<<8:s.word();
                exponent[i]=v>>11;
                // Single-resolution bilevel HT writers may signal
                // zero magnitude bits in QCD even for a nonempty
                // cleanup pass. There is just one possible plane.
                if(ht&&reversible&&precision==1&&!levels&&!exponent[i]&&guard==1)
                    exponent[i]=1;
                if(exponent[i]+guard<2||exponent[i]+guard>(ht?25u:20u))bad();
                step[i]=reversible?1.0f:std::ldexp(1+(v&2047)/2048.0f,int(precision)-int(exponent[i]));
            }
            if(!s.data.empty())bad();
        };
        Quantization defaults;
        readQuant(quantization,defaults);
        for(unsigned c=0;c<components;++c){
            if(componentQ[c].empty())quant[c]=defaults;
            else readQuant(componentQ[c],quant[c]);
        }
        if((tw<width&&tw%(1u<<levels))||(th<height&&th%(1u<<levels)))bad();
        const auto nx=(width+tw-1)/tw,ny=(height+th-1)/th;
        if(nx*ny>4096||nx*ny*layers>32768||
           ((std::min(tw,width)+bw-1)/bw)*((std::min(th,height)+bh-1)/bh)>131072)bad();
        if(sizeOnly)return;
        if(edge&&palette.empty())while(reduce<levels&&down(std::max(width,height),reduce+1)>=edge)++reduce;
        out.width=down(width,reduce);out.height=down(height,reduce);
        if(edge&&out.width*out.height>16u*1024*1024)bad();
        // Single-part tiles borrow the codestream. Only fragmented tiles
        // need contiguous scratch for packet parsing.
        std::vector<View> payload(nx*ny);
        std::vector<Bytes> joined(nx*ny);
        std::vector<unsigned> parts(nx*ny);
        for(unsigned count=0;marker==0xff90;marker=src.word()){
            if(++count>65536||src.word()!=10)bad();
            auto index=src.word(),size=src.big(),part=src.byte(),total=src.byte();
            // A zero Psot ends at the final EOC, excluding the marker.
            if(!size){
                if(src.data.size()<4||src.data.size()>0xfffffff0u||
                   src.data[src.data.size()-2]!=255||src.data.back()!=0xd9)bad();
                size=unsigned(src.data.size())+10;
            }
            // Some encoders write the final zero-based part number in TNsot.
            // Require contiguous parts, the complete packet count and EOC.
            if(index>=payload.size()||size<14||parts[index]++!=part||(total&&part>total))bad();
            // Only a known-short sole tile can be reduced to its last
            // complete resolution. Embedded and strict readers reject it.
            const bool prefix=partial&&size-12>src.data.size()&&nx==1&&ny==1&&
                              !part&&total<=1&&layers==1&&order<=1&&levels&&!ht&&
                              palette.empty()&&!subX[1]&&!subY[1];
            Cursor partData{src.take(prefix?src.data.size():size-12)};
            for(unsigned k=0;;++k){
                auto code=partData.word();if(code==0xff93)break;
                if(k>=32)bad();
                const auto length=partData.word();
                if(length<2)bad();
                Cursor body{partData.take(length-2)};
                if(code==0xff58&&length>=3)continue; // PLT
                if(code==0xff64&&length>=4)continue; // COM
                if(code!=0xff53&&code!=0xff5d)bad();
                const auto c=body.byte();
                if(c>=components)bad();
                auto ref=code==0xff53?coding.subspan(5):
                         componentQ[c].empty()?quantization:componentQ[c];
                if(code==0xff53&&body.byte()!=coding.front())bad();
                if(!std::equal(ref.begin(),ref.end(),body.data.begin(),body.data.end()))bad();
            }
            auto data=partData.data;
            if(prefix){
                tile({data},0,0,true);
                *partial=true;
                return;
            }
            if(!part)payload[index]=data;
            else{
                auto& bytes=joined[index];
                if(part==1)bytes.assign(payload[index].begin(),payload[index].end());
                bytes.insert(bytes.end(),data.begin(),data.end());
                payload[index]=bytes;
            }
        }
        if(marker!=0xffd9)bad();
        out.pixels.resize(out.width*out.height*4);
        for(unsigned i=0;i<payload.size();++i)tile({payload[i]},i%nx*tw,i/nx*th);
    }
};
}
bool has_j2k_signature(View b)noexcept{
    if(b.size()>=24&&b[4]=='j'&&b[5]=='P'&&b[20]=='m'&&b[21]=='j'&&b[22]=='p'&&b[23]=='2')return false;
    constexpr Byte sig[]={0,0,0,12,'j','P',' ',' ',13,10,135,10};
    return (b.size()>=4&&b[0]==255&&b[1]==79&&b[2]==255&&b[3]==81)||
           (b.size()>=sizeof(sig)&&std::equal(std::begin(sig),std::end(sig),b.begin()));
}
J2kInfo j2k_info(View b,bool* partial){
    if(!has_j2k_signature(b)||b.size()>64u*1024*1024)bad();
    Decoder d;d.parse({b},0,true,partial);
    return {d.width,d.height,d.precision,d.ht,d.opacity==2,!d.palette.empty()};
}
std::pair<unsigned,unsigned> j2k_size(View b){
    auto info=j2k_info(b);
    return {info.width,info.height};
}
Image decode_j2k(View b,unsigned edge,bool* partial){
    if(!has_j2k_signature(b)||b.size()>64u*1024*1024)bad();
    Decoder d;d.parse({b},edge,false,partial);
    if(!d.separated&&!d.profile.empty()&&gray_icc(d.profile)==(d.components<3&&d.palette.empty())){
        HeifColor icc{};icc.profile={0,d.profile.size()};
        try{heif_icc_to_srgb(d.out,d.profile,&icc,2);}
        catch(const HeifUnsupported&){ /* retain the nominal RGB fallback */ }
    }
    return std::move(d.out);
}
}
