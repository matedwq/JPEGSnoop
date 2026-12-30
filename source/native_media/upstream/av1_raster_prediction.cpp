#include "av1_raster_prediction.hpp"
#include "decode_policy.hpp"
#include "av1_intra_prediction.hpp"
#include "av1_filter_intra.hpp"
#include "av1_directional_prediction.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
namespace cpv {
namespace {
bool dim(unsigned n){return n==4||n==8||n==16||n==32||n==64;}
}
Av1RasterPredictionResult av1_predict_raster_intra(const Av1PredictionPlane& p,
    unsigned depth,unsigned x,unsigned y,unsigned w,unsigned h,unsigned coded,
    int delta,bool tr,bool bl,bool filter,bool smooth,std::span<std::uint16_t> dst){
    if((depth!=8&&depth!=10&&depth!=12)||!dim(w)||!dim(h)||
       std::max(w,h)>4*std::min(w,h)||coded>13||(coded==13&&(w>32||h>32||delta<0||delta>4))||dst.size()!=w*h)
        throw std::runtime_error("AV1 raster prediction parameters");
    if(!p.width||!p.height||(p.width|p.height|p.tile_x0|p.tile_y0|p.tile_x1|p.tile_y1|x|y)%4||
       p.stride<p.width||p.height>p.pixels.size()/p.stride||
       p.tile_x0>=p.tile_x1||p.tile_y0>=p.tile_y1||
       p.tile_x1>p.width||p.tile_y1>p.height||
       x<p.tile_x0||x>=p.tile_x1||y<p.tile_y0||y>=p.tile_y1||
       p.height/4>p.ready.size()/(p.width/4)||
       (!p.saved_top.empty()&&p.saved_top.size()!=p.width))
        throw std::runtime_error("AV1 raster prediction plane");
    const bool ht=y>p.tile_y0,hl=x>p.tile_x0;
    const unsigned aw=std::min(w,p.tile_x1-x),ah=std::min(h,p.tile_y1-y);
    // Filter Intra uses only the nominal edges, even when extension
    // permissions are set. Do not read unneeded reconstructed cells.
    const unsigned nt=ht?std::min(tr&&coded!=13?2*w:w,p.tile_x1-x):0;
    const unsigned nl=hl?std::min(bl&&coded!=13?2*h:h,p.tile_y1-y):0;
    auto ready=[&](unsigned px,unsigned py){
        if(!p.ready[std::size_t(py/4)*(p.width/4)+px/4])
            throw std::runtime_error("AV1 raster prediction reference not reconstructed");
    };
    auto get=[&](unsigned px,unsigned py){
        ready(px,py);
        return p.pixels[std::size_t(py)*p.stride+px];
    };
    auto get_top=[&](unsigned px){
        ready(px,y-1);
        return p.saved_top.empty()?p.pixels[std::size_t(y-1)*p.stride+px]:p.saved_top[px];
    };
    if(!coded&&!delta&&!decode_policy.scalar){
        // DC needs only the nominal edges. Keep the readiness and range
        // checks on permitted extension samples and the corner as well.
        unsigned used=0,sum=0,mask=ht&&hl?get_top(x-1):0;
        auto add=[&](unsigned count,unsigned nominal,auto load){
            if(!count)return;
            const auto n=std::min(count,nominal);
            for(unsigned i=0;i<n;++i){
                auto value=load(i);
                sum+=value;mask|=value;
            }
            if(n<nominal)sum+=(nominal-n)*load(n-1);
            for(unsigned i=n;i<count;++i)mask|=load(i);
            used+=nominal;
        };
        add(nt,w,[&](unsigned i){return get_top(x+i);});
        add(nl,h,[&](unsigned i){return get(x-1,y+i);});
        if(mask>>depth)throw std::runtime_error("AV1 edge sample range");
        auto dc=used?(sum+used/2)/used:1u<<(depth-1);
        std::fill(dst.begin(),dst.end(),static_cast<std::uint16_t>(dc));
        using M=Av1PreparedMode;
        return {ht?(hl?M::dc:M::dc_top):(hl?M::dc_left:M::dc_mid),0};
    }
    std::array<std::uint16_t,128> top,left;
    for(unsigned i=0;i<nt;++i)top[i]=get_top(x+i);
    for(unsigned i=0;i<nl;++i)left[i]=get(x-1,y+i);
    const auto corner=ht&&hl?get_top(x-1):std::uint16_t{};
    const auto e=av1_prepare_intra_edges(depth,w,h,coded,delta,
        std::span(top).first(nt),std::span(left).first(nl),corner,tr,bl,filter);
    using M=Av1PreparedMode;
    using B=Av1BasicPred;
    const unsigned ext=std::min(w,h);
    if(e.mode==M::filter){
        av1_predict_filter_intra(depth,w,h,static_cast<unsigned>(e.angle),
            std::span(e.top).first(w),std::span(e.left).first(h),e.corner,dst);
    }else if(e.mode==M::zone1||e.mode==M::zone2||e.mode==M::zone3){
        const auto t=std::span(e.top).first(w+ext),l=std::span(e.left).first(h+ext);
        if(filter)av1_predict_directional_filtered(depth,w,h,e.angle,t,l,e.corner,smooth,aw,ah,dst);
        else av1_predict_directional(depth,w,h,e.angle,t,l,e.corner,dst);
    }else{
        B mode;
        switch(e.mode){
            case M::dc:mode=B::dc;break;
            case M::dc_top:mode=B::dc_top;break;
            case M::dc_left:mode=B::dc_left;break;
            case M::dc_mid:mode=B::dc_mid;break;
            case M::vertical:mode=B::vertical;break;
            case M::horizontal:mode=B::horizontal;break;
            case M::paeth:mode=B::paeth;break;
            case M::smooth:mode=B::smooth;break;
            case M::smooth_vertical:mode=B::smooth_vertical;break;
            case M::smooth_horizontal:mode=B::smooth_horizontal;break;
            default:throw std::runtime_error("AV1 raster prediction mode");
        }
        av1_predict_basic(depth,w,h,mode,std::span(e.top).first(w),std::span(e.left).first(h),e.corner,dst);
    }
    return {e.mode,e.angle};
}
Av1RasterIntraParams av1_raster_intra_params(const Av1Sequence& s,const Av1LeafPrefix& l,const Av1ResidualTx& t){
    if(t.plane>2||l.modes.use_intrabc||(t.plane?!l.tools.u.empty():!l.tools.y.empty())||
       (t.plane&&l.modes.uv_mode==13&&(t.plane==1?l.modes.alpha_u:l.modes.alpha_v)!=0))
        throw std::runtime_error("AV1 special intra prediction requires separate kernel");
    const auto e=av1_transform_edges(s,l,t);
    const int m=t.plane?l.modes.uv_mode:l.modes.y_mode;
    if(m<0||m>(t.plane?13:12))throw std::runtime_error("AV1 decoded intra mode");
    if(!t.plane&&l.tools.filter_mode>=0){
        const auto g=av1_coeff_geometry(t.size);
        if(!s.filter_intra||m!=0||l.tools.filter_mode>4||l.geometry.width>8||
           l.geometry.height>8||g.width>32||g.height>32)
            throw std::runtime_error("AV1 decoded filter intra mode");
        return {13u,l.tools.filter_mode,e.top_right,e.bottom_left,
                s.intra_edge_filter!=0,l.smooth_y};
    }
    return {static_cast<unsigned>(m==13?0:m),m==13?0:t.plane?l.modes.angle_uv:l.modes.angle_y,
            e.top_right,e.bottom_left,s.intra_edge_filter!=0,t.plane?l.smooth_uv:l.smooth_y};
}
Av1RasterPredictionResult av1_predict_decoded_intra(const Av1PredictionPlane& p,
    const Av1Sequence& s,const Av1LeafPrefix& l,const Av1ResidualTx& t,std::span<std::uint16_t> dst){
    const auto a=av1_raster_intra_params(s,l,t);
    const auto g=av1_coeff_geometry(t.size);
    if(t.col>=p.tile_x1/4||t.row>=p.tile_y1/4||
       t.visible_width!=std::min(g.width/4,p.tile_x1/4-t.col)||
       t.visible_height!=std::min(g.height/4,p.tile_y1/4-t.row))
        throw std::runtime_error("AV1 decoded intra visible extent");
    return av1_predict_raster_intra(p,s.depth,4*t.col,4*t.row,g.width,g.height,
        a.coded_mode,a.delta,a.top_right,a.bottom_left,a.filter,a.smooth,dst);
}

}
