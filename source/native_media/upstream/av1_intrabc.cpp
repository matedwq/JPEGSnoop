#include "av1_intrabc.hpp"
#include <algorithm>
#include <bit>
namespace cpv {
namespace {
bool geometry(const Av1IntrabcGeometry& g) noexcept {
    return g.row_start<g.row_end&&g.col_start<g.col_end&&g.row_end<=16384&&g.col_end<=16384&&
        g.row>=g.row_start&&g.row<g.row_end&&g.col>=g.col_start&&g.col<g.col_end&&
        g.width>=4&&g.height>=4&&g.width<=128&&g.height<=128&&std::has_single_bit(g.width)&&std::has_single_bit(g.height)&&
        std::max(g.width,g.height)<=4*std::min(g.width,g.height);
}
bool integer(Av1Displacement v) noexcept {return v.row%8==0&&v.col%8==0;}
bool in_range(Av1Displacement v) noexcept {return v.row>-16384&&v.row<16384&&v.col>-16384&&v.col<16384;}
bool nonzero(Av1Displacement v) noexcept {return v.row||v.col;}
int component(Av1RangeDecoder& d,Av1IntrabcCdf::Component& c){
    const bool sign=d.symbol(c.sign)!=0;
    const unsigned cls=d.symbol(c.cls);
    unsigned mag=0;
    if(!cls)mag=8*(1+d.symbol(c.class0));
    else{
        unsigned offset=0;
        for(unsigned i=0;i<cls;++i)offset|=d.symbol(c.bits[i])<<i;
        mag=(1u<<(cls+3))+8*(offset+1);
    }
    return sign?-static_cast<int>(mag):static_cast<int>(mag);
}
}
Av1IntrabcStack av1_intrabc_stack(const Av1IntrabcGeometry& g,unsigned rows,unsigned cols,const Av1IntrabcLookup& lookup){
    if(!geometry(g)||!lookup||rows<g.row_end||cols<g.col_end||rows>16384||cols>16384)
        throw std::runtime_error("AV1 IntraBC stack geometry");
    const unsigned bw=g.width/4,bh=g.height/4;
    const int r=static_cast<int>(g.row),c=static_cast<int>(g.col);
    Av1IntrabcStack out;
    auto inside=[&](int y,int x){
        return y>=static_cast<int>(g.row_start)&&y<static_cast<int>(g.row_end)&&
               x>=static_cast<int>(g.col_start)&&x<static_cast<int>(g.col_end);
    };
    auto get=[&](int y,int x){
        auto n=lookup(static_cast<unsigned>(y),static_cast<unsigned>(x));
        if(n.decoded&&(!std::has_single_bit(n.width)||!std::has_single_bit(n.height)||
           n.width>32||n.height>32||std::max(n.width,n.height)>4*std::min(n.width,n.height)||
           (n.intrabc&&(!integer(n.mv)||!in_range(n.mv)||!nonzero(n.mv)))))
            throw std::runtime_error("AV1 IntraBC neighbor record");
        return n;
    };
    auto add=[&](const Av1IntrabcNeighbor& n,unsigned weight){
        if(!n.decoded||!n.intrabc)return;
        for(unsigned i=0;i<out.count;++i){
            auto& e=out.entries[i];
            if(e.mv.row==n.mv.row&&e.mv.col==n.mv.col){e.weight+=weight;return;}
        }
        if(out.count<out.entries.size())out.entries[out.count++]={n.mv,weight};
    };
    auto point=[&](int dy,int dx){
        if(inside(r+dy,c+dx))add(get(r+dy,c+dx),4);
    };
    auto scan=[&](bool row,int delta){
        int cross=0;
        if(delta< -1){
            delta+=row?r&1:c&1;
            cross=1-(row?c&1:r&1);
        }
        const unsigned extent=row?bw:bh;
        const unsigned end=std::min({extent,row?cols-g.col:rows-g.row,16u});
        for(unsigned i=0;i<end;){
            const int step=cross+static_cast<int>(i);
            const int y=r+(row?delta:step),x=c+(row?step:delta);
            if(!inside(y,x))break;
            const auto n=get(y,x);
            if(!n.decoded)throw std::runtime_error("AV1 IntraBC missing scanned neighbor");
            unsigned len=std::min(extent,row?n.width:n.height);
            if(delta< -1)len=std::max(2u,len);
            if(extent>=16)len=std::max(4u,len);
            add(n,2*len);i+=len;
        }
    };
    scan(true,-1);scan(false,-1);
    if(std::max(bw,bh)<=16)point(-1,static_cast<int>(bw));
    out.nearest=out.count;
    for(unsigned i=0;i<out.nearest;++i)out.entries[i].weight+=640;
    point(-1,-1);scan(true,-3);scan(false,-3);
    if(bh>1)scan(true,-5);
    if(bw>1)scan(false,-5);
    auto sort=[&](unsigned first,unsigned last){
        std::stable_sort(out.entries.begin()+first,out.entries.begin()+last,
                         [](const auto& a,const auto& b){return a.weight>b.weight;});
    };
    sort(0,out.nearest);sort(out.nearest,out.count);
    // Extra search can only add foreign-reference inter candidates. IntraBC
    // references INTRA_FRAME, so a keyframe has none. Unfilled entries stay zero.
    const int rb=128+static_cast<int>(g.height)*8,cb=128+static_cast<int>(g.width)*8;
    for(unsigned i=0;i<out.count;++i){
        auto& mv=out.entries[i].mv;
        mv.row=std::clamp(mv.row,-r*32-rb,(static_cast<int>(rows)-static_cast<int>(bh)-r)*32+rb);
        mv.col=std::clamp(mv.col,-c*32-cb,(static_cast<int>(cols)-static_cast<int>(bw)-c)*32+cb);
    }
    return out;
}
Av1Displacement read_av1_intrabc_difference(Av1RangeDecoder& d,Av1IntrabcCdf& c){
    const unsigned joint=d.symbol(c.joint);
    Av1Displacement out;
    if(joint&2)out.row=component(d,c.component[0]);
    if(joint&1)out.col=component(d,c.component[1]);
    return out;
}
Av1Displacement av1_intrabc_predictor(const Av1IntrabcGeometry& g,Av1Displacement nearest,Av1Displacement near){
    if(!geometry(g)||!integer(nearest)||!integer(near)||!in_range(nearest)||!in_range(near))throw std::runtime_error("AV1 IntraBC predictor context");
    if(nonzero(nearest))return nearest;
    if(nonzero(near))return near;
    const int sb=g.sb128?128:64;
    return g.row-g.row_start<static_cast<unsigned>(sb/4)?Av1Displacement{0,-8*(sb+256)}:Av1Displacement{-8*sb,0};
}
Av1Displacement av1_intrabc_add(Av1Displacement predictor,Av1Displacement difference){
    if(!integer(predictor)||!integer(difference)||!in_range(predictor))throw std::runtime_error("AV1 IntraBC integer vector");
    const auto r=static_cast<std::int64_t>(predictor.row)+difference.row,c=static_cast<std::int64_t>(predictor.col)+difference.col;
    if(r<=-16384||r>=16384||c<=-16384||c>=16384)throw std::runtime_error("AV1 IntraBC vector range");
    return {static_cast<int>(r),static_cast<int>(c)};
}
bool av1_intrabc_valid(const Av1IntrabcGeometry& g,Av1Displacement v) noexcept {
    if(!geometry(g)||!integer(v)||!in_range(v))return false;
    const int top=static_cast<int>(g.row*4)+v.row/8,left=static_cast<int>(g.col*4)+v.col/8;
    const int bottom=top+static_cast<int>(g.height),right=left+static_cast<int>(g.width);
    if(top-(g.has_chroma&&g.sy&&g.height<8?4:0)<static_cast<int>(g.row_start*4)||
       left-(g.has_chroma&&g.sx&&g.width<8?4:0)<static_cast<int>(g.col_start*4)||
       bottom>static_cast<int>(g.row_end*4)||right>static_cast<int>(g.col_end*4))return false;
    const int sb=g.sb128?128:64;
    const int active_row=static_cast<int>(g.row*4)/sb,active_col=static_cast<int>(g.col*4)/64;
    const int src_row=(bottom-1)/sb,src_col=(right-1)/64;
    const int stride=static_cast<int>((g.col_end-g.col_start+15)/16);
    if(src_row*stride+src_col>=active_row*stride+active_col-4)return false;
    return src_row<=active_row&&src_col<active_col-4+(5+int(g.sb128))*(active_row-src_row);
}
}
