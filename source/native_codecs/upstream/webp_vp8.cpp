#include "webp_container.hpp"
#include "webp_vp8.hpp"
#include "webp_vp8_tables.hpp"
#include <utility>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* why){throw WebpDataError(why);}
unsigned little(std::span<const std::uint8_t> b,std::size_t at,unsigned n){
    if(at>b.size()||n>b.size()-at||n>3)fail("VP8 little-endian bounds");
    unsigned v=0;for(unsigned i=0;i<n;++i)v|=unsigned(b[at+i])<<(8*i);return v;
}
}
Vp8Bool::Vp8Bool(std::span<const std::uint8_t> bytes):bytes_(bytes){
    if(bytes.empty()||bytes.size()>256u*1024u*1024u)fail("VP8 boolean partition size");
    value_=bytes.front();
}
bool Vp8Bool::read(unsigned probability){
    if(probability>255)fail("VP8 probability");
    const unsigned split=1+((range_-1)*probability>>8);
    const bool one=value_>=split;
    if(one){value_-=split;range_-=split;}else range_=split;
    while(range_<128){
        if(bit_/8>=bytes_.size())fail("VP8 truncated boolean partition");
        range_*=2;
        value_=2*value_+((bytes_[bit_/8]>>(7-bit_%8))&1u);
        ++bit_;
    }
    return one;
}
unsigned Vp8Bool::literal(unsigned n){
    if(n>24)fail("VP8 literal width");
    unsigned v=0;while(n--)v=2*v+unsigned(read());return v;
}
int Vp8Bool::signed_literal(unsigned n){
    const int v=static_cast<int>(literal(n));return read()?-v:v;
}
namespace {
Vp8Header read_prefix(std::span<const std::uint8_t> b,std::optional<Vp8Bool>* continuation){
    if(b.size()<11||b.size()>256u*1024u*1024u)fail("VP8 frame size");
    const auto tag=little(b,0,3);
    if((tag&1)||!(tag&16)||((tag>>1)&7)>3||b[3]!=0x9d||b[4]!=1||b[5]!=0x2a)
        fail("VP8 visible keyframe required");
    Vp8Header h;
    h.version=(tag>>1)&7;
    const auto x=little(b,6,2),y=little(b,8,2);
    h.width=x&0x3fff;h.height=y&0x3fff;h.horizontal_scale=x>>14;h.vertical_scale=y>>14;
    if(!h.width||!h.height||std::uint64_t(h.width)*h.height>256u*1024u*1024u/4)
        throw WebpLimitError("VP8 canvas budget");
    const std::size_t control_size=tag>>5;
    if(!control_size||control_size>b.size()-10)fail("VP8 control partition bounds");
    h.control={10,control_size};
    Vp8Bool rd(b.subspan(10,control_size));
    h.color_space=rd.read();h.clamping=rd.read();
    h.segmented=rd.read();
    if(h.segmented){
        h.update_map=rd.read();h.update_features=rd.read();
        if(h.update_features){
            h.absolute=rd.read();
            for(auto& v:h.segment_quant)if(rd.read())v=rd.signed_literal(7);
            for(auto& v:h.segment_filter)if(rd.read())v=rd.signed_literal(6);
        }
        if(h.update_map)for(auto& p:h.segment_prob)if(rd.read())p=rd.literal(8);
    }
    h.simple_filter=rd.read();h.filter_level=rd.literal(6);h.sharpness=rd.literal(3);
    h.filter_deltas=rd.read();
    if(h.filter_deltas){
        h.update_filter_deltas=rd.read();
        if(h.update_filter_deltas){
            for(auto& v:h.ref_delta)if(rd.read())v=rd.signed_literal(6);
            for(auto& v:h.mode_delta)if(rd.read())v=rd.signed_literal(6);
        }
    }
    const unsigned partitions=1u<<rd.literal(2);
    h.quantizer=rd.literal(7);
    for(auto& v:h.quant_delta)if(rd.read())v=rd.signed_literal(4);
    h.refresh_entropy=rd.read();
    const auto table=10+control_size;
    const auto table_size=3u*(partitions-1);
    if(table_size>b.size()-table)fail("VP8 coefficient partition table");
    std::size_t p=table+table_size;
    for(unsigned i=0;i<partitions;++i){
        const std::size_t n=i+1==partitions?b.size()-p:little(b,table+i*3,3);
        if(n>b.size()-p)fail("VP8 coefficient partition bounds");
        h.coefficients.push_back({p,n});p+=n;
    }
    if(continuation)*continuation=rd;
    return h;
}
template<std::size_t N,std::size_t P>
unsigned read_tree(Vp8Bool& rd,const std::array<int,N>& tree,const std::array<std::uint8_t,P>& prob){
    unsigned node=0;
    for(unsigned depth=0;depth<P;++depth){
        if(node/2>=P||node+1>=N)fail("VP8 tree bounds");
        const int next=tree[node+unsigned(rd.read(prob[node/2]))];
        if(next<=0)return static_cast<unsigned>(-next);
        node=static_cast<unsigned>(next);
    }
    fail("VP8 tree cycle");
}
}
Vp8Header read_vp8_header(std::span<const std::uint8_t> b){return read_prefix(b,nullptr);}
Vp8KeyframeModes read_vp8_modes(std::span<const std::uint8_t> b){
    std::optional<Vp8Bool> continuation;
    Vp8KeyframeModes out;
    out.header=read_prefix(b,&continuation);
    auto& rd=*continuation;
    for(std::size_t i=0;i<out.coefficient_probabilities.size();++i){
        const unsigned p=rd.read(vp8_tables::coefficient_updates[i])?
            rd.literal(8):vp8_tables::coefficient_defaults[i];
        out.coefficient_probabilities[i]=static_cast<std::uint8_t>(p);
    }
    out.use_skip=rd.read();
    if(out.use_skip)out.skip_probability=rd.literal(8);
    out.mb_width=(out.header.width+15)/16;
    out.mb_height=(out.header.height+15)/16;
    const std::size_t count=std::size_t(out.mb_width)*out.mb_height;
    if(count>524288)throw WebpLimitError("VP8 macroblock budget");
    out.macroblocks.reserve(count);
    constexpr std::array<int,8> ytree{-4,2,4,6,0,-1,-2,-3};
    constexpr std::array<std::uint8_t,4> yp{145,156,163,128};
    constexpr std::array<int,6> uvtree{0,2,-1,4,-2,-3};
    constexpr std::array<std::uint8_t,3> uvp{142,114,183};
    constexpr std::array<int,18> btree{0,2,-1,4,-2,6,8,12,-3,10,-5,-6,-4,14,-7,16,-8,-9};
    constexpr std::array<std::uint8_t,4> whole_to_sub{0,2,3,1};
    std::vector<std::uint8_t> above(std::size_t(out.mb_width)*4,0);
    for(unsigned y=0;y<out.mb_height;++y){
        std::array<std::uint8_t,4> left{};
        for(unsigned x=0;x<out.mb_width;++x){
            Vp8Macroblock mb;
            if(out.header.segmented&&out.header.update_map){
                const auto& p=out.header.segment_prob;
                const bool high=rd.read(p[0]);
                mb.segment=static_cast<std::uint8_t>((high?2:0)+unsigned(rd.read(p[high?2:1])));
            }
            mb.skip=out.use_skip&&rd.read(out.skip_probability);
            const unsigned mode=read_tree(rd,ytree,yp);
            mb.y=static_cast<Vp8Mode>(mode);
            if(mode==4){
                for(unsigned sy=0;sy<4;++sy)for(unsigned sx=0;sx<4;++sx){
                    const auto a=above[4*x+sx],l=left[sy];
                    const auto start=(unsigned(a)*10+l)*9;
                    std::array<std::uint8_t,9> p{};
                    for(unsigned k=0;k<9;++k)p[k]=vp8_tables::subblock_probabilities[start+k];
                    const auto v=static_cast<std::uint8_t>(read_tree(rd,btree,p));
                    mb.subblock[sy*4+sx]=v;
                    above[4*x+sx]=left[sy]=v;
                }
            }else{
                const auto v=whole_to_sub[mode];
                mb.subblock.fill(v);
                for(unsigned k=0;k<4;++k)above[4*x+k]=left[k]=v;
            }
            mb.uv=static_cast<Vp8Mode>(read_tree(rd,uvtree,uvp));
            out.macroblocks.push_back(mb);
        }
    }
    return out;
}
}
