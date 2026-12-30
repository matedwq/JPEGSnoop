#include "av1_quantization.hpp"
#include <algorithm>
namespace cpv {
namespace {
class Reader {
    std::span<const std::uint8_t> data_;
    std::size_t bit_;
public:
    Reader(std::span<const std::uint8_t> d,std::size_t b):data_(d),bit_(b){
        if(d.empty()||d.size()>256u*1024u*1024u||b>d.size()*8)throw std::runtime_error("AV1 quantization payload bounds");
    }
    unsigned get(unsigned n){
        if(n>16||n>data_.size()*8-bit_)throw std::runtime_error("AV1 truncated quantization");
        unsigned v=0;for(unsigned i=0;i<n;++i,++bit_)v=(v<<1)|((data_[bit_/8]>>(7-bit_%8))&1u);return v;
    }
    int signed_bits(unsigned n){
        const unsigned v=get(n);return static_cast<int>(v)-((v&(1u<<(n-1)))?static_cast<int>(1u<<n):0);
    }
    int delta(){return get(1)?signed_bits(7):0;}
    std::size_t position()const{return bit_;}
};
}
Av1Quantization parse_av1_quantization(std::span<const std::uint8_t> payload,const Av1Sequence& seq,const Av1FramePrefix& frame,const Av1TileLayout& tile,const Av1Quantization* previous){
    if(frame.frame_type!=0||!frame.show_frame||frame.primary_ref!=7||frame.show_existing)
        throw Av1FrameUnsupported("AV1 quantization requires independent displayed keyframe");
    if(seq.mono>1||seq.separate_uv_delta_q>1||(seq.mono&&seq.separate_uv_delta_q)||frame.intrabc>1||
       !frame.width||frame.width>frame.upscaled_width||tile.quant_bit_offset<frame.tile_info_bit_offset)
        throw std::runtime_error("AV1 quantization context");
    Reader b(payload,tile.quant_bit_offset);Av1Quantization q;
    q.base_q=b.get(8);q.y_dc=b.delta();
    if(!seq.mono){
        if(seq.separate_uv_delta_q)q.diff_uv=b.get(1);
        q.u_dc=b.delta();q.u_ac=b.delta();
        if(q.diff_uv){q.v_dc=b.delta();q.v_ac=b.delta();}
        else{q.v_dc=q.u_dc;q.v_ac=q.u_ac;}
    }
    q.using_qmatrix=b.get(1);
    if(q.using_qmatrix){
        q.qm_y=b.get(4);q.qm_u=b.get(4);q.qm_v=seq.separate_uv_delta_q?b.get(4):q.qm_u;
    }
    q.segmentation=b.get(1);
    if(q.segmentation){
        q.update_map=q.update_data=1;
        if(previous){
            q.update_map=b.get(1);
            q.temporal_update=q.update_map&&b.get(1);
            q.update_data=b.get(1);
            if(!q.update_data){
                q.feature_enabled=previous->feature_enabled;
                q.feature_data=previous->feature_data;
                q.last_active=previous->last_active;
                q.pre_skip=previous->pre_skip;
            }
        }
        constexpr unsigned widths[]{8,6,6,6,6,3,0,0};
        constexpr int limits[]{255,63,63,63,63,7,0,0};
        if(q.update_data)for(unsigned i=0;i<8;++i)for(unsigned j=0;j<8;++j){
            const unsigned k=i*8+j;
            if(!(q.feature_enabled[k]=b.get(1)))continue;
            q.last_active=i;if(j>=5)q.pre_skip=1;
            const int v=j<5?b.signed_bits(widths[j]+1):static_cast<int>(b.get(widths[j]));
            q.feature_data[k]=std::clamp(v,j<5?-limits[j]:0,limits[j]);
        }
    }
    if(q.base_q)q.delta_q_present=b.get(1);
    if(q.delta_q_present){
        q.delta_q_res=b.get(2);
        if(!frame.intrabc)q.delta_lf_present=b.get(1);
        if(q.delta_lf_present){q.delta_lf_res=b.get(2);q.delta_lf_multi=b.get(1);}
    }
    q.coded_lossless=1;
    for(unsigned i=0;i<8;++i){
        q.segment_q[i]=static_cast<unsigned>(std::clamp(static_cast<int>(q.base_q)+q.feature_data[i*8],0,255));
        q.lossless[i]=!q.segment_q[i]&&!q.y_dc&&!q.u_dc&&!q.u_ac&&!q.v_dc&&!q.v_ac;
        if(!q.lossless[i])q.coded_lossless=0;
    }
    q.all_lossless=q.coded_lossless&&frame.width==frame.upscaled_width;
    q.filter_bit_offset=b.position();return q;
}
}
