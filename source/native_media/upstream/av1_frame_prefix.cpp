#include "av1_frame_prefix.hpp"
namespace cpv {
namespace {
class Reader {
    std::span<const std::uint8_t> bytes_;
    std::size_t bit_{};
public:
    explicit Reader(std::span<const std::uint8_t> bytes):bytes_(bytes){
        if(bytes.empty()||bytes.size()>256u*1024u*1024u)throw std::runtime_error("AV1 frame payload bounds");
    }
    unsigned take(unsigned n){
        if(n>32||n>bytes_.size()*8-bit_)throw std::runtime_error("AV1 truncated frame prefix");
        unsigned result=0;
        for(unsigned k=0;k<n;++k,++bit_)result=(result<<1)|((bytes_[bit_/8]>>(7-bit_%8))&1u);
        return result;
    }
    std::size_t position()const noexcept{return bit_;}
};
}
Av1FramePrefix parse_av1_frame_prefix(std::span<const std::uint8_t> payload,const Av1Sequence& seq){
    if(seq.width_bits<1||seq.width_bits>16||seq.height_bits<1||seq.height_bits>16||
       !seq.max_width||!seq.max_height||seq.max_width>(1u<<seq.width_bits)||seq.max_height>(1u<<seq.height_bits)||
       seq.screen_tools>2||seq.integer_mv>2||seq.order_hint_bits>8||
       (seq.order_hint!=(seq.order_hint_bits!=0))||
       (seq.frame_id_present&&(seq.frame_id_length<3||seq.frame_id_length>16))||
       (seq.reduced&&!seq.still_picture))
        throw std::runtime_error("AV1 invalid sequence context");
    Reader bits(payload);
    Av1FramePrefix f;
    if(!seq.reduced){
        f.show_existing=bits.take(1);
        if(f.show_existing)throw Av1FrameUnsupported("AV1 show-existing frame needs reference state");
        f.frame_type=bits.take(2);
        f.show_frame=bits.take(1);
        if(f.show_frame)bits.take(seq.presentation_bits);
        if(f.frame_type!=0||!f.show_frame)throw Av1FrameUnsupported("AV1 only displayed keyframe prefix");
    }
    // Error resilient mode and refresh all references are implicit for shown keyframes.
    f.disable_cdf=bits.take(1);
    f.screen_tools=seq.screen_tools==2?bits.take(1):seq.screen_tools;
    if(f.screen_tools)f.integer_mv_signaled=seq.integer_mv==2?bits.take(1):seq.integer_mv;
    // Intra frames force integer motion regardless of signaled value.
    if(seq.frame_id_present)f.current_frame_id=bits.take(seq.frame_id_length);
    if(!seq.reduced)f.size_override=bits.take(1);
    f.order_hint=bits.take(seq.order_hint_bits);
    if(seq.removal_bits && bits.take(1))
        for(unsigned i=0;i<seq.model_present;++i)bits.take(seq.removal_bits);
    f.upscaled_width=f.size_override?bits.take(seq.width_bits)+1:seq.max_width;
    f.height=f.size_override?bits.take(seq.height_bits)+1:seq.max_height;
    if(f.upscaled_width>seq.max_width||f.height>seq.max_height)throw std::runtime_error("AV1 frame exceeds sequence dimensions");
    if(seq.superres)f.use_superres=bits.take(1);
    if(f.use_superres)f.superres_denom=bits.take(3)+9;
    f.width=(f.upscaled_width*8+f.superres_denom/2)/f.superres_denom;
    if(!f.width)throw std::runtime_error("AV1 zero coded width");
    f.mi_cols=2*((f.width+7)/8);f.mi_rows=2*((f.height+7)/8);
    f.render_different=bits.take(1);
    f.render_width=f.render_different?bits.take(16)+1:f.upscaled_width;
    f.render_height=f.render_different?bits.take(16)+1:f.height;
    if(f.screen_tools&&f.upscaled_width==f.width)f.intrabc=bits.take(1);
    f.disable_end_cdf=seq.reduced||f.disable_cdf?1:bits.take(1);
    f.tile_info_bit_offset=bits.position();
    return f;
}
}
