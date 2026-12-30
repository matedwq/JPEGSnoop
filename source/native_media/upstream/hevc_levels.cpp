#include "hevc_levels.hpp"
#include "hevc_substreams.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
HevcLevelContexts init_hevc_level_contexts(int qp){
    constexpr unsigned g[]={140,92,137,138,140,152,138,139,153,74,149,92,139,107,122,152,140,179,166,182,140,227,122,197},t[]={138,153,136,167,152,152};
    HevcLevelContexts c;
    for(unsigned i=0;i<c.greater1.size();++i)c.greater1[i]=init_hevc_cabac(g[i],qp);
    for(unsigned i=0;i<c.greater2.size();++i)c.greater2[i]=init_hevc_cabac(t[i],qp);
    return c;
}
unsigned read_hevc_level_remaining(HevcCabac& a,unsigned rice){
    if(rice>4)throw std::runtime_error("HEVC Rice parameter");
    unsigned p=0;
    while(a.bypass()){if(++p>18)throw std::runtime_error("HEVC Rice prefix");}
    unsigned k=rice+(p>=3?p-3:0),s=0;
    if(k>15)throw std::runtime_error("HEVC Rice suffix");
    for(unsigned j=0;j<k;++j)s=2*s+unsigned(a.bypass());
    unsigned v=(p<3?p:((1u<<(p-3))+2))*(1u<<rice)+s;
    if(v>32767)throw std::runtime_error("HEVC coefficient remainder range");
    return v;
}
HevcGroupLevels read_hevc_group_levels(HevcCabac& a,HevcLevelContexts& c,HevcLevelState& state,
    const HevcSignificantGroup& group,unsigned component,bool sign_hiding){
    const auto& ranks=group.ranks;
    if(component>2||state.greater1_state>3||group.index>=64||ranks.size()>16||
       (!group.present&&!ranks.empty()))throw std::runtime_error("HEVC level group");
    for(unsigned j=0;j<ranks.size();++j)
        if(ranks[j]/16!=group.index||(j&&ranks[j]>=ranks[j-1]))
            throw std::runtime_error("HEVC level rank");
    HevcGroupLevels out;
    if(ranks.empty())return out;
    out.levels.reserve(ranks.size());
    unsigned set=(component?4u:group.index?2u:0u)+unsigned(state.greater1_state==0);
    unsigned s=1,n=static_cast<unsigned>(ranks.size()),first=n;
    std::array<unsigned,16> base{};base.fill(1);
    for(unsigned j=0;j<std::min(n,8u);++j){
        if(a.regular(c.greater1[4*set+s])){
            base[j]=2;s=0;if(first==n)first=j;
        }else if(s&&s<3)++s;
    }
    state.greater1_state=s;
    if(first<n&&a.regular(c.greater2[set]))base[first]=3;
    out.hidden_sign=sign_hiding&&ranks.front()-ranks.back()>=4;
    std::array<bool,16> neg{};
    for(unsigned j=0;j<n-unsigned(out.hidden_sign);++j)neg[j]=a.bypass();
    unsigned rice=0,sum=0;
    for(unsigned j=0;j<n;++j){
        unsigned v=base[j];
        if(j>=8||v==(j==first?3u:2u)){
            v+=read_hevc_level_remaining(a,rice);
            if(v>(3u<<rice)&&rice<4)++rice;
        }
        sum+=v;
        if(out.hidden_sign&&j+1==n)neg[j]=(sum&1)!=0;
        if(v>32767u+unsigned(neg[j]))throw std::runtime_error("HEVC coefficient level range");
        out.levels.push_back(neg[j]?-int(v):int(v));
    }
    out.final_rice=rice;return out;
}
HevcResidual read_hevc_residual(HevcCabac& a,HevcLastContexts& last,HevcSignificanceContexts& sig,
    HevcLevelContexts& levels,unsigned log,unsigned component,HevcScan scan,bool sign_hiding){
    HevcResidual out;out.last=read_hevc_last_coeff(a,last,log,component,scan);
    auto order=hevc_coefficient_scan(log,scan);unsigned n=1u<<log;
    out.coefficients.resize(n*n);HevcLevelState state;
    (void)read_hevc_significance(a,sig,out.last,[&](const HevcSignificantGroup& group,HevcCabac&){
        auto v=read_hevc_group_levels(a,levels,state,group,component,sign_hiding);
        ++out.groups;out.nonzero+=static_cast<unsigned>(v.levels.size());out.hidden_signs+=unsigned(v.hidden_sign);
        for(unsigned j=0;j<v.levels.size();++j){auto p=order[group.ranks[j]];out.coefficients[p.y*n+p.x]=v.levels[j];}
        return true;
    });
    return out;
}
std::optional<HevcResidual> inspect_hevc_first_residual(const HevcPicture& p,std::size_t& bits){
    if(!inspect_hevc_scope(p).initial_candidate()||p.slices.size()!=1)throw std::runtime_error("HEVC first coefficient scope");
    const auto& s=p.slices.front();const auto& h=s.header;const auto& x=p.sps.core.prefix;
    if(!h.first||h.address||h.type!=2||s.first_ctb_ts||(!p.sps.core.sao&&(h.sao_luma||h.sao_chroma)))
        throw std::runtime_error("HEVC first coefficient slice");
    auto sub=map_hevc_substreams(s.nal,h);if(sub.size()!=1)throw std::runtime_error("HEVC coefficient subset");
    HevcCabac a(std::span<const std::uint8_t>(s.nal.rbsp).subspan(sub[0].rbsp_offset,sub[0].rbsp_size));
    auto c=init_hevc_intra_contexts(h.qp);auto t=init_hevc_transform_contexts(h.qp);auto k=init_hevc_last_contexts(h.qp);
    HevcFirstCtuConfig ctu{x.width,x.height,x.min_cb_log2,x.ctb_log2,x.chroma,x.luma_depth,x.chroma_depth,h.sao_luma,h.sao_chroma};
    HevcTransformConfig cfg{x.min_tb_log2,x.max_tb_log2,x.intra_depth,x.chroma,x.luma_depth,p.pps.cu_qp_delta};
    auto pre=read_hevc_first_ctu(a,c,ctu);HevcQpDeltaState qp;bool found=false;std::optional<HevcResidual> result;auto sig=init_hevc_significance_contexts(h.qp);auto levels=init_hevc_level_contexts(h.qp);
    (void)read_hevc_first_cu_tree(a,c,ctu,pre,[&](const HevcIntraCu& cu,HevcCabac&,HevcIntraContexts&){
        (void)read_hevc_transform_tree(a,t,cfg,cu,qp,[&](const HevcTu& v,HevcCabac&){
            found=true;
            if(v.y_cbf){
                unsigned pu=0;if(cu.nxn){unsigned half=1u<<(cu.log2_size-1);pu=unsigned(v.x-cu.x>=half)+2*unsigned(v.y-cu.y>=half);}
                result=read_hevc_residual(a,k,sig,levels,v.log2_size,0,hevc_intra_scan_420(v.log2_size,cu.luma[pu],0),p.pps.sign_hiding);
            }else if(v.cb_cbf||v.cr_cbf)result=read_hevc_residual(a,k,sig,levels,v.chroma_log2,v.cb_cbf?1u:2u,hevc_intra_scan_420(v.chroma_log2,cu.chroma_mode,v.cb_cbf?1u:2u),p.pps.sign_hiding);
            return false;
        });return false;
    });
    if(!found)throw std::runtime_error("HEVC first coefficient missing TU");
    bits=a.bits_read();return result;
}
}
