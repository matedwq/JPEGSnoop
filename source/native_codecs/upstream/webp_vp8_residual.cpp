#include "webp_vp8.hpp"
#include "webp_vp8_tables.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* why){throw std::runtime_error(why);}
constexpr std::array<unsigned,16> band{0,1,2,3,6,4,5,6,6,6,6,6,6,6,6,7};
constexpr std::array<unsigned,16> zigzag{0,1,4,8,5,2,3,6,9,12,13,10,7,11,14,15};
constexpr unsigned bases[]{5,7,11,19,35,67};
constexpr unsigned extra_count[]{1,2,3,4,5,11};
constexpr unsigned extra_prob[6][11]{
    {159},{165,145},{173,148,140},{176,155,140,135},
    {180,157,141,134,130},{254,254,243,230,196,177,153,140,133,130,129}};
unsigned magnitude(Vp8Bool& rd,const std::uint8_t* p){
    if(!rd.read(p[2]))return 1;
    if(!rd.read(p[3])){
        if(!rd.read(p[4]))return 2;
        return rd.read(p[5])?4:3;
    }
    unsigned cat;
    if(!rd.read(p[6]))cat=rd.read(p[7])?1:0;
    else if(!rd.read(p[8]))cat=rd.read(p[9])?3:2;
    else cat=rd.read(p[10])?5:4;
    unsigned value=0;
    for(unsigned i=0;i<extra_count[cat];++i)value=2*value+unsigned(rd.read(extra_prob[cat][i]));
    return bases[cat]+value;
}
bool block(Vp8Bool& rd,const Vp8KeyframeModes& f,Vp8Coefficients& dst,unsigned type,unsigned context,unsigned first){
    bool nonzero=false,after_zero=false;
    for(unsigned n=first;n<16;++n){
        const auto* p=f.coefficient_probabilities.data()+((type*8+band[n])*3+context)*11;
        if(!after_zero&&!rd.read(p[0]))break;
        if(!rd.read(p[1])){
            after_zero=true;context=0;continue;
        }
        const unsigned mag=magnitude(rd,p);
        dst[zigzag[n]]=static_cast<std::int16_t>(rd.read()?-static_cast<int>(mag):static_cast<int>(mag));
        nonzero=true;after_zero=false;context=mag==1?1:2;
    }
    return nonzero;
}
struct Context {
    std::array<bool,4> y{};
    std::array<bool,2> u{},v{};
    bool y2{};
};
}
Vp8QuantMatrix vp8_quant_matrix(const Vp8Header& h,unsigned segment){
    if(segment>=4)fail("VP8 segment index");
    int q=static_cast<int>(h.quantizer);
    if(h.segmented)q=(h.absolute?0:q)+h.segment_quant[segment];
    auto dc=[](int n,int hi=127){return unsigned(vp8_tables::dc_quant[std::clamp(n,0,hi)]);};
    auto ac=[](int n){return unsigned(vp8_tables::ac_quant[std::clamp(n,0,127)]);};
    const auto& d=h.quant_delta;
    return {dc(q+d[0]),ac(q),2*dc(q+d[1]),std::max(8u,ac(q+d[2])*155/100),
            dc(q+d[3],117),ac(q+d[4])};
}
std::array<std::int32_t,16> vp8_dequantize(const Vp8Coefficients& b,unsigned dc,unsigned ac){
    if(dc>314||ac>440)fail("VP8 quant multiplier");
    std::array<std::int32_t,16> out{};
    for(unsigned i=0;i<16;++i)out[i]=std::int32_t(b[i])*static_cast<std::int32_t>(i?ac:dc);
    return out;
}
Vp8ResidualFrame read_vp8_residuals(std::span<const std::uint8_t> payload){
    Vp8ResidualFrame f;
    f.modes=read_vp8_modes(payload);
    const auto count=f.modes.macroblocks.size();
    // Temporary full-frame coefficient store; later row reconstruction can reduce it.
    if(count>256u*1024u*1024u/sizeof(Vp8Residual))fail("VP8 residual storage budget");
    f.residuals.resize(count);
    for(unsigned i=0;i<4;++i)f.quant[i]=vp8_quant_matrix(f.modes.header,i);
    std::vector<std::optional<Vp8Bool>> parts;
    for(const auto& p:f.modes.header.coefficients){
        if(p.size)parts.emplace_back(Vp8Bool(payload.subspan(p.offset,p.size)));
        else parts.emplace_back(std::nullopt);
    }
    std::vector<Context> above(f.modes.mb_width);
    for(unsigned my=0;my<f.modes.mb_height;++my){
        Context left;
        auto& partition=parts[my%parts.size()];
        for(unsigned mx=0;mx<f.modes.mb_width;++mx){
            const auto index=std::size_t(my)*f.modes.mb_width+mx;
            const auto& mb=f.modes.macroblocks[index];
            auto& top=above[mx];auto& dst=f.residuals[index];
            dst.has_y2=mb.y!=Vp8Mode::blocks;
            if(mb.skip){
                left.y.fill(false);top.y.fill(false);
                left.u.fill(false);top.u.fill(false);
                left.v.fill(false);top.v.fill(false);
                if(dst.has_y2)left.y2=top.y2=false;
                continue;
            }
            if(!partition)fail("VP8 missing coefficient partition");
            auto& rd=*partition;
            if(dst.has_y2)top.y2=left.y2=block(rd,f.modes,dst.blocks[0],1,unsigned(top.y2)+unsigned(left.y2),0);
            auto plane=[&](auto& l,auto& a,unsigned type,unsigned first,unsigned start){
                const unsigned n=static_cast<unsigned>(l.size());
                for(unsigned y=0;y<n;++y)for(unsigned x=0;x<n;++x){
                    const bool nz=block(rd,f.modes,dst.blocks[start+y*n+x],type,unsigned(l[y])+unsigned(a[x]),first);
                    l[y]=a[x]=nz;
                }
            };
            plane(left.y,top.y,dst.has_y2?0:3,dst.has_y2?1:0,1);
            plane(left.u,top.u,2,0,17);
            plane(left.v,top.v,2,0,21);
        }
    }
    return f;
}
}
