#include "hevc_coeff.hpp"
#include "hevc_substreams.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
void check_log(unsigned log){if(log<2||log>5)throw std::runtime_error("HEVC coefficient size");}
void check_scan(unsigned log,HevcScan scan){
    check_log(log);
    if(unsigned(scan)>2||(log>3&&scan!=HevcScan::diagonal))throw std::runtime_error("HEVC coefficient scan");
}
std::vector<HevcCoeffPos> square(unsigned n,HevcScan scan){
    std::vector<HevcCoeffPos> out;out.reserve(n*n);
    if(scan==HevcScan::diagonal){
        for(unsigned s=0;s<2*n-1;++s)
            for(unsigned x=s<n?0:s-n+1;x<n&&x<=s;++x)out.push_back({x,s-x});
    }else for(unsigned j=0;j<n;++j)for(unsigned i=0;i<n;++i)
        out.push_back(scan==HevcScan::horizontal?HevcCoeffPos{i,j}:HevcCoeffPos{j,i});
    return out;
}
unsigned suffix(HevcCabac& a,unsigned p){
    unsigned v=0;if(p>=4)for(unsigned n=(p>>1)-1;n;--n)v=2*v+a.bypass();return v;
}
unsigned coordinate(unsigned p,unsigned s){return p<4?p:((2+(p&1))<<((p>>1)-1))+s;}
}
HevcLastContexts init_hevc_last_contexts(int qp){
    constexpr unsigned v[18]={110,110,124,125,140,153,125,127,140,109,111,143,127,111,79,108,123,63};
    HevcLastContexts c;
    for(unsigned i=0;i<18;++i)c.x[i]=c.y[i]=init_hevc_cabac(v[i],qp);
    return c;
}
HevcScan hevc_intra_scan(unsigned log,unsigned mode){
    check_log(log);if(mode>34)throw std::runtime_error("HEVC coefficient intra mode");
    if(log<=3){
        if(mode>=6&&mode<=14)return HevcScan::vertical;
        if(mode>=22&&mode<=30)return HevcScan::horizontal;
    }
    return HevcScan::diagonal;
}
HevcScan hevc_intra_scan_420(unsigned log,unsigned mode,unsigned component){
    check_log(log);
    if(component>2||(component&&log==5)||mode>34)throw std::runtime_error("HEVC intra scan component");
    if(component&&log>=3)return HevcScan::diagonal;
    return hevc_intra_scan(log,mode);
}
unsigned hevc_last_context_index(unsigned log,unsigned component,unsigned bin){
    check_log(log);
    if(component>2||bin>=2*log-1)throw std::runtime_error("HEVC coefficient context");
    unsigned offset=component?15:3*(log-2)+((log-1)>>2);
    unsigned shift=component?log-2:(log+1)>>2;
    return offset+(bin>>shift);
}
std::span<const HevcCoeffPos> hevc_coefficient_scan(unsigned log,HevcScan scan){
    check_scan(log,scan);
    // Last position, significance and levels all use the same eight orders.
    // Keep them immutable and shared across pictures and decoding threads.
    static const auto orders=[]{
        std::array<std::array<std::vector<HevcCoeffPos>,3>,4> tables;
        for(unsigned i=0;i<4;++i)for(unsigned j=0;j<(i<2?3u:1u);++j){
            const auto mode=static_cast<HevcScan>(j);
            const auto groups=square(1u<<i,mode),inner=square(4,mode);
            auto& out=tables[i][j];
            out.reserve(groups.size()*inner.size());
            for(auto g:groups)for(auto p:inner)out.push_back({4*g.x+p.x,4*g.y+p.y});
        }
        return tables;
    }();
    return orders[log-2][unsigned(scan)];
}
HevcLastCoeff read_hevc_last_coeff(HevcCabac& a,HevcLastContexts& c,unsigned log,unsigned component,HevcScan scan){
    check_scan(log,scan);(void)hevc_last_context_index(log,component,0);
    HevcLastCoeff out;out.log2_size=log;out.component=component;out.scan=scan;
    auto prefix=[&](auto& ctx){
        unsigned p=0;while(p<2*log-1&&a.regular(ctx[hevc_last_context_index(log,component,p)]))++p;
        return p;
    };
    out.x_prefix=prefix(c.x);out.y_prefix=prefix(c.y);
    out.x_suffix=suffix(a,out.x_prefix);out.y_suffix=suffix(a,out.y_prefix);
    out.pos={coordinate(out.x_prefix,out.x_suffix),coordinate(out.y_prefix,out.y_suffix)};
    if(scan==HevcScan::vertical)std::swap(out.pos.x,out.pos.y);
    auto order=hevc_coefficient_scan(log,scan);auto it=std::find(order.begin(),order.end(),out.pos);
    if(it==order.end())throw std::runtime_error("HEVC coefficient position");
    out.scan_index=static_cast<unsigned>(it-order.begin());out.group_index=out.scan_index/16;
    return out;
}
std::optional<HevcLastCoeff> inspect_hevc_first_last_coeff(const HevcPicture& p,std::size_t& bits){
    if(!inspect_hevc_scope(p).initial_candidate()||p.slices.size()!=1)throw std::runtime_error("HEVC first coefficient scope");
    const auto& s=p.slices.front();const auto& h=s.header;const auto& x=p.sps.core.prefix;
    if(!h.first||h.address||h.type!=2||s.first_ctb_ts||(!p.sps.core.sao&&(h.sao_luma||h.sao_chroma)))
        throw std::runtime_error("HEVC first coefficient slice");
    auto sub=map_hevc_substreams(s.nal,h);if(sub.size()!=1)throw std::runtime_error("HEVC coefficient subset");
    HevcCabac a(std::span<const std::uint8_t>(s.nal.rbsp).subspan(sub[0].rbsp_offset,sub[0].rbsp_size));
    auto c=init_hevc_intra_contexts(h.qp);auto t=init_hevc_transform_contexts(h.qp);auto k=init_hevc_last_contexts(h.qp);
    HevcFirstCtuConfig ctu{x.width,x.height,x.min_cb_log2,x.ctb_log2,x.chroma,x.luma_depth,x.chroma_depth,h.sao_luma,h.sao_chroma};
    HevcTransformConfig cfg{x.min_tb_log2,x.max_tb_log2,x.intra_depth,x.chroma,x.luma_depth,p.pps.cu_qp_delta};
    auto pre=read_hevc_first_ctu(a,c,ctu);HevcQpDeltaState qp;bool found=false;std::optional<HevcLastCoeff> out;
    (void)read_hevc_first_cu_tree(a,c,ctu,pre,[&](const HevcIntraCu& cu,HevcCabac&,HevcIntraContexts&){
        (void)read_hevc_transform_tree(a,t,cfg,cu,qp,[&](const HevcTu& v,HevcCabac&){
            found=true;
            if(v.y_cbf){
                unsigned pu=0;if(cu.nxn){unsigned half=1u<<(cu.log2_size-1);pu=unsigned(v.x-cu.x>=half)+2*unsigned(v.y-cu.y>=half);}
                out=read_hevc_last_coeff(a,k,v.log2_size,0,hevc_intra_scan_420(v.log2_size,cu.luma[pu],0));
            }else if(v.cb_cbf||v.cr_cbf)out=read_hevc_last_coeff(a,k,v.chroma_log2,v.cb_cbf?1u:2u,hevc_intra_scan_420(v.chroma_log2,cu.chroma_mode,v.cb_cbf?1u:2u));
            return false;
        });return false;
    });
    if(!found)throw std::runtime_error("HEVC first coefficient missing TU");
    bits=a.bits_read();return out;
}
}
