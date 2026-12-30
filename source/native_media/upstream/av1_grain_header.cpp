#include "av1_grain_header.hpp"
namespace cpv {
namespace {
class Reader {
    std::span<const std::uint8_t> d;
    std::size_t bit;
public:
    Reader(std::span<const std::uint8_t> data,std::size_t pos):d(data),bit(pos){
        if(d.empty()||d.size()>256u*1024u*1024u||bit>d.size()*8)throw std::runtime_error("AV1 grain payload bounds");
    }
    unsigned get(unsigned n){
        if(n>16||n>d.size()*8-bit)throw std::runtime_error("AV1 truncated grain header");
        unsigned v=0;for(unsigned i=0;i<n;++i,++bit)v=(v<<1)|((d[bit/8]>>(7-bit%8))&1u);return v;
    }
    std::size_t pos()const{return bit;}
    void points(std::vector<unsigned>& values,std::vector<unsigned>& scales,unsigned limit){
        const auto n=get(4);if(n>limit)throw std::runtime_error("AV1 grain point count");
        for(unsigned i=0;i<n;++i){
            auto v=get(8),s=get(8);
            if(!values.empty()&&v<=values.back())throw std::runtime_error("AV1 grain point order");
            values.push_back(v);scales.push_back(s);
        }
    }
    void coeff(std::vector<int>& out,unsigned n){
        for(unsigned i=0;i<n;++i)out.push_back(static_cast<int>(get(8))-128);
    }
};
}
Av1GrainHeader parse_av1_grain_header(std::span<const std::uint8_t> payload,const Av1Sequence& seq,const Av1FramePrefix& frame,const Av1FilterHeader& filter,unsigned obu_type,bool inter){
    if(frame.frame_type||!frame.show_frame||frame.show_existing||frame.primary_ref!=7)
        throw Av1FrameUnsupported("AV1 grain requires independent displayed keyframe");
    if((obu_type!=3&&obu_type!=6)||seq.film_grain>1||seq.mono>1||seq.sx>1||seq.sy>1||filter.grain_bit_offset<frame.tile_info_bit_offset)
        throw std::runtime_error("AV1 grain context");
    Reader b(payload,filter.grain_bit_offset);Av1GrainHeader g;
    if(seq.film_grain)g.apply=b.get(1);
    if(g.apply){
        g.seed=b.get(16);
        if(inter&&!b.get(1))g.reference=int(b.get(3));
    }
    if(g.apply&&g.reference<0){
        b.points(g.y_values,g.y_scaling,14);
        if(!seq.mono)g.chroma_from_luma=b.get(1);
        if(!seq.mono&&!g.chroma_from_luma&&!(seq.sx&&seq.sy&&g.y_values.empty())){
            b.points(g.cb_values,g.cb_scaling,10);b.points(g.cr_values,g.cr_scaling,10);
            if(seq.sx&&seq.sy&&(g.cb_values.empty()!=g.cr_values.empty()))throw std::runtime_error("AV1 420 grain chroma point presence");
        }
        g.scaling_minus8=b.get(2);g.lag=b.get(2);
        const unsigned ny=2*g.lag*(g.lag+1),nc=ny+unsigned(!g.y_values.empty());
        if(!g.y_values.empty())b.coeff(g.ar_y,ny);
        if(g.chroma_from_luma||!g.cb_values.empty())b.coeff(g.ar_cb,nc);
        if(g.chroma_from_luma||!g.cr_values.empty())b.coeff(g.ar_cr,nc);
        g.coeff_shift_minus6=b.get(2);g.scale_shift=b.get(2);
        if(!g.cb_values.empty()){g.cb_mult=b.get(8);g.cb_luma_mult=b.get(8);g.cb_offset=b.get(9);}
        if(!g.cr_values.empty()){g.cr_mult=b.get(8);g.cr_luma_mult=b.get(8);g.cr_offset=b.get(9);}
        g.overlap=b.get(1);g.clip=b.get(1);
    }
    g.syntax_end_bit=b.pos();
    if(obu_type==3){
        if(b.get(1)!=1)throw std::runtime_error("AV1 frame header missing trailing one");
        while(b.pos()<payload.size()*8)if(b.get(1))throw std::runtime_error("AV1 frame header nonzero trailing bits");
    }else{
        while(b.pos()%8)if(b.get(1))throw std::runtime_error("AV1 frame nonzero alignment");
        if(b.pos()/8>=payload.size())throw std::runtime_error("AV1 frame lacks tile payload");
    }
    g.header_bytes=b.pos()/8;return g;
}
}
