#include "av1_intrabc_prediction.hpp"
#include <algorithm>
#include <bit>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
bool dim(unsigned n){return n>=4&&n<=128&&std::has_single_bit(n);}
bool depth_ok(unsigned d){return d==8||d==10||d==12;}
unsigned round_shift(unsigned n,unsigned sh){return sh?(n+(1u<<(sh-1)))>>sh:n;}
}
void av1_predict_intrabc_samples(unsigned depth,unsigned w,unsigned h,bool hx,bool hy,
    std::span<const std::uint16_t> src,std::size_t stride,std::span<std::uint16_t> dst){
    if(!depth_ok(depth)||!dim(w)||!dim(h)||std::max(w,h)>4*std::min(w,h)||dst.size()!=w*h)
        throw std::runtime_error("AV1 IntraBC prediction geometry");
    const unsigned sw=w+hx,sh=h+hy,mx=(1u<<depth)-1;
    if(stride<sw||src.size()<sw||(sh-1)>(src.size()-sw)/stride)
        throw std::runtime_error("AV1 IntraBC source extent");
    for(unsigned y=0;y<sh;++y)for(unsigned x=0;x<sw;++x)
        if(src[y*stride+x]>mx)throw std::runtime_error("AV1 IntraBC source sample");
    if(!hx&&!hy){
        for(unsigned y=0;y<h;++y)std::copy_n(src.begin()+y*stride,w,dst.begin()+y*w);
        return;
    }
    // Normative bilinear half-sample coefficients are 8 and 8.
    // Preserve the horizontal intermediate precision before vertical rounding.
    const unsigned bits=depth==12?2:4;
    for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
        const auto i=y*stride+x;
        unsigned v;
        if(hx){
            const auto a=round_shift(8u*(src[i]+src[i+1]),4-bits);
            v=hy?round_shift(8u*(a+round_shift(8u*(src[i+stride]+src[i+stride+1]),4-bits)),4+bits)
                :round_shift(a,bits);
        }else v=round_shift(unsigned(src[i])+src[i+stride],1);
        dst[y*w+x]=static_cast<std::uint16_t>(std::min(v,mx));
    }
}
Av1IntrabcPredictionParams av1_intrabc_prediction_params(const Av1Sequence& s,const Av1LeafPrefix& l,
    unsigned plane,unsigned x0,unsigned y0,unsigned x1,unsigned y1){
    const auto& p=l.geometry;
    if(!depth_ok(s.depth)||s.sx>1||s.sy>s.sx||plane>2||!l.modes.use_intrabc||
       (plane&&(s.mono||!l.modes.has_chroma))||p.width>32||p.height>32||
       (x0|y0|x1|y1)%4||x0>=x1||y0>=y1||x1>65536||y1>65536)
        throw std::runtime_error("AV1 IntraBC decoded mode");
    const unsigned sx=plane?s.sx:0,sy=plane?s.sy:0;
    const Av1IntrabcGeometry g{p.row,p.col,4*p.width,4*p.height,
        (y0<<sy)/4,(y1<<sy)/4,(x0<<sx)/4,(x1<<sx)/4,
        s.sb128!=0,l.modes.has_chroma!=0,s.sx!=0,s.sy!=0};
    if(!av1_intrabc_valid(g,l.displacement))throw std::runtime_error("AV1 IntraBC source constraint");
    const unsigned w=4*((p.width+sx)>>sx),h=4*((p.height+sy)>>sy);
    const unsigned x=4*(p.col>>sx),y=4*(p.row>>sy);
    // Eighth-luma-pixel vectors become integer or half-chroma samples.
    auto split=[](int v,unsigned sub){
        const int den=8<<sub;
        int q=v/den,r=v%den;
        if(r<0){--q;r+=den;}
        return std::pair{q,r!=0};
    };
    const auto [dx,hx]=split(l.displacement.col,sx);
    const auto [dy,hy]=split(l.displacement.row,sy);
    const int rx=static_cast<int>(x)+dx,ry=static_cast<int>(y)+dy;
    if(!dim(w)||!dim(h)||x<x0||y<y0||x>=x1||y>=y1||
       rx<static_cast<int>(x0)||ry<static_cast<int>(y0)||
       rx+static_cast<int>(w+hx)>static_cast<int>(x1)||
       ry+static_cast<int>(h+hy)>static_cast<int>(y1))
        throw std::runtime_error("AV1 IntraBC plane source bounds");
    return {x,y,w,h,static_cast<unsigned>(rx),static_cast<unsigned>(ry),hx,hy};
}
void av1_predict_decoded_intrabc(const Av1PredictionPlane& p,const Av1Sequence& s,
    const Av1LeafPrefix& l,unsigned plane,std::span<std::uint16_t> dst){
    if(!p.width||!p.height||(p.width|p.height)%4||p.stride<p.width||
       p.height>p.pixels.size()/p.stride||p.height/4>p.ready.size()/(p.width/4)||
       p.tile_x1>p.width||p.tile_y1>p.height)
        throw std::runtime_error("AV1 IntraBC raster bounds");
    const auto a=av1_intrabc_prediction_params(s,l,plane,p.tile_x0,p.tile_y0,p.tile_x1,p.tile_y1);
    const unsigned last_x=(a.source_x+a.w+a.half_x-1)/4,last_y=(a.source_y+a.h+a.half_y-1)/4;
    for(unsigned y=a.source_y/4;y<=last_y;++y)for(unsigned x=a.source_x/4;x<=last_x;++x)
        if(!p.ready[std::size_t(y)*(p.width/4)+x])throw std::runtime_error("AV1 IntraBC unready source");
    av1_predict_intrabc_samples(s.depth,a.w,a.h,a.half_x,a.half_y,
        p.pixels.subspan(std::size_t(a.source_y)*p.stride+a.source_x),p.stride,dst);
}
}
