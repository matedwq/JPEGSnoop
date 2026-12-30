#include "hevc_significance.hpp"
#include "hevc_substreams.hpp"
#include <stdexcept>
namespace cpv {
HevcSignificanceContexts init_hevc_significance_contexts(int qp){
    constexpr unsigned g[]={91,171,134,141},s[]={111,111,125,110,110,94,124,108,124,107,125,141,179,153,125,107,125,141,179,153,125,107,125,141,179,153,125,140,139,182,182,152,136,152,136,153,136,139,111,136,139,111};
    HevcSignificanceContexts c;
    for(unsigned i=0;i<c.group.size();++i)c.group[i]=init_hevc_cabac(g[i],qp);
    for(unsigned i=0;i<c.coeff.size();++i)c.coeff[i]=init_hevc_cabac(s[i],qp);
    return c;
}
unsigned hevc_significance_context(unsigned log,unsigned comp,HevcScan scan,
    unsigned gx,unsigned gy,unsigned x,unsigned y,bool right,bool below){
    if(log<2||log>5||comp>2||unsigned(scan)>2||
       (log>3&&scan!=HevcScan::diagonal)||gx>=(1u<<(log-2))||gy>=(1u<<(log-2))||x>3||y>3)
        throw std::runtime_error("HEVC significance context geometry");
    const unsigned base=comp?27:0;
    if(log==2){
        constexpr unsigned dc[16]={0,1,4,5,2,3,4,5,6,6,8,8,7,7,8,8};
        return base+dc[4*y+x];
    }
    if(!gx&&!gy&&!x&&!y)return base;
    unsigned off=comp?(log==3?9:12):(log==3?(scan==HevcScan::diagonal?9:15):21);
    if(!comp&&(gx||gy))off+=3;
    // Local (0,0) in non-origin group uses the highest context in its set.
    unsigned local=2;
    if(x||y){
        if(right&&below)local=2;
        else if(right)local=y==0?2:y==1?1:0;
        else if(below)local=x==0?2:x==1?1:0;
        else local=x+y<3?1:0;
    }
    return base+off+local;
}
bool read_hevc_significance(HevcCabac& a,HevcSignificanceContexts& c,
    const HevcLastCoeff& last,const HevcSignificantConsumer& consume){
    auto order=hevc_coefficient_scan(last.log2_size,last.scan);
    if(!consume||last.component>2||
       last.scan_index>=order.size()||last.group_index!=last.scan_index/16||
       order[last.scan_index]!=last.pos)throw std::runtime_error("HEVC significance last position");
    const unsigned side=1u<<(last.log2_size-2);
    std::array<bool,64> flags{};
    for(int gi=int(last.group_index);gi>=0;--gi){
        unsigned base=unsigned(gi)*16;
        const auto p=order[base];unsigned gx=p.x/4,gy=p.y/4;
        bool right=gx+1<side&&flags[gy*side+gx+1],below=gy+1<side&&flags[(gy+1)*side+gx];
        HevcSignificantGroup g;g.index=unsigned(gi);g.x=gx;g.y=gy;
        g.flag_coded=g.index!=last.group_index&&g.index!=0;
        g.present=!g.flag_coded||a.regular(c.group[(last.component?2:0)+unsigned(right||below)]);
        flags[gy*side+gx]=g.present;
        if(g.present){
            g.ranks.reserve(16);
            int n=15;
            if(g.index==last.group_index){g.ranks.push_back(last.scan_index);n=int(last.scan_index%16)-1;}
            for(;n>=0;--n){
                unsigned rank=base+unsigned(n);auto v=order[rank];
                bool inferred=n==0&&g.flag_coded&&g.ranks.empty();
                if(inferred||a.regular(c.coeff[hevc_significance_context(last.log2_size,last.component,last.scan,gx,gy,v.x%4,v.y%4,right,below)])){
                    g.ranks.push_back(rank);g.inferred_dc=inferred;
                }
            }
        }
        if(!consume(g,a))return false;
    }
    return true;
}
std::optional<HevcFirstSignificance> inspect_hevc_first_significance(const HevcPicture& p,std::size_t& bits){
    if(!inspect_hevc_scope(p).initial_candidate()||p.slices.size()!=1)throw std::runtime_error("HEVC first coefficient scope");
    const auto& s=p.slices.front();const auto& h=s.header;const auto& x=p.sps.core.prefix;
    if(!h.first||h.address||h.type!=2||s.first_ctb_ts||(!p.sps.core.sao&&(h.sao_luma||h.sao_chroma)))
        throw std::runtime_error("HEVC first coefficient slice");
    auto sub=map_hevc_substreams(s.nal,h);if(sub.size()!=1)throw std::runtime_error("HEVC coefficient subset");
    HevcCabac a(std::span<const std::uint8_t>(s.nal.rbsp).subspan(sub[0].rbsp_offset,sub[0].rbsp_size));
    auto c=init_hevc_intra_contexts(h.qp);auto t=init_hevc_transform_contexts(h.qp);auto k=init_hevc_last_contexts(h.qp);
    HevcFirstCtuConfig ctu{x.width,x.height,x.min_cb_log2,x.ctb_log2,x.chroma,x.luma_depth,x.chroma_depth,h.sao_luma,h.sao_chroma};
    HevcTransformConfig cfg{x.min_tb_log2,x.max_tb_log2,x.intra_depth,x.chroma,x.luma_depth,p.pps.cu_qp_delta};
    auto pre=read_hevc_first_ctu(a,c,ctu);HevcQpDeltaState qp;bool found=false;std::optional<HevcLastCoeff> out;std::optional<HevcFirstSignificance> result;auto sig=init_hevc_significance_contexts(h.qp);
    (void)read_hevc_first_cu_tree(a,c,ctu,pre,[&](const HevcIntraCu& cu,HevcCabac&,HevcIntraContexts&){
        (void)read_hevc_transform_tree(a,t,cfg,cu,qp,[&](const HevcTu& v,HevcCabac&){
            found=true;
            if(v.y_cbf){
                unsigned pu=0;if(cu.nxn){unsigned half=1u<<(cu.log2_size-1);pu=unsigned(v.x-cu.x>=half)+2*unsigned(v.y-cu.y>=half);}
                out=read_hevc_last_coeff(a,k,v.log2_size,0,hevc_intra_scan_420(v.log2_size,cu.luma[pu],0));
            }else if(v.cb_cbf||v.cr_cbf)out=read_hevc_last_coeff(a,k,v.chroma_log2,v.cb_cbf?1u:2u,hevc_intra_scan_420(v.chroma_log2,cu.chroma_mode,v.cb_cbf?1u:2u));
            if(out)(void)read_hevc_significance(a,sig,*out,[&](const HevcSignificantGroup& g,HevcCabac&){result=HevcFirstSignificance{*out,g};return false;});
            return false;
        });return false;
    });
    if(!found)throw std::runtime_error("HEVC first coefficient missing TU");
    bits=a.bits_read();return result;
}
}
