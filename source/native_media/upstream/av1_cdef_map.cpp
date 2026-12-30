#include "av1_cdef_map.hpp"
#include <algorithm>
#include <bit>
#include <stdexcept>
namespace cpv {
unsigned av1_cdef_adjust_primary(unsigned strength,unsigned variance){
    if(strength>240)throw std::runtime_error("AV1 CDEF strength");
    if(!variance)return 0;
    const unsigned n=variance>>6;
    const unsigned i=n?std::min(12u,static_cast<unsigned>(std::bit_width(n)-1)):0u;
    return (strength*(4+i)+8)>>4;
}
unsigned av1_cdef_chroma_direction(unsigned direction,unsigned sx,unsigned sy){
    if(direction>7||sx>1||sy>sx)throw std::runtime_error("AV1 CDEF chroma direction");
    constexpr unsigned remap[8]={7,0,2,4,5,6,6,6};
    return sx&&!sy?remap[direction]:direction;
}
Av1CdefParameters av1_cdef_parameters(const Av1CdefBlock& b,const Av1Sequence& s,
    std::span<const std::uint16_t> luma,unsigned stride,unsigned padded_height){
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||
       !stride||!padded_height||(stride|padded_height|b.x|b.y)%8||
       luma.size()!=std::size_t(stride)*padded_height||b.x>=stride||b.y>=padded_height||
       b.index>7||b.y_primary>15u*(1u<<(s.depth-8))||b.uv_primary>15u*(1u<<(s.depth-8))||
       (s.mono&&(b.uv_primary||b.uv_secondary))||
       (!b.y_primary&&!b.y_secondary&&!b.uv_primary&&!b.uv_secondary))
        throw std::runtime_error("AV1 CDEF parameters context");
    Av1CdefParameters out;
    out.edges=(b.x?1u:0u)|(b.x+8<stride?2u:0u)|(b.y?4u:0u)|(b.y+8<padded_height?8u:0u);
    for(unsigned y=0;y<8;++y)for(unsigned x=0;x<8;++x){
        const auto v=luma[std::size_t(b.y+y)*stride+b.x+x];
        if(v>=(1u<<s.depth))throw std::runtime_error("AV1 CDEF input sample");
        out.luma[y*8+x]=v;
    }
    if(b.y_primary||b.uv_primary){
        const auto d=av1_cdef_direction(out.luma,s.depth);out.direction=d.direction;out.variance=d.variance;
    }
    out.y_primary=av1_cdef_adjust_primary(b.y_primary,out.variance);
    out.y_direction=b.y_primary?out.direction:0;
    out.uv_direction=b.uv_primary?av1_cdef_chroma_direction(out.direction,s.sx,s.sy):0;
    return out;
}
Av1CdefMap::Av1CdefMap(const Av1Sequence& s,const Av1FramePrefix& f,
    const Av1Quantization& q,const Av1FilterHeader& h):s_(s),f_(f),h_(h){
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||
       s.cdef>1||f.intrabc>1||f.frame_type||q.coded_lossless>1||
       !f.width||!f.height||f.width>65536||f.height>65536||
       f.mi_cols!=2*((f.width+7)/8)||f.mi_rows!=2*((f.height+7)/8)||
       h.cdef_bits>3||h.cdef_damping<3||h.cdef_damping>6)
        throw std::runtime_error("AV1 CDEF map context");
    const auto valid=[](unsigned p,unsigned s){return p<=15&&(s==0||s==1||s==2||s==4);};
    for(unsigned i=0;i<(1u<<h.cdef_bits);++i)
        if(!valid(h.cdef_y_primary[i],h.cdef_y_secondary[i])||
           !valid(h.cdef_uv_primary[i],h.cdef_uv_secondary[i]))
            throw std::runtime_error("AV1 CDEF header strength");
    enabled_=s.cdef&&!q.coded_lossless&&!f.intrabc;
    cols_=f.mi_cols/2;rows_=f.mi_rows/2;
    if(std::uint64_t(cols_)*rows_>8ull*1024*1024)throw std::runtime_error("AV1 CDEF map budget");
    cells_.resize(std::size_t(cols_)*rows_);
}
void Av1CdefMap::add(const Av1LeafPrefix& l){
    const auto& g=l.geometry;const auto& b=l.block;
    if(finished_||g.row>=f_.mi_rows||g.col>=f_.mi_cols||!g.visible_width||!g.visible_height||
       g.visible_width>f_.mi_cols-g.col||g.visible_height>f_.mi_rows-g.row||b.skip>1||
       (enabled_&&!b.skip?(b.cdef_index<0||b.cdef_index>=int(1u<<h_.cdef_bits)):b.cdef_index!=-1))
        throw std::runtime_error("AV1 CDEF leaf");
    // Each 4x4 MI owns one bit in a 2x2 cell. Skipped leaves must not
    // overwrite the filter index supplied by a non-skipped neighbor.
    for(unsigned y=g.row;y<g.row+g.visible_height;++y)for(unsigned x=g.col;x<g.col+g.visible_width;++x){
        const auto& c=cells_[std::size_t(y/2)*cols_+x/2];
        const unsigned bit=1u<<((y&1)*2+(x&1));
        if((c.covered&bit)||(enabled_&&!b.skip&&c.index>=0&&c.index!=b.cdef_index))
            throw std::runtime_error("AV1 CDEF duplicate or inconsistent leaf");
    }
    for(unsigned y=g.row;y<g.row+g.visible_height;++y)for(unsigned x=g.col;x<g.col+g.visible_width;++x){
        auto& c=cells_[std::size_t(y/2)*cols_+x/2];
        const unsigned bit=1u<<((y&1)*2+(x&1));
        c.covered|=bit;
        if(enabled_&&!b.skip){c.non_skip|=bit;c.index=b.cdef_index;}
    }
}
std::vector<Av1CdefBlock> Av1CdefMap::finish(){
    if(finished_)throw std::runtime_error("AV1 CDEF map finished");
    for(const auto& c:cells_)if(c.covered!=15)throw std::runtime_error("AV1 CDEF missing leaf");
    // A 64x64 filter unit has one index, even across mixed leaf sizes.
    for(unsigned y=0;y<rows_;y+=8)for(unsigned x=0;x<cols_;x+=8){
        int index=-1;
        for(unsigned j=y;j<std::min(y+8,rows_);++j)for(unsigned i=x;i<std::min(x+8,cols_);++i){
            const auto& c=cells_[std::size_t(j)*cols_+i];if(!c.non_skip)continue;
            if(index>=0&&index!=c.index)throw std::runtime_error("AV1 CDEF filter unit index");
            index=c.index;
        }
    }
    std::vector<Av1CdefBlock> out;
    const unsigned scale=1u<<(s_.depth-8);
    for(unsigned y=0;y<rows_;++y)for(unsigned x=0;x<cols_;++x){
        const auto& c=cells_[std::size_t(y)*cols_+x];if(!c.non_skip)continue;
        const unsigned i=static_cast<unsigned>(c.index);
        const unsigned yp=h_.cdef_y_primary[i]*scale,ys=h_.cdef_y_secondary[i]*scale;
        const unsigned up=s_.mono?0:h_.cdef_uv_primary[i]*scale,us=s_.mono?0:h_.cdef_uv_secondary[i]*scale;
        if(yp||ys||up||us)out.push_back({8*x,8*y,i,yp,ys,up,us,h_.cdef_damping+s_.depth-8});
    }
    finished_=true;return out;
}
}
