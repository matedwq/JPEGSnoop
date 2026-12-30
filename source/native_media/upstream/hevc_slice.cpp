#include "hevc_slice.hpp"
#include <bit>
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
unsigned bound(HevcBits& b,unsigned max){auto v=b.ue();if(v>max)fail("HEVC slice unsigned range");return v;}
int sb(HevcBits& b,int lo,int hi){auto v=b.se();if(v<lo||v>hi)fail("HEVC slice signed range");return v;}
}
HevcIdrSlice parse_hevc_idr_slice(const HevcNal& nal,const HevcSpsCore& sps,const HevcPps& p,bool intra_track){
    if((nal.type!=19&&nal.type!=20&&!(intra_track&&(nal.type<=1||nal.type==21)))||nal.layer_id||nal.temporal_id)fail("HEVC non-IDR or layered slice unsupported");
    const auto& s=sps.prefix;
    if(p.sps_id!=s.id||!s.width||!s.height||s.width>65535||s.height>65535||s.ctb_log2<4||s.ctb_log2>6||
        s.luma_depth<8||s.luma_depth>16||p.id>63||p.extra_header_bits>7||p.init_qp_minus26<-74||p.init_qp_minus26>25||
        p.cb_offset<-12||p.cb_offset>12||p.cr_offset<-12||p.cr_offset>12)fail("HEVC slice parameter linkage");
    const unsigned block=1u<<s.ctb_log2,cw=(s.width+block-1)/block,ch=(s.height+block-1)/block,ctbs=cw*ch;
    if(p.columns.empty()||p.rows.empty()||p.columns.size()>cw||p.rows.size()>ch)fail("HEVC slice tile geometry");
    HevcBits b(nal.rbsp);HevcIdrSlice h;
    h.first=b.flag();if(nal.type>=16)h.no_output_prior=b.flag();
    h.pps_id=bound(b,63);if(h.pps_id!=p.id)fail("HEVC slice PPS linkage");
    if(!h.first){
        if(p.dependent&&b.flag())fail("HEVC dependent slice unsupported");
        h.address=b.read(std::bit_width(ctbs-1));
        if(!h.address||h.address>=ctbs)fail("HEVC slice address");
    }
    for(unsigned i=0;i<p.extra_header_bits;++i)if(b.flag())fail("HEVC slice reserved flag");
    h.type=bound(b,2);
    const bool predictive=intra_track&&nal.type<=1&&h.type<2;
    const bool bi=h.type==0;
    bool temporal=false;
    if(h.type!=2&&!predictive)fail("HEVC non-intra slice unsupported");
    if(p.output_present)h.output=b.flag();
    if(s.separate_plane){h.colour_plane=b.read(2);if(h.colour_plane>2)fail("HEVC slice colour plane");}
    if(nal.type!=19&&nal.type!=20){
        h.poc=b.read(s.poc_bits);
        if(sps.long_term_present)fail("HEVC long-term reference syntax");
        HevcShortTerm rps;
        if(!b.flag())rps=read_hevc_slice_rps(b,sps);
        else{
            const auto count=unsigned(sps.short_term.size());
            const auto index=count>1?b.read(std::bit_width(count-1)):0u;
            if(index>=count)fail("HEVC RPS index");
            rps=sps.short_term[index];
        }
        if(predictive){
            for(auto r:rps.refs)if(r.used)h.reference_deltas.push_back(r.delta);
            if(h.reference_deltas.empty()||(h.reference_deltas.size()>1&&p.lists_modification))
                fail("HEVC track reference count");
        }
        temporal=sps.temporal_mvp&&b.flag();
    }
    if(sps.sao){h.sao_luma=b.flag();if(s.chroma&&!s.separate_plane)h.sao_chroma=b.flag();}
    if(predictive){
        const bool override_refs=b.flag();
        unsigned n0=1+(override_refs?bound(b,14):p.ref_l0_minus1);
        unsigned n1=bi?1+(override_refs?bound(b,14):p.ref_l1_minus1):0;
        if(n0>15||n1>15)fail("HEVC active reference count");
        h.active0=n0;h.active1=n1;h.temporal_mvp=temporal;
        if(bi)h.mvd_l1_zero=b.flag();
        h.b_context=bi!=(p.cabac_init&&b.flag());
        if(temporal){
            const bool from0=!bi||b.flag();
            const unsigned n=from0?n0:n1;
            if(n>1)(void)bound(b,n-1);
        }
        // L0 with one active entry uses the nearest negative reference.
        // For multiple entries, accept only proven identical predictions.
        if(!bi&&n0==1)h.reference_deltas.resize(1);
        if(bi?p.weighted_bipred:p.weighted_pred){
            const int y=int(bound(b,7)),c=s.chroma?y+sb(b,-y,7-y):0;
            unsigned flags=0;
            for(auto count:{n0,n1}){
                bool luma[15]{},chroma[15]{};
                for(unsigned i=0;i<count;++i)if((luma[i]=b.flag()))++flags;
                if(s.chroma)for(unsigned i=0;i<count;++i)if((chroma[i]=b.flag()))flags+=2;
                if(flags>24)fail("HEVC excess weight flags");
                for(unsigned i=0;i<count;++i){
                    if(!luma[i]&&!chroma[i])continue;
                    if(bi||n0!=1)fail("HEVC multi-reference weights");
                    if(luma[i])h.weights[0]={(1<<y)+sb(b,-128,127),sb(b,-128,127),unsigned(y)};
                    if(chroma[i])for(unsigned k=1;k<=2;++k){
                        const int w=(1<<c)+sb(b,-128,127);
                        const int off=sb(b,-512,511)+128-((128*w)>>c);
                        h.weights[k]={w,std::clamp(off,-128,127),unsigned(c)};
                    }
                }
            }
        }
        h.merge_candidates=5-bound(b,4);
    }
    const int initial=26+p.init_qp_minus26;
    h.qp_delta=sb(b,-6*static_cast<int>(s.luma_depth-8)-initial,51-initial);h.qp=initial+h.qp_delta;
    if(p.slice_chroma_offsets){
        h.cb_delta=sb(b,-12,12);h.cr_delta=sb(b,-12,12);
        if(p.cb_offset+h.cb_delta<-12||p.cb_offset+h.cb_delta>12||p.cr_offset+h.cr_delta<-12||p.cr_offset+h.cr_delta>12)
            fail("HEVC slice chroma offset sum");
    }
    if(p.chroma_qp_list)h.cu_chroma_qp=b.flag();
    h.deblock_disabled=p.deblock_disabled;h.beta_div2=p.beta_div2;h.tc_div2=p.tc_div2;
    if(p.deblock_override)h.deblock_override=b.flag();
    if(h.deblock_override){
        h.deblock_disabled=b.flag();
        if(!h.deblock_disabled){h.beta_div2=sb(b,-6,6);h.tc_div2=sb(b,-6,6);}
    }
    h.across_slices=p.across_slices;
    if(p.across_slices&&(h.sao_luma||h.sao_chroma||!h.deblock_disabled))h.across_slices=b.flag();
    std::uint64_t total_entries=0;
    if(p.tiles||p.wpp){
        const auto max=static_cast<unsigned>(p.wpp?p.columns.size()*ch-1:p.columns.size()*p.rows.size()-1);
        const auto n=bound(b,std::min(max,65535u));
        if(n){
            h.entry_width=1+bound(b,31);
            for(unsigned i=0;i<n;++i){
                auto v=std::uint64_t(b.read(h.entry_width))+1;
                total_entries+=v;h.entry_sizes_ebsp.push_back(v);
            }
        }
    }
    if(p.slice_header_extension){const auto n=bound(b,256);for(unsigned i=0;i<n;++i)h.extension.push_back(static_cast<std::uint8_t>(b.read(8)));}
    if(!b.flag())fail("HEVC slice alignment stop");
    while(b.position()%8)if(b.flag())fail("HEVC slice alignment zero");
    h.data_rbsp_offset=b.position()/8;
    if(h.data_rbsp_offset>=nal.rbsp.size())fail("HEVC slice missing CABAC data");
    const auto ebsp_size=nal.rbsp.size()+nal.prevention_offsets.size();
    h.data_ebsp_offset=h.data_rbsp_offset;
    std::size_t previous=0;bool first=true;
    for(auto pos:nal.prevention_offsets){
        if(pos>=ebsp_size||(!first&&pos<=previous))fail("HEVC slice EPB offsets");
        previous=pos;first=false;
        if(pos<h.data_ebsp_offset)++h.data_ebsp_offset;
    }
    if(h.data_ebsp_offset>=ebsp_size||total_entries>=ebsp_size-h.data_ebsp_offset)fail("HEVC slice entry range");
    return h;
}
}
