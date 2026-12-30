#include "av1_tile_layout.hpp"
#include <algorithm>
#include <bit>
namespace cpv {
namespace {
class Reader {
    std::span<const std::uint8_t> data;
    std::size_t pos;
public:
    Reader(std::span<const std::uint8_t> d,std::size_t p):data(d),pos(p){
        if(d.empty()||d.size()>256u*1024u*1024u||p>d.size()*8)throw std::runtime_error("AV1 tile payload bounds");
    }
    unsigned get(unsigned n){
        if(n>32||n>data.size()*8-pos)throw std::runtime_error("AV1 truncated tile info");
        unsigned v=0;for(unsigned i=0;i<n;++i,++pos)v=(v<<1)|((data[pos/8]>>(7-pos%8))&1u);return v;
    }
    unsigned ns(unsigned n){
        if(!n)throw std::runtime_error("AV1 invalid ns range");
        const unsigned w=std::bit_width(n),m=(1u<<w)-n;
        const unsigned v=get(w-1);
        return v<m?v:((v<<1)-m+get(1));
    }
    std::size_t position()const{return pos;}
};
unsigned ceil_log(unsigned n){return n<=1?0:std::bit_width(n-1);}
unsigned log_ratio(unsigned unit,unsigned n){return ceil_log((n+unit-1)/unit);}
unsigned increment(Reader& r,unsigned min,unsigned max){
    if(min>max)throw std::runtime_error("AV1 impossible tile grid");
    while(min<max&&r.get(1))++min;
    return min;
}
void add(std::vector<unsigned>& a,unsigned v){
    if(a.size()>=64)throw std::runtime_error("AV1 tile grid exceeds 64");
    a.push_back(v);
}
}
Av1TileLayout parse_av1_tile_layout(std::span<const std::uint8_t> payload,const Av1Sequence& seq,const Av1FramePrefix& frame){
    if(seq.sb128>1||!frame.mi_cols||!frame.mi_rows||frame.mi_cols>16384||frame.mi_rows>16384||
       !frame.width||!frame.height||frame.width>65536||frame.height>65536||
       frame.mi_cols!=2*((frame.width+7)/8)||frame.mi_rows!=2*((frame.height+7)/8))
        throw std::runtime_error("AV1 tile geometry context");
    Reader r(payload,frame.tile_info_bit_offset);Av1TileLayout a;
    const unsigned shift=seq.sb128?5:4,unit=1u<<shift,sb=unit*4;
    a.sb_cols=(frame.mi_cols+unit-1)/unit;a.sb_rows=(frame.mi_rows+unit-1)/unit;
    const unsigned max_width=4096/sb,max_area=(4096u*2304u)/(sb*sb),area=a.sb_cols*a.sb_rows;
    const unsigned min_cols=log_ratio(max_width,a.sb_cols),max_cols=ceil_log(std::min(a.sb_cols,64u)),max_rows=ceil_log(std::min(a.sb_rows,64u));
    const unsigned min_tiles=std::max(min_cols,log_ratio(max_area,area));
    a.uniform=r.get(1);
    if(a.uniform){
        a.cols_log2=increment(r,min_cols,max_cols);
        const unsigned cw=(a.sb_cols+(1u<<a.cols_log2)-1)>>a.cols_log2;
        for(unsigned x=0;x<a.sb_cols;x+=cw)add(a.col_starts,x*unit);
        a.rows_log2=increment(r,min_tiles>a.cols_log2?min_tiles-a.cols_log2:0,max_rows);
        const unsigned rh=(a.sb_rows+(1u<<a.rows_log2)-1)>>a.rows_log2;
        for(unsigned y=0;y<a.sb_rows;y+=rh)add(a.row_starts,y*unit);
    }else{
        unsigned widest=0;
        for(unsigned x=0;x<a.sb_cols;){
            add(a.col_starts,x*unit);
            const unsigned w=r.ns(std::min(a.sb_cols-x,max_width))+1;
            widest=std::max(widest,w);x+=w;
        }
        a.cols_log2=ceil_log(static_cast<unsigned>(a.col_starts.size()));
        const unsigned budget=min_tiles?area>>(min_tiles+1):area;
        const unsigned max_height=std::max(budget/widest,1u);
        for(unsigned y=0;y<a.sb_rows;){
            add(a.row_starts,y*unit);
            y+=r.ns(std::min(a.sb_rows-y,max_height))+1;
        }
        a.rows_log2=ceil_log(static_cast<unsigned>(a.row_starts.size()));
    }
    const auto count=a.col_starts.size()*a.row_starts.size();
    if(count==0||count>4096)throw std::runtime_error("AV1 tile count");
    if(a.cols_log2+a.rows_log2){
        a.context_id=r.get(a.cols_log2+a.rows_log2);
        if(a.context_id>=count)throw std::runtime_error("AV1 context tile ID outside actual grid");
        a.size_bytes=r.get(2)+1;
    }
    a.col_starts.push_back(frame.mi_cols);a.row_starts.push_back(frame.mi_rows);
    a.quant_bit_offset=r.position();return a;
}
}
