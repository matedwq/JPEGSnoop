#include "hevc_sps.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
unsigned bounded(HevcBits& b,unsigned max){const auto v=b.ue();if(v>max)fail("HEVC VUI field range");return v;}
void skip(HevcBits& b,std::size_t n){while(n){const auto k=static_cast<unsigned>(std::min<std::size_t>(32,n));(void)b.read(k);n-=k;}}
HevcVui read_vui(HevcBits& b,const HevcSpsPrefix& s){
    HevcVui v;v.aspect_present=b.flag();
    if(v.aspect_present){
        v.aspect_idc=b.read(8);
        if(v.aspect_idc==255){v.sar_width=b.read(16);v.sar_height=b.read(16);}
    }
    v.overscan_present=b.flag();if(v.overscan_present)v.overscan_appropriate=b.flag();
    v.signal_present=b.flag();
    if(v.signal_present){
        v.video_format=b.read(3);v.full_range=b.flag();v.color_present=b.flag();
        if(v.color_present){v.primaries=b.read(8);v.transfer=b.read(8);v.matrix=b.read(8);}
    }
    v.chroma_location_present=b.flag();
    if(v.chroma_location_present){v.chroma_top=bounded(b,5);v.chroma_bottom=bounded(b,5);}
    v.neutral_chroma=b.flag();v.field_seq=b.flag();v.frame_field_info=b.flag();
    v.display_window=b.flag();
    if(v.display_window){
        for(auto& x:v.display_offsets)x=bounded(b,65535);
        const unsigned chroma=s.separate_plane?0:s.chroma;
        const unsigned sx=(chroma==1||chroma==2)?2:1,sy=chroma==1?2:1;
        const auto w=(std::uint64_t(v.display_offsets[0])+v.display_offsets[1])*sx;
        const auto h=(std::uint64_t(v.display_offsets[2])+v.display_offsets[3])*sy;
        if(w>=s.display_width||h>=s.display_height)fail("HEVC VUI display window");
    }
    v.timing=b.flag();
    if(v.timing){
        v.units_in_tick=b.read(32);v.time_scale=b.read(32);
        if(!v.units_in_tick||!v.time_scale)fail("HEVC VUI timing zero");
        v.poc_proportional=b.flag();if(v.poc_proportional)v.ticks_minus1=bounded(b,0xfffffffeu);
        if(b.flag())fail("HEVC VUI HRD unsupported");
    }
    v.restriction=b.flag();
    if(v.restriction){
        v.tiles_fixed=b.flag();v.mv_over_boundaries=b.flag();v.restricted_refs=b.flag();
        v.segmentation=bounded(b,4095);v.bytes_denom=bounded(b,16);v.bits_denom=bounded(b,16);
        v.mv_horizontal=bounded(b,16);v.mv_vertical=bounded(b,16);
    }
    return v;
}
}
HevcSps parse_hevc_sps(const HevcNal& nal){
    HevcSps s;s.core=parse_hevc_sps_core(nal);
    HevcBits b(nal.rbsp);skip(b,s.core.consumed_bits);
    if(s.core.vui_present)s.vui=read_vui(b,s.core.prefix);
    s.extension_present=b.flag();
    if(s.extension_present){
        s.range_extension=b.flag();
        const bool multilayer=b.flag();
        if(b.read(6))fail("HEVC SPS extension unsupported");
        if(s.range_extension)s.range_flags=b.read(9);
        if(multilayer)(void)b.flag(); // inter_view_mv_vert_constraint_flag
    }
    b.trailing_bits();return s;
}
}
