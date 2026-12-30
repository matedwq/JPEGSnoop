#include "av1_obu.hpp"
#include <limits>
#include <stdexcept>
namespace cpv {
namespace {
constexpr std::size_t input_limit=256u*1024u*1024u,obu_limit=65536;
[[noreturn]] void fail(const char* message){throw std::runtime_error(message);}
std::uint32_t size_field(std::span<const std::uint8_t> b,std::size_t& p){
    std::uint64_t n=0;
    for(unsigned i=0;i<8;++i){
        if(p>=b.size())fail("AV1 truncated OBU size");
        const auto v=b[p++];
        n|=std::uint64_t(v&0x7fu)<<(7*i);
        if(!(v&0x80u)){
            if(n>std::numeric_limits<std::uint32_t>::max())fail("AV1 OBU size overflow");
            return static_cast<std::uint32_t>(n);
        }
    }
    fail("AV1 unterminated OBU size");
}
}
std::vector<Av1Obu> parse_av1_obus(std::span<const std::uint8_t> bytes){
    if(bytes.size()>input_limit)fail("AV1 input budget");
    std::vector<Av1Obu> out;
    std::size_t p=0;
    while(p<bytes.size()){
        if(out.size()>=obu_limit)fail("AV1 OBU count budget");
        Av1Obu o;o.offset=p;
        const auto h=bytes[p++];
        if(h&0x81u)fail("AV1 forbidden/reserved OBU header bit");
        o.type=static_cast<std::uint8_t>((h>>3)&15u);
        o.extension=(h&4u)!=0;
        if(!(h&2u))fail("AV1 low-overhead OBU requires size field");
        if(o.extension){
            if(p>=bytes.size())fail("AV1 truncated OBU extension");
            const auto e=bytes[p++];
            if(e&7u)fail("AV1 reserved extension bits");
            o.temporal_id=static_cast<std::uint8_t>(e>>5);
            o.spatial_id=static_cast<std::uint8_t>((e>>3)&3u);
        }
        const auto n=size_field(bytes,p);
        if(n>bytes.size()-p)fail("AV1 OBU payload bounds");
        o.payload_offset=p;o.header_size=p-o.offset;o.payload_size=n;
        out.push_back(o);p+=n;
    }
    return out;
}
}
