#include "hevc_substreams.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
bool signals(const HevcProfile& p,unsigned id){
    return p.idc==id||(p.compatibility&(std::uint32_t{1}<<(31-id)));
}
}
std::vector<HevcSubstream> map_hevc_substreams(const HevcNal& n,const HevcIdrSlice& s){
    if((n.type!=19&&n.type!=20&&n.type!=21&&n.type>1)||n.rbsp.empty()||n.rbsp.size()>64u*1024u*1024u||
       n.prevention_offsets.size()>4u*1024u*1024u||s.entry_sizes_ebsp.size()>65535)
        fail("HEVC subset arguments/budget");
    const auto end=n.rbsp.size()+n.prevention_offsets.size();
    std::size_t previous=0;bool first=true;
    for(auto pos:n.prevention_offsets){
        if(pos<2||pos>=end||(!first&&pos<=previous))fail("HEVC subset EPB order/range");
        previous=pos;first=false;
    }
    auto rb=[&](std::size_t e){
        const auto skipped=static_cast<std::size_t>(std::lower_bound(n.prevention_offsets.begin(),n.prevention_offsets.end(),e)-n.prevention_offsets.begin());
        if(skipped>e)fail("HEVC subset EPB range");
        return e-skipped;
    };
    std::size_t e=s.data_ebsp_offset,r=s.data_rbsp_offset;
    if(e>=end||r>=n.rbsp.size()||rb(e)!=r)fail("HEVC subset header offsets");
    std::vector<HevcSubstream> out;out.reserve(s.entry_sizes_ebsp.size()+1);
    auto append=[&](std::size_t next){
        const auto nr=rb(next);
        if(next<=e||nr<=r||nr>n.rbsp.size())fail("HEVC empty subset");
        out.push_back({e,next-e,r,nr-r});e=next;r=nr;
    };
    for(auto len:s.entry_sizes_ebsp){
        if(!len||len>=end-e)fail("HEVC subset entry range");
        append(e+static_cast<std::size_t>(len));
    }
    append(end);
    return out;
}
bool hevc_intra_supported(const HevcPicture& p) noexcept{
    const auto& x=p.sps.core.prefix;
    if(x.separate_plane||x.chroma>3||
       (x.luma_depth!=8&&x.luma_depth!=10&&x.luma_depth!=12)||
       (x.chroma&&x.luma_depth!=x.chroma_depth)||p.slices.empty())return false;
    unsigned flags=inspect_hevc_scope(p).deferred_flags;
    // RExt still requires every individual tool to be implemented.
    if(!x.ptl.general.space&&signals(x.ptl.general,4))
        flags&=~unsigned(scope_profile|scope_sample);
    if(x.chroma==2&&p.sps.core.scaling_enabled)flags&=~unsigned(scope_scaling);
    if(p.pps.tiles&&p.pps.wpp)return false;
    const auto& a=p.slices.front().header;
    for(const auto& s:p.slices){
        const auto& b=s.header;
        if(b.type!=2||a.cb_delta!=b.cb_delta||a.cr_delta!=b.cr_delta||
           a.deblock_disabled!=b.deblock_disabled||a.beta_div2!=b.beta_div2||a.tc_div2!=b.tc_div2||
           a.sao_luma!=b.sao_luma||a.sao_chroma!=b.sao_chroma)return false;
    }
    return !(flags&~unsigned(scope_bypass|scope_transform_skip|scope_tiles|scope_multi_slice|scope_wpp));
}
HevcDecodeScope inspect_hevc_scope(const HevcPicture& p) noexcept{
    const auto& s=p.sps.core;const auto& x=s.prefix;const auto& q=p.pps;
    HevcDecodeScope out;auto& f=out.deferred_flags;
    if(!x.separate_plane&&x.chroma==1&&x.luma_depth==x.chroma_depth){
        if(x.luma_depth==8)out.sample=HevcSampleClass::yuv420_8;
        if(x.luma_depth==10)out.sample=HevcSampleClass::yuv420_10;
    }else if(!x.separate_plane&&x.chroma==0){
        if(x.luma_depth==8)out.sample=HevcSampleClass::mono8;
        if(x.luma_depth==10)out.sample=HevcSampleClass::mono10;
    }
    if(out.sample==HevcSampleClass::outside)f|=scope_sample;
    const auto& pr=x.ptl.general;
    const bool mono=x.chroma==0;
    // Main/Main10/Main Still Picture family; monochrome RExt is a separate target.
    // Compatibility signaling alone is not proof of profile conformance.
    // Narrow Main10 Intra RExt subset independently qualified on 24 real
    // original libheif/x265 files. Match the observed PTL signature rather
    // than admitting all RExt streams. All tool/slice/sample gates below remain.
    const bool main10_intra=out.sample==HevcSampleClass::yuv420_10&&
        pr.idc==4&&pr.compatibility==0x08000000u&&pr.constraints==0x9db800000000ULL;
    const bool profile=mono?signals(pr,4):signals(pr,2)||(x.luma_depth==8&&(signals(pr,1)||signals(pr,3)))||main10_intra;
    if(pr.space||!profile)f|=scope_profile;
    if(x.sublayers!=1||p.vps.prefix.sublayers!=1||p.vps.prefix.layers!=1)f|=scope_sublayers;
    if(s.pcm)f|=scope_pcm;
    if((s.scaling_enabled&&out.sample==HevcSampleClass::outside)||
       (!s.scaling_enabled&&(s.scaling_present||q.scaling_present)))f|=scope_scaling;
    if(q.transform_skip)f|=scope_transform_skip;
    if(q.transquant_bypass)f|=scope_bypass;
    if(p.sps.range_flags||q.cross_component||q.chroma_qp_list||q.sao_luma_scale||q.sao_chroma_scale||q.transform_skip_log2!=2)f|=scope_range_tools;
    if(q.tiles)f|=scope_tiles;
    // One independent I slice, one entropy substream per CTU row.
    if(q.wpp&&(q.tiles||p.slices.size()!=1||!p.ctb_width||!p.ctb_height||
       p.slices.front().header.entry_sizes_ebsp.size()!=p.ctb_height-1))f|=scope_wpp;
    if(p.slices.size()!=1)f|=scope_multi_slice;
    if(p.sps.vui&&p.sps.vui->field_seq)f|=scope_field;
    return out;
}
}
