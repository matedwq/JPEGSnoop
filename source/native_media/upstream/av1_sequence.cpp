#include "av1_sequence.hpp"
#include <cstddef>
namespace cpv {
namespace {
class Bits {
    std::span<const std::uint8_t> data_;
    std::size_t pos_{};
public:
    explicit Bits(std::span<const std::uint8_t> data):data_(data) {
        if(data.empty()||data.size()>65536)throw std::runtime_error("AV1 sequence payload budget");
    }
    unsigned get(unsigned n) {
        if(n>32||n>data_.size()*8-pos_)throw std::runtime_error("AV1 truncated sequence");
        unsigned v=0;
        for(unsigned i=0;i<n;++i,++pos_)v=(v<<1)|((data_[pos_/8]>>(7-pos_%8))&1u);
        return v;
    }
    void trailing() {
        if(get(1)!=1)throw std::runtime_error("AV1 missing trailing one");
        while(pos_<data_.size()*8)if(get(1))throw std::runtime_error("AV1 nonzero trailing bits");
    }
};
void color(Bits& b,Av1Sequence& s) {
    const bool high=b.get(1)!=0;
    s.depth=high?10u:8u;
    if(s.profile==2&&high&&b.get(1))s.depth=12;
    s.mono=s.profile==1?0:b.get(1);
    s.color_description=b.get(1);
    if(s.color_description){s.primaries=b.get(8);s.transfer=b.get(8);s.matrix=b.get(8);}
    if(s.mono){s.full_range=b.get(1);s.sx=s.sy=1;return;}
    if(s.primaries==1&&s.transfer==13&&s.matrix==0){
        if(s.profile==0||(s.profile==2&&s.depth!=12))throw std::runtime_error("AV1 RGB profile");
        s.full_range=1;
    }else{
        s.full_range=b.get(1);
        if(s.profile==0)s.sx=s.sy=1;
        else if(s.profile==2){
            s.sx=s.depth==12?b.get(1):1;
            s.sy=s.depth==12&&s.sx?b.get(1):0;
        }
        if(s.sx&&s.sy)s.chroma_position=b.get(2);
    }
    if(s.matrix==0&&(s.sx||s.sy))throw std::runtime_error("AV1 identity matrix subsampling");
    s.separate_uv_delta_q=b.get(1);
}
}
Av1Sequence parse_av1_sequence(std::span<const std::uint8_t> payload){
    return av1_layer_sequence(payload,0,0,0);
}
Av1Sequence av1_layer_sequence(std::span<const std::uint8_t> payload,unsigned point,unsigned spatial,unsigned temporal){
    if(spatial>3||temporal>7||point>31)throw Av1SequenceUnsupported("AV1 layer identifier");
    Bits b(payload);Av1Sequence s;
    s.profile=b.get(3);
    if(s.profile>2)throw Av1SequenceUnsupported("AV1 reserved profile");
    s.still_picture=b.get(1);s.reduced=b.get(1);
    if(s.reduced&&!s.still_picture)throw std::runtime_error("AV1 reduced requires still picture");
    if(s.reduced&&point)throw Av1SequenceUnsupported("AV1 reduced operating point");
    if(s.reduced)s.level=b.get(5);
    else{
        unsigned delay_bits=0;
        if(b.get(1)){
            // AV1 5.5.3. Presentation times in AVIS come from the track.
            if(!b.get(32)||!b.get(32))throw std::runtime_error("AV1 timing scale");
            const unsigned equal=b.get(1);
            if(equal){
                unsigned zeros=0;
                while(zeros<32&&!b.get(1))++zeros;
                if(zeros==32)throw std::runtime_error("AV1 equal picture interval");
                b.get(zeros);
            }
            if(b.get(1)){
                delay_bits=b.get(5)+1;
                if(!b.get(32))throw std::runtime_error("AV1 decoding tick");
                s.removal_bits=b.get(5)+1;
                const auto presentation=b.get(5)+1;
                if(!equal)s.presentation_bits=presentation;
            }
        }
        const bool delay=b.get(1)!=0;
        const auto extra=b.get(5);
        if(point>extra)throw Av1SequenceUnsupported("AV1 operating point index");
        unsigned all=0;
        for(unsigned i=0;i<=extra;++i){
            const unsigned mask=b.get(12);
            if(!i)all=mask;
            if((mask||extra) && ((mask&0x101)!=0x101 || (i && (mask&~all))))
                throw Av1SequenceUnsupported("AV1 operating point does not include base layer");
            unsigned level=b.get(5),tier=level>7?b.get(1):0;
            if(i==point){s.level=level;s.tier=tier;s.operating_mask=mask;}
            if(delay_bits && b.get(1)){
                if(!mask||((mask&(1u<<temporal))&&(mask&(256u<<spatial))))++s.model_present;
                b.get(delay_bits);b.get(delay_bits);b.get(1);
            }
            if(delay&&b.get(1)){
                const auto initial=b.get(4);
                if(i==point){s.initial_delay_present=1;s.initial_delay_minus_one=initial;}
            }
        }
    }
    s.width_bits=b.get(4)+1;s.height_bits=b.get(4)+1;
    s.max_width=b.get(s.width_bits)+1;s.max_height=b.get(s.height_bits)+1;
    if(!s.reduced)s.frame_id_present=b.get(1);
    if(s.frame_id_present){
        s.delta_frame_id_length=b.get(4)+2;
        s.frame_id_length=s.delta_frame_id_length+b.get(3)+1;
        if(s.frame_id_length>16)throw std::runtime_error("AV1 frame ID length");
    }
    s.sb128=b.get(1);s.filter_intra=b.get(1);s.intra_edge_filter=b.get(1);
    if(!s.reduced){
        s.interintra=b.get(1);s.masked_compound=b.get(1);s.warped_motion=b.get(1);
        s.dual_filter=b.get(1);s.order_hint=b.get(1);
        if(s.order_hint){s.jnt_comp=b.get(1);s.ref_frame_mvs=b.get(1);}
        s.screen_tools=b.get(1)?2:b.get(1);
        if(s.screen_tools)s.integer_mv=b.get(1)?2:b.get(1);
        if(s.order_hint)s.order_hint_bits=b.get(3)+1;
    }
    s.superres=b.get(1);s.cdef=b.get(1);s.restoration=b.get(1);
    color(b,s);s.film_grain=b.get(1);
    b.trailing();return s;
}
}
