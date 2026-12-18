#include "tiff_lzw.hpp"
#include <array>
#include <stdexcept>
namespace cpv {
std::vector<std::uint8_t> decode_tiff_lzw(std::span<const std::uint8_t> input,std::size_t expected){
    constexpr std::size_t limit=256u*1024u*1024u;
    auto bad=[](){throw std::runtime_error("invalid or unsupported TIFF");};
    if(!expected||expected>limit||input.empty()||input.size()>limit)bad();
    constexpr unsigned clear=256,eoi=257,firstFree=258,capacity=4096;
    std::array<std::uint16_t,capacity> prefix{};
    std::array<std::uint8_t,capacity> suffix{},stack{};
    unsigned width=9,next=firstFree,old=capacity,first=0;
    std::size_t pos=0;
    unsigned bits=0;
    std::uint32_t acc=0;
    auto read=[&](){
        while(bits<width){
            if(pos==input.size())bad();
            acc=(acc<<8)|input[pos++];bits+=8;
        }
        bits-=width;
        auto value=(acc>>bits)&((1u<<width)-1);
        acc&=(1u<<bits)-1;
        return value;
    };
    std::vector<std::uint8_t> out;
    if(read()!=clear)bad();
    for(;;){
        unsigned code=read();
        if(code==clear){width=9;next=firstFree;old=capacity;continue;}
        if(code==eoi){
            if(out.size()!=expected||pos!=input.size())bad();
            return out;
        }
        if(code>=capacity||code>next||(old==capacity&&code>=256))bad();
        unsigned n=0,k=code;
        if(k==next){
            if(old==capacity||next==capacity)bad();
            stack[n++]=static_cast<std::uint8_t>(first);k=old;
        }
        while(k>=256){
            if(k<firstFree||k>=next||n>=capacity)bad();
            stack[n++]=suffix[k];k=prefix[k];
        }
        if(n>=capacity)bad();
        first=k;stack[n++]=static_cast<std::uint8_t>(first);
        if(n>expected-out.size())bad();
        while(n)out.push_back(stack[--n]);
        if(old!=capacity&&next<capacity){
            prefix[next]=static_cast<std::uint16_t>(old);
            suffix[next]=static_cast<std::uint8_t>(first);
            ++next;
            // TIFF early change: grow one dictionary entry before GIF-style LZW.
            if(width<12&&next==(1u<<width)-1)++width;
        }
        old=code;
    }
}
}
