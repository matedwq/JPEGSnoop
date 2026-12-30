#include "av1_cfl_prediction.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
namespace cpv {
namespace {
bool shape(unsigned w,unsigned h){
    auto dim=[](unsigned n){return n==4||n==8||n==16||n==32;};
    return dim(w)&&dim(h)&&std::max(w,h)<=4*std::min(w,h);
}
bool valid_depth(unsigned d){return d==8||d==10||d==12;}
}
void av1_cfl_ac(unsigned d,unsigned sx,unsigned sy,unsigned w,unsigned h,
    unsigned vw,unsigned vh,std::span<const std::uint16_t> y,std::size_t stride,
    std::span<std::int16_t> ac){
    if(!valid_depth(d)||!shape(w,h)||sx>1||sy>sx||!vw||!vh||
       vw>w||vh>h||(vw|vh)%4||ac.size()!=w*h)
        throw std::runtime_error("AV1 CfL AC geometry");
    const unsigned lw=vw<<sx,lh=vh<<sy,mx=(1u<<d)-1;
    if(stride<lw||y.size()<lw||(lh-1)>(y.size()-lw)/stride)
        throw std::runtime_error("AV1 CfL luma extent");
    for(unsigned r=0;r<lh;++r)for(unsigned c=0;c<lw;++c)
        if(y[r*stride+c]>mx)throw std::runtime_error("AV1 CfL luma sample");
    unsigned total=0;
    for(unsigned r=0;r<h;++r)for(unsigned c=0;c<w;++c){
        const unsigned yr=std::min(r,vh-1)<<sy,xc=std::min(c,vw-1)<<sx;
        unsigned sum=0;
        for(unsigned j=0;j<(1u<<sy);++j)for(unsigned i=0;i<(1u<<sx);++i)
            sum+=y[(yr+j)*stride+xc+i];
        const unsigned q3=sum<<(3-sx-sy);
        ac[r*w+c]=static_cast<std::int16_t>(q3);total+=q3;
    }
    const int mean=static_cast<int>((total+w*h/2)/(w*h));
    for(auto& v:ac)v=static_cast<std::int16_t>(static_cast<int>(v)-mean);
}
void av1_predict_cfl(unsigned d,unsigned w,unsigned h,int alpha,
    std::span<const std::int16_t> ac,std::span<const std::uint16_t> top,
    std::span<const std::uint16_t> left,std::span<std::uint16_t> dst){
    if(!valid_depth(d)||!shape(w,h)||alpha< -16||alpha>16||ac.size()!=w*h||
       dst.size()!=w*h||(!top.empty()&&top.size()!=w)||(!left.empty()&&left.size()!=h))
        throw std::runtime_error("AV1 CfL prediction geometry");
    const int mx=(1<<d)-1;
    unsigned sum=0;
    for(auto edge:{top,left})for(auto v:edge){
        if(v>mx)throw std::runtime_error("AV1 CfL chroma sample");sum+=v;
    }
    for(auto v:ac)if(v< -8*mx||v>8*mx)throw std::runtime_error("AV1 CfL AC sample");
    const unsigned count=static_cast<unsigned>(top.size()+left.size());
    const int dc=count?static_cast<int>((sum+count/2)/count):(1<<(d-1));
    for(unsigned i=0;i<w*h;++i){
        const int p=alpha*static_cast<int>(ac[i]);
        const int delta=p<0?-((-p+32)/64):(p+32)/64;
        dst[i]=static_cast<std::uint16_t>(std::clamp(dc+delta,0,mx));
    }
}
Av1CflParams av1_cfl_params(const Av1Sequence& s,const Av1LeafPrefix& l,const Av1ResidualTx& t){
    const auto& p=l.geometry;
    if(t.plane<1||t.plane>2||s.mono||s.sx>1||s.sy>s.sx||!l.modes.has_chroma||
       l.modes.use_intrabc||l.modes.uv_mode!=13||!l.tools.u.empty()||!l.tools.v.empty()||
       !valid_depth(s.depth)||p.width>16||p.height>16)
        throw std::runtime_error("AV1 decoded CfL mode");
    (void)av1_transform_edges(s,l,t);
    const auto g=av1_coeff_geometry(t.size),y=av1_coeff_geometry(l.tx.size);
    const unsigned w=4*((p.width+s.sx)>>s.sx),h=4*((p.height+s.sy)>>s.sy);
    const unsigned cw=(p.visible_width+s.sx)>>s.sx,ch=(p.visible_height+s.sy)>>s.sy;
    const unsigned tw=y.width/4,th=y.height/4;
    const unsigned vw=4*((((cw<<s.sx)+tw-1)/tw*tw)>>s.sx);
    const unsigned vh=4*((((ch<<s.sy)+th-1)/th*th)>>s.sy);
    const int alpha=t.plane==1?l.modes.alpha_u:l.modes.alpha_v;
    if(!shape(w,h)||g.width!=w||g.height!=h||t.block_width!=w||t.block_height!=h||
       t.col!=(p.col>>s.sx)||t.row!=(p.row>>s.sy)||!vw||!vh||vw>w||vh>h||
       l.tx.width!=y.width||l.tx.height!=y.height||!alpha||alpha< -16||alpha>16)
        throw std::runtime_error("AV1 decoded CfL geometry");
    return {4*t.col,4*t.row,w,h,vw,vh,alpha};
}
namespace {
void validate_plane(const Av1PredictionPlane& p){
    if(!p.width||!p.height||(p.width|p.height|p.tile_x0|p.tile_y0|p.tile_x1|p.tile_y1)%4||
       p.stride<p.width||p.height>p.pixels.size()/p.stride||
       p.height/4>p.ready.size()/(p.width/4)||p.tile_x0>=p.tile_x1||
       p.tile_y0>=p.tile_y1||p.tile_x1>p.width||p.tile_y1>p.height||
       (!p.saved_top.empty()&&p.saved_top.size()!=p.width))
        throw std::runtime_error("AV1 CfL raster plane");
}
void need_ready(const Av1PredictionPlane& p,unsigned x,unsigned y){
    if(x>=p.width||y>=p.height||!p.ready[std::size_t(y/4)*(p.width/4)+x/4])
        throw std::runtime_error("AV1 CfL reference not reconstructed");
}
}
void av1_predict_decoded_cfl(const Av1PredictionPlane& y,const Av1PredictionPlane& uv,
    const Av1Sequence& s,const Av1LeafPrefix& l,const Av1ResidualTx& t,
    std::span<std::int16_t> ac,std::span<std::uint16_t> dst){
    const auto a=av1_cfl_params(s,l,t);
    validate_plane(y);validate_plane(uv);
    const auto x=a.x,cy=a.y;
    if(x<uv.tile_x0||x>=uv.tile_x1||cy<uv.tile_y0||cy>=uv.tile_y1||
       y.tile_x0!=(uv.tile_x0<<s.sx)||y.tile_y0!=(uv.tile_y0<<s.sy)||
       y.tile_x1!=(uv.tile_x1<<s.sx)||y.tile_y1!=(uv.tile_y1<<s.sy)||
       ac.size()!=a.w*a.h||dst.size()!=a.w*a.h)
        throw std::runtime_error("AV1 CfL raster bounds");
    const unsigned lx=x<<s.sx,ly=cy<<s.sy,lw=a.vw<<s.sx,lh=a.vh<<s.sy;
    if(lx>=y.width||ly>=y.height||lw>y.width-lx||lh>y.height-ly)
        throw std::runtime_error("AV1 CfL luma raster extent");
    for(unsigned j=0;j<lh;j+=4)for(unsigned i=0;i<lw;i+=4)need_ready(y,lx+i,ly+j);
    const unsigned aw=std::min(a.w,uv.tile_x1-x),ah=std::min(a.h,uv.tile_y1-cy);
    if(aw!=4*t.visible_width||ah!=4*t.visible_height)
        throw std::runtime_error("AV1 CfL chroma visible extent");
    const bool ht=cy>uv.tile_y0,hl=x>uv.tile_x0;
    std::array<std::uint16_t,32> top{},left{};
    if(ht)for(unsigned i=0;i<aw;++i){
        need_ready(uv,x+i,cy-1);
        top[i]=uv.saved_top.empty()?uv.pixels[std::size_t(cy-1)*uv.stride+x+i]:uv.saved_top[x+i];
    }
    if(hl)for(unsigned i=0;i<ah;++i){
        need_ready(uv,x-1,cy+i);
        left[i]=uv.pixels[std::size_t(cy+i)*uv.stride+x-1];
    }
    const auto e=av1_prepare_intra_edges(s.depth,a.w,a.h,0,0,
        std::span(top).first(ht?aw:0),std::span(left).first(hl?ah:0),0,false,false,false);
    av1_cfl_ac(s.depth,s.sx,s.sy,a.w,a.h,a.vw,a.vh,
        y.pixels.subspan(std::size_t(ly)*y.stride+lx),y.stride,ac);
    av1_predict_cfl(s.depth,a.w,a.h,a.alpha,ac,
        std::span(e.top).first(ht?a.w:0),std::span(e.left).first(hl?a.h:0),dst);
}
}
