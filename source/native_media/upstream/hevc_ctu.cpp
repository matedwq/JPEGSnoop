#include "hevc_ctu.hpp"
#include "hevc_substreams.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
HevcIntraContexts init_hevc_intra_contexts(int qp){
    auto i=[&](unsigned v){return init_hevc_cabac(v,qp);};
    return {i(153),i(200),{i(139),i(141),i(157)},i(154),i(184),i(184),i(63),
            {i(153),i(138),i(138)},{i(111),i(141)}};
}
namespace {
unsigned fixed(HevcCabac& a,unsigned n){
    unsigned v=0;while(n--)v=v*2+a.bypass();return v;
}
unsigned unary(HevcCabac& a,unsigned cap){
    unsigned v=0;while(v<cap&&a.bypass())++v;return v;
}
void sao(HevcCabac& a,HevcCabacContext& c,HevcSaoComponent& s,unsigned depth,
         const HevcSaoComponent* cb){
    s.type=cb?cb->type:(a.regular(c)?1u+unsigned(a.bypass()):0u);
    if(!s.type)return;
    const auto cap=(1u<<(std::min(depth,10u)-5))-1;
    for(auto& v:s.offsets)v=int(unary(a,cap));
    if(s.type==1){
        for(auto& v:s.offsets)if(v&&a.bypass())v=-v;
        s.band=fixed(a,5);
    }else{
        s.offsets[2]=-s.offsets[2];s.offsets[3]=-s.offsets[3];
        s.edge=cb?cb->edge:fixed(a,2);
    }
}
}
HevcFirstCtu read_hevc_ctu_prefix(HevcCabac& a,HevcIntraContexts& c,const HevcFirstCtuConfig& x,
    const HevcFirstCtu* left,const HevcFirstCtu* above,unsigned root_context){
    if(!x.width||!x.height||x.min_cb_log2<3||x.ctb_log2>6||x.min_cb_log2>x.ctb_log2||
       x.chroma>3||(x.luma_depth!=8&&x.luma_depth!=10&&x.luma_depth!=12)||
       (x.chroma&&(x.chroma_depth!=x.luma_depth))||(!x.chroma&&x.sao_chroma))
        throw std::runtime_error("HEVC first CTU configuration");
    if(root_context>2)throw std::runtime_error("HEVC root context");
    HevcFirstCtu out;
    if(x.sao_luma||x.sao_chroma){
        out.merge_left=left&&a.regular(c.sao_merge);
        out.merge_up=!out.merge_left&&above&&a.regular(c.sao_merge);
    }
    if(out.merge_left)out.sao=left->sao;
    else if(out.merge_up)out.sao=above->sao;
    else {
    if(x.sao_luma)sao(a,c.sao_type,out.sao[0],x.luma_depth,nullptr);
    if(x.sao_chroma){
        sao(a,c.sao_type,out.sao[1],x.chroma_depth,nullptr);
        sao(a,c.sao_type,out.sao[2],x.chroma_depth,&out.sao[1]);
    }
    }
    if(x.ctb_log2>x.min_cb_log2){
        const auto size=1u<<x.ctb_log2;
        out.root_split_coded=x.width>=size&&x.height>=size;
        out.root_split=out.root_split_coded?a.regular(c.split[root_context]):true;
    }
    return out;
}
HevcFirstCtu read_hevc_first_ctu(HevcCabac& a,HevcIntraContexts& c,const HevcFirstCtuConfig& x){
    return read_hevc_ctu_prefix(a,c,x,nullptr,nullptr,0);
}
HevcFirstCtu inspect_hevc_first_ctu(const HevcPicture& p,std::size_t& bits){
    if(!inspect_hevc_scope(p).initial_candidate()||p.slices.size()!=1)
        throw std::runtime_error("HEVC first CTU outside initial scope");
    const auto& s=p.slices.front();const auto& h=s.header;const auto& x=p.sps.core.prefix;
    if(!h.first||h.address||h.type!=2||s.first_ctb_ts||(!p.sps.core.sao&&(h.sao_luma||h.sao_chroma)))
        throw std::runtime_error("HEVC first CTU slice");
    const auto subsets=map_hevc_substreams(s.nal,h);
    if(subsets.size()!=1)throw std::runtime_error("HEVC first CTU subset count");
    auto ctx=init_hevc_intra_contexts(h.qp);
    const auto& sub=subsets.front();
    HevcCabac a(std::span<const std::uint8_t>(s.nal.rbsp).subspan(sub.rbsp_offset,sub.rbsp_size));
    auto out=read_hevc_first_ctu(a,ctx,{x.width,x.height,x.min_cb_log2,x.ctb_log2,x.chroma,
                                       x.luma_depth,x.chroma_depth,h.sao_luma,h.sao_chroma});
    bits=a.bits_read();return out;
}
}
