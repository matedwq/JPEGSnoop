#include "av1_coeff_signs.hpp"
#include <algorithm>
namespace cpv {
namespace {
// Identical normative DC sign defaults for all four base-Q bands.
constexpr std::uint16_t defaults[2][3]={{16000,13056,18816},{15232,12928,17280}};
unsigned golomb(Av1RangeDecoder& d){
    unsigned length=1;
    while(!d.boolean()){
        if(length==20)throw std::runtime_error("AV1 Golomb length exceeds 20");
        ++length;
    }
    return (1u<<(length-1))+d.literal(length-1)+14u;
}
} // namespace
unsigned av1_dc_sign_context(const Av1CoeffContext& c){
    // Share the plane/geometry/visible-edge validation with all_zero.
    (void)av1_all_zero_context(c);
    int sum=0;
    for(auto edge:{c.above,c.left})for(const auto& v:edge)
        sum+=v.dc==1?-1:v.dc==2?1:0;
    return sum<0?1u:sum>0?2u:0u;
}
Av1CoeffSignCdfs::Av1CoeffSignCdfs(){
    for(unsigned p=0;p<2;++p)for(unsigned c=0;c<3;++c)dc_[p][c]={defaults[p][c],32768,0};
}
Av1SignedCoefficients Av1CoeffSignCdfs::read(Av1RangeDecoder& d,const Av1CoeffContext& c,const Av1CoeffLevels& in){
    const auto g=av1_coeff_geometry(c.tx_size);
    const unsigned ctx=av1_dc_sign_context(c);
    if(in.tx_size!=c.tx_size||in.levels.size()!=g.count||in.eob>g.count)
        throw std::runtime_error("AV1 signed coefficient geometry");
    const auto scan=av1_coeff_scan(c.tx_size,in.tx_type);
    // Validate all input levels before changing any arithmetic/CDF state.
    if(in.eob&&!in.levels[scan[in.eob-1]])throw std::runtime_error("AV1 signed coefficient EOB");
    for(unsigned i=0;i<g.count;++i){
        const unsigned v=in.levels[scan[i]];
        if(v>15||(i>=in.eob&&v))throw std::runtime_error("AV1 signed coefficient level");
    }
    Av1SignedCoefficients out{c.tx_size,in.tx_type,in.eob,std::vector<std::int32_t>(g.count),{}};
    unsigned sum=0;
    for(unsigned i=0;i<in.eob;++i){
        const unsigned pos=scan[i];unsigned v=in.levels[pos];
        if(!v)continue;
        const bool neg=(i==0?d.symbol(dc_[unsigned(c.plane!=0)][ctx]):d.boolean())!=0;
        if(v==15)v=golomb(d);
        // DC category is set before the normative 20-bit magnitude mask.
        if(!pos)out.neighbor.dc=neg?1u:2u;
        v&=0xFFFFFu;
        sum=std::min(63u,sum+v);
        const auto signed_v=static_cast<std::int32_t>(v);
        out.values[pos]=neg?-signed_v:signed_v;
    }
    out.neighbor.level=sum;
    return out;
}
Av1SignedCoefficients Av1ResidualCdfs::read(Av1RangeDecoder& d,const Av1CoeffContext& c,bool reduced,bool lossless,unsigned q,unsigned y,int filter,unsigned uv){
    const auto p=read_av1_coeff_prefix(d,prefix,c,reduced,lossless,q,y,filter,uv);
    return signs.read(d,c,levels.read(d,c.tx_size,p.tx_type,c.plane,p.eob));
}
Av1SignedCoefficients Av1ResidualCdfs::read_inter(Av1RangeDecoder& d,const Av1CoeffContext& c,bool reduced,bool lossless,unsigned q,unsigned luma_type){
    if(q>255||luma_type>15)throw std::runtime_error("AV1 inter coefficient mode");
    if(prefix.all_zero(d,c))return signs.read(d,c,levels.read(d,c.tx_size,0,c.plane,0));
    unsigned type=c.plane?av1_inter_chroma_tx_type(c.tx_size,reduced,lossless,luma_type):prefix.inter_luma_type(d,c.tx_size,reduced,q);
    if(lossless)type=0;
    const unsigned eob=prefix.eob(d,c.tx_size,type,c.plane);
    return signs.read(d,c,levels.read(d,c.tx_size,type,c.plane,eob));
}
} // namespace cpv
