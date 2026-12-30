#include "hevc_nal.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
constexpr std::size_t input_budget=256u*1024u*1024u,nal_budget=64u*1024u*1024u,max_epb=4u*1024u*1024u;
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
template<class Read>HevcNal decode(std::size_t n,Read&& read){
    if(n<2||n>nal_budget)fail("HEVC NAL size/budget");
    const unsigned a=read(),b=read();
    if((a&128)||!(b&7))fail("HEVC NAL header");
    HevcNal out;out.type=static_cast<std::uint8_t>((a>>1)&63);
    out.layer_id=static_cast<std::uint8_t>(((a&1)<<5)|(b>>3));
    out.temporal_id=static_cast<std::uint8_t>((b&7)-1);
    out.rbsp.reserve(n-2);
    unsigned zeros=0;bool after_epb=false;
    for(std::size_t i=0;i<n-2;++i){
        auto v=static_cast<std::uint8_t>(read());
        if(after_epb){if(v>3)fail("HEVC invalid prevention byte");after_epb=false;}
        else if(zeros>=2){
            if(v<=2)fail("HEVC unescaped start-code pattern");
            if(v==3){
                if(out.prevention_offsets.size()>=max_epb)fail("HEVC prevention count budget");
                out.prevention_offsets.push_back(static_cast<std::uint32_t>(i));
                zeros=0;after_epb=true;continue;
            }
        }
        out.rbsp.push_back(v);zeros=v==0?zeros+1:0;
    }
    // A terminal prevention byte is permitted for VCL cabac_zero_word syntax.
    if(after_epb&&out.type>=32)fail("HEVC terminal prevention outside VCL");
    if(!out.rbsp.empty()&&out.rbsp.back()==0&&!after_epb)fail("HEVC terminal zero byte");
    return out;
}
struct Stream{
    std::span<const std::uint8_t> bytes;const HeifItem& item;
    std::size_t ix{},pos{},left{};
    unsigned read(){
        if(!left)fail("HEVC sample truncated");
        while(ix<item.extents.size()&&pos==item.extents[ix].size){++ix;pos=0;}
        if(ix==item.extents.size())fail("HEVC sample extent exhausted");
        --left;return bytes[item.extents[ix].offset+pos++];
    }
};
}
HevcNal decode_hevc_nal(std::span<const std::uint8_t> nal){
    std::size_t p=0;return decode(nal.size(),[&]{return nal[p++];});
}
void visit_hevc_sample(std::span<const std::uint8_t> bytes,const HeifItem& item,
                       unsigned length_bytes,const std::function<void(HevcNal&&)>& visitor){
    if(bytes.size()>input_budget||!item.located||item.extents.empty()||item.extents.size()>65536||
       (length_bytes!=1&&length_bytes!=2&&length_bytes!=4)||!visitor)fail("HEVC sample arguments");
    std::size_t total=0;
    for(const auto& e:item.extents){
        if(!e.size||e.offset>bytes.size()||e.size>bytes.size()-e.offset||e.size>input_budget-total)fail("HEVC sample extent bounds");
        total+=e.size;
    }
    if(total!=item.total_size)fail("HEVC sample size mismatch");
    Stream s{bytes,item,0,0,total};std::size_t count=0;
    while(s.left){
        if(++count>65536)fail("HEVC sample NAL count");
        std::uint32_t n=0;for(unsigned k=0;k<length_bytes;++k)n=(n<<8)|s.read();
        if(n<2||n>s.left)fail("HEVC sample NAL length");
        visitor(decode(n,[&]{return s.read();}));
    }
}
HevcBits::HevcBits(std::span<const std::uint8_t> rbsp):data_(rbsp){if(rbsp.size()>nal_budget)fail("HEVC bitreader budget");}
std::uint32_t HevcBits::read(unsigned n){
    if(n>32||n>remaining())fail("HEVC bitreader bounds");
    std::uint32_t v=0;
    while(n--){v=(v<<1)|((data_[bit_/8]>>(7-(bit_%8)))&1u);++bit_;}
    return v;
}
std::uint32_t HevcBits::ue(){
    unsigned leading=0;
    while(!flag()){if(++leading>32)fail("HEVC Exp-Golomb overflow");}
    const auto v=((std::uint64_t{1}<<leading)-1)+read(leading);
    if(v>std::numeric_limits<std::uint32_t>::max())fail("HEVC Exp-Golomb overflow");
    return static_cast<std::uint32_t>(v);
}
std::int32_t HevcBits::se(){
    const auto v=ue();
    if(v&1){const auto n=(std::uint64_t(v)+1)/2;if(n>std::numeric_limits<std::int32_t>::max())fail("HEVC signed Exp-Golomb overflow");return static_cast<std::int32_t>(n);}
    return -static_cast<std::int32_t>(v/2);
}
void HevcBits::trailing_bits(){
    if(!flag())fail("HEVC missing stop bit");
    while(bit_%8)if(flag())fail("HEVC nonzero alignment bit");
    if(remaining())fail("HEVC trailing bytes");
}
}
