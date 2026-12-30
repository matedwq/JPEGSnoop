#include "hevc_parameters.hpp"
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
unsigned bounded(HevcBits& b,unsigned max){auto v=b.ue();if(v>max)fail("HEVC parameter field range");return v;}
HevcProfile profile(HevcBits& b){
    HevcProfile p;p.space=b.read(2);p.tier=b.flag();p.idc=b.read(5);
    p.compatibility=b.read(32);auto high=b.read(16);p.constraints=(std::uint64_t(high)<<32)|b.read(32);
    return p; // constraint bits preserved, profile-dependent semantics deferred
}
std::vector<HevcOrdering> ordering(HevcBits& b,unsigned layers){
    std::vector<HevcOrdering> o(layers);const auto first=b.flag()?0u:layers-1;
    for(unsigned i=first;i<layers;++i){
        auto& x=o[i];x.buffering_minus1=bounded(b,15);x.reorder=bounded(b,x.buffering_minus1);x.latency_plus1=b.ue();
    }
    for(unsigned i=0;i<first;++i)o[i]=o[first];
    return o;
}
void header(const HevcNal& n,unsigned type){
    if(n.type!=type||n.layer_id||n.temporal_id)fail("HEVC parameter NAL header unsupported");
}
unsigned layers(HevcBits& b){auto n=b.read(3)+1;if(n>7)fail("HEVC sublayer count");return n;}
}
HevcPtl read_hevc_ptl(HevcBits& b,unsigned count){
    if(!count||count>7)fail("HEVC PTL sublayers");
    HevcPtl p;p.general=profile(b);p.level=b.read(8);
    std::array<bool,7> has_profile{},has_level{};
    for(unsigned i=0;i+1<count;++i){has_profile[i]=b.flag();has_level[i]=b.flag();}
    if(count>1)for(unsigned i=count-1;i<8;++i)if(b.read(2))fail("HEVC PTL reserved sublayer bits");
    p.sub.resize(count-1);
    for(unsigned i=0;i+1<count;++i){
        if(has_profile[i])p.sub[i].profile=profile(b);
        if(has_level[i])p.sub[i].level=b.read(8);
    }
    return p;
}
HevcVpsPrefix parse_hevc_vps_prefix(const HevcNal& nal){
    header(nal,32);HevcBits b(nal.rbsp);HevcVpsPrefix v;
    v.id=b.read(4);v.base_internal=b.flag();v.base_available=b.flag();
    v.layers=b.read(6)+1;v.sublayers=layers(b);v.nested=b.flag();
    if(b.read(16)!=65535)fail("HEVC VPS reserved bits");
    v.ptl=read_hevc_ptl(b,v.sublayers);v.ordering=ordering(b,v.sublayers);
    v.consumed_bits=b.position();return v;
}
HevcSpsPrefix parse_hevc_sps_prefix(const HevcNal& nal){
    header(nal,33);HevcBits b(nal.rbsp);HevcSpsPrefix s;
    s.vps_id=b.read(4);s.sublayers=layers(b);s.nested=b.flag();s.ptl=read_hevc_ptl(b,s.sublayers);
    s.id=bounded(b,15);s.chroma=bounded(b,3);if(s.chroma==3)s.separate_plane=b.flag();
    s.width=bounded(b,65535);s.height=bounded(b,65535);
    if(!s.width||!s.height||std::uint64_t(s.width)*s.height>67108864)fail("HEVC SPS geometry budget");
    if(b.flag()){s.left=b.ue();s.right=b.ue();s.top=b.ue();s.bottom=b.ue();}
    const unsigned chroma=s.separate_plane?0:s.chroma;
    const unsigned sx=(chroma==1||chroma==2)?2:1,sy=chroma==1?2:1;
    const auto dx=(std::uint64_t(s.left)+s.right)*sx,dy=(std::uint64_t(s.top)+s.bottom)*sy;
    if(dx>=s.width||dy>=s.height)fail("HEVC SPS conformance window");
    s.display_width=s.width-static_cast<unsigned>(dx);s.display_height=s.height-static_cast<unsigned>(dy);
    s.luma_depth=8+bounded(b,8);s.chroma_depth=8+bounded(b,8);s.poc_bits=4+bounded(b,12);
    s.ordering=ordering(b,s.sublayers);
    s.min_cb_log2=3+bounded(b,3);s.ctb_log2=s.min_cb_log2+bounded(b,3);
    if(s.ctb_log2>6||s.ctb_log2<4)fail("HEVC CTB geometry");
    s.min_tb_log2=2+bounded(b,3);s.max_tb_log2=s.min_tb_log2+bounded(b,3);
    if(s.min_tb_log2>=s.min_cb_log2||s.max_tb_log2>5||s.max_tb_log2>s.ctb_log2)fail("HEVC transform geometry");
    s.inter_depth=bounded(b,s.ctb_log2-s.min_tb_log2);s.intra_depth=bounded(b,s.ctb_log2-s.min_tb_log2);
    s.consumed_bits=b.position();return s;
}
}
