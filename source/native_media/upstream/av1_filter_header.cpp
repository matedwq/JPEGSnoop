#include "av1_filter_header.hpp"
#include <bit>
#include <algorithm>
namespace cpv {
namespace {
class Reader {
    std::span<const std::uint8_t> bytes_;
    std::size_t bit_;
public:
    Reader(std::span<const std::uint8_t> bytes,std::size_t bit):bytes_(bytes),bit_(bit){
        if(bytes.empty()||bytes.size()>256u*1024u*1024u||bit>bytes.size()*8)throw std::runtime_error("AV1 filter payload bounds");
    }
    unsigned take(unsigned n){
        if(n>16||n>bytes_.size()*8-bit_)throw std::runtime_error("AV1 truncated filter header");
        unsigned v=0;for(unsigned i=0;i<n;++i,++bit_)v=(v<<1)|((bytes_[bit_/8]>>(7-bit_%8))&1u);
        return v;
    }
    // AV1 section 5.9.24. Signed subexponential code around the
    // corresponding global parameter in the primary reference.
    int parameter(int reference,unsigned range){
        unsigned n=2*range+1,base=0,v=0;
        for(unsigned i=0;;++i){
            unsigned bits=i?i+2:3,step=1u<<bits;
            if(n<=base+3*step){
                auto left=n-base;
                unsigned k=std::bit_width(left)-1;
                auto low=take(k),split=(2u<<k)-left;
                v=base+(low<split?low:2*low-split+take(1));
                break;
            }
            if(!take(1)){v=base+take(bits);break;}
            base+=step;
        }
        unsigned r=std::clamp(reference,-int(range),int(range))+range;
        auto unfold=[&](unsigned p){return v>2*p?v:(v&1)?p-(v+1)/2:p+v/2;};
        return int(2*r<=n?unfold(r):n-1-unfold(n-1-r))-int(range);
    }
    int signed7(){const auto v=take(7);return static_cast<int>(v)-(v&64u?128:0);}
    unsigned secondary(){const auto v=take(2);return v==3?4:v;}
    std::size_t position()const noexcept{return bit_;}
};
}
Av1FilterHeader parse_av1_filter_header(std::span<const std::uint8_t> payload,const Av1Sequence& seq,const Av1FramePrefix& frame,const Av1Quantization& quant,bool inter,bool skip_allowed,const Av1FilterHeader* previous,bool high_precision){
    if(frame.frame_type||!frame.show_frame||frame.show_existing||frame.primary_ref!=7)
        throw Av1FrameUnsupported("AV1 filter header requires independent displayed keyframe");
    if(seq.mono>1||seq.sx>1||seq.sy>1||seq.sb128>1||seq.cdef>1||seq.restoration>1||
       frame.intrabc>1||quant.coded_lossless>1||quant.all_lossless>quant.coded_lossless||
       !frame.width||frame.width>frame.upscaled_width||
       quant.all_lossless!=unsigned(quant.coded_lossless&&frame.width==frame.upscaled_width)||
       quant.filter_bit_offset<frame.tile_info_bit_offset)
        throw std::runtime_error("AV1 invalid filter context");
    Reader b(payload,quant.filter_bit_offset);Av1FilterHeader out;
    const unsigned planes=seq.mono?1:3;
    if(!quant.coded_lossless&&!frame.intrabc){
        out.levels[0]=b.take(6);out.levels[1]=b.take(6);
        if(planes==3&&(out.levels[0]||out.levels[1])){
            out.levels[2]=b.take(6);out.levels[3]=b.take(6);
        }
        out.sharpness=b.take(3);out.delta_enabled=b.take(1);
        if(out.delta_enabled)out.delta_update=b.take(1);
        if(out.delta_update){
            for(unsigned i=0;i<out.ref_delta.size();++i){
                out.ref_update[i]=b.take(1);
                if(out.ref_update[i])out.ref_delta[i]=b.signed7();
            }
            for(unsigned i=0;i<out.mode_delta.size();++i){
                out.mode_update[i]=b.take(1);
                if(out.mode_update[i])out.mode_delta[i]=b.signed7();
            }
        }
    }
    if(!quant.coded_lossless&&!frame.intrabc&&seq.cdef){
        out.cdef_damping=b.take(2)+3;out.cdef_bits=b.take(2);
        for(unsigned i=0;i<(1u<<out.cdef_bits);++i){
            out.cdef_y_primary[i]=b.take(4);out.cdef_y_secondary[i]=b.secondary();
            if(planes==3){out.cdef_uv_primary[i]=b.take(4);out.cdef_uv_secondary[i]=b.secondary();}
        }
    }
    if(!quant.all_lossless&&!frame.intrabc&&seq.restoration){
        bool any=false,chroma=false;
        for(unsigned i=0;i<planes;++i){
            out.restoration_type[i]=b.take(2);
            if(out.restoration_type[i]){any=true;chroma=chroma||i>0;}
        }
        if(any){
            out.restoration_shift=b.take(1);
            if(seq.sb128)++out.restoration_shift;
            else if(out.restoration_shift)out.restoration_shift+=b.take(1);
            if(seq.sx&&seq.sy&&chroma)out.restoration_uv_shift=b.take(1);
            out.restoration_size[0]=64u<<out.restoration_shift;
            out.restoration_size[1]=out.restoration_size[2]=out.restoration_size[0]>>out.restoration_uv_shift;
        }
    }
    out.tx_mode=quant.coded_lossless?0:1+b.take(1);
    if(inter){
        out.compound=b.take(1);
        out.skip_mode=out.compound&&skip_allowed&&b.take(1);
        if(!frame.error_resilient&&seq.warped_motion)out.warped_motion=b.take(1);
    }
    out.reduced_tx_set=b.take(1);
    if(inter)for(unsigned i=0;i<7;++i)if(b.take(1)){
        auto& model=out.global[i];
        model.type=b.take(1)?2:b.take(1)?1:3;
        auto& p=model.params;
        auto read=[&](unsigned j){
            unsigned precision=j>=2?15:model.type==1?2+high_precision:6;
            unsigned magnitude=j<2&&model.type==1?8+high_precision:12;
            int center=(j==2||j==5)?65536:0;
            int old=previous?previous->global[i].params[j]:center;
            int diff=b.parameter((old-center)>>(16-precision),1u<<magnitude);
            p[j]=center+diff*(1<<(16-precision));
        };
        if(model.type>=2){
            read(2);read(3);
            if(model.type==3){read(4);read(5);}
            else{p[4]=-p[3];p[5]=p[2];}
        }
        read(0);read(1);
    }
    out.grain_bit_offset=b.position();
    return out;
}
}
