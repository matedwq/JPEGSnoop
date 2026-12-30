#include "hevc_pps.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
unsigned bound(HevcBits& b,unsigned max){auto v=b.ue();if(v>max)fail("HEVC PPS unsigned range");return v;}
int sb(HevcBits& b,int lo,int hi){auto v=b.se();if(v<lo||v>hi)fail("HEVC PPS signed range");return v;}
std::vector<unsigned> axis(HevcBits& b,unsigned size,unsigned count,bool uniform){
    if(!count||count>size)fail("HEVC PPS tile count");
    std::vector<unsigned> a;unsigned used=0;
    for(unsigned i=0;i<count;++i){
        unsigned v=0;
        if(uniform)v=static_cast<unsigned>((std::uint64_t(i+1)*size)/count-(std::uint64_t(i)*size)/count);
        else if(i+1==count)v=size-used;
        else {const unsigned max=size-used-(count-i-1);if(!max)fail("HEVC PPS tile extent");v=1+bound(b,max-1);}
        if(!v||v>size-used)fail("HEVC PPS tile extent");
        a.push_back(v);used+=v;
    }
    if(used!=size)fail("HEVC PPS tile sum");return a;
}
}
HevcPps parse_hevc_pps(const HevcNal& nal,const HevcSpsCore& sps){
    if(nal.type!=34||nal.layer_id||nal.temporal_id)fail("HEVC PPS header unsupported");
    const auto& s=sps.prefix;
    if(!s.width||!s.height||s.width>65535||s.height>65535||s.ctb_log2<4||s.ctb_log2>6||
       s.min_cb_log2<3||s.min_cb_log2>s.ctb_log2||s.luma_depth<8||s.luma_depth>16||s.chroma_depth<8||s.chroma_depth>16)
        fail("HEVC PPS SPS geometry");
    const unsigned ctb=1u<<s.ctb_log2,cw=(s.width+ctb-1)/ctb,ch=(s.height+ctb-1)/ctb,depth=s.ctb_log2-s.min_cb_log2;
    HevcBits b(nal.rbsp);HevcPps p;
    p.id=bound(b,63);p.sps_id=bound(b,15);if(p.sps_id!=s.id)fail("HEVC PPS SPS linkage");
    p.dependent=b.flag();p.output_present=b.flag();p.extra_header_bits=b.read(3);
    p.sign_hiding=b.flag();p.cabac_init=b.flag();p.ref_l0_minus1=bound(b,14);p.ref_l1_minus1=bound(b,14);
    p.init_qp_minus26=sb(b,-26-6*static_cast<int>(s.luma_depth-8),25);
    p.constrained_intra=b.flag();p.transform_skip=b.flag();p.cu_qp_delta=b.flag();
    if(p.cu_qp_delta)p.qp_delta_depth=bound(b,depth);
    p.cb_offset=sb(b,-12,12);p.cr_offset=sb(b,-12,12);
    p.slice_chroma_offsets=b.flag();p.weighted_pred=b.flag();p.weighted_bipred=b.flag();p.transquant_bypass=b.flag();
    p.tiles=b.flag();p.wpp=b.flag();
    if(p.tiles){
        const auto nx=1+bound(b,std::min(19u,cw-1)),ny=1+bound(b,std::min(21u,ch-1));
        p.uniform=b.flag();p.columns=axis(b,cw,nx,p.uniform);p.rows=axis(b,ch,ny,p.uniform);
        p.across_tiles=b.flag();
    }else{p.columns={cw};p.rows={ch};}
    p.across_slices=b.flag();p.deblock_control=b.flag();
    if(p.deblock_control){
        p.deblock_override=b.flag();p.deblock_disabled=b.flag();
        if(!p.deblock_disabled){p.beta_div2=sb(b,-6,6);p.tc_div2=sb(b,-6,6);}
    }
    p.scaling_present=b.flag();
    if(p.scaling_present){
        if(!sps.scaling_enabled)fail("HEVC PPS scaling disabled in SPS");
        p.scaling=read_hevc_scaling_lists(b);
    }
    p.lists_modification=b.flag();p.parallel_merge_log2=2+bound(b,s.ctb_log2-2);
    p.slice_header_extension=b.flag();p.extension_present=b.flag();
    if(p.extension_present){
        p.range_extension=b.flag();const bool multilayer=b.flag();
        if(b.read(6))fail("HEVC PPS extension unsupported");
        if(p.range_extension){
            if(p.transform_skip)p.transform_skip_log2=2+bound(b,s.ctb_log2-2);
            p.cross_component=b.flag();p.chroma_qp_list=b.flag();
            if(p.chroma_qp_list){
                p.chroma_qp_depth=bound(b,depth);auto count=1+bound(b,5);
                for(unsigned i=0;i<count;++i)p.chroma_offsets.push_back({sb(b,-12,12),sb(b,-12,12)});
            }
            p.sao_luma_scale=bound(b,s.luma_depth>10?s.luma_depth-10:0);
            p.sao_chroma_scale=bound(b,s.chroma_depth>10?s.chroma_depth-10:0);
        }
        // Independent layer-zero pictures need no inferred
        // scaling lists, reference offsets or inter-layer colour mapping.
        if(multilayer)(void)b.flag(); // POC reset is immaterial for an isolated IDR
        if(multilayer&&(b.flag()||b.ue()||b.flag()))fail("HEVC PPS layer dependency");
    }
    b.trailing_bits();return p;
}
}
