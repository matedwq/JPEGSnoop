#include "webp_vp8.hpp"
#include <algorithm>
#include <cstdlib>
#include <stdexcept>
namespace cpv {
namespace {
int floor_div(int v,int d){return v>=0?v/d:-((-v+d-1)/d);}
int signed8(int v){return std::clamp(v,-128,127);}
int signed5(int v){return std::clamp(v,-16,15);}
std::uint8_t sample(int v){return static_cast<std::uint8_t>(std::clamp(v,0,255));}
void filter_sample(std::uint8_t* q,std::ptrdiff_t step,const Vp8FilterStrength& strength,bool outer,bool simple){
    // RFC 6386 section 15. p[k] and r[k] are ordered away from the edge.
    int p[4]{},r[4]{};
    const unsigned extent=simple?2:4;
    for(unsigned k=0;k<extent;++k){p[k]=q[-std::ptrdiff_t(k+1)*step];r[k]=q[std::ptrdiff_t(k)*step];}
    const int limit=static_cast<int>(strength.limit)+(outer?4:0);
    if(4*std::abs(p[0]-r[0])+std::abs(p[1]-r[1])>2*limit+1)return;
    if(!simple){
        for(unsigned k=1;k<4;++k)
            if(std::abs(p[k]-p[k-1])>int(strength.interior)||
               std::abs(r[k]-r[k-1])>int(strength.interior))return;
    }
    const bool narrow=simple||std::abs(p[1]-p[0])>int(strength.hev)||
                        std::abs(r[1]-r[0])>int(strength.hev);
    const int difference=3*(r[0]-p[0]);
    if(narrow){
        const int adjustment=difference+signed8(p[1]-r[1]);
        p[0]+=signed5(floor_div(adjustment+3,8));
        r[0]-=signed5(floor_div(adjustment+4,8));
    }else if(outer){
        const int adjustment=signed8(difference+signed8(p[1]-r[1]));
        for(unsigned k=0;k<3;++k){
            const int correction=floor_div(int(3-k)*9*adjustment+63,128);
            p[k]+=correction;r[k]-=correction;
        }
    }else{
        const int a=signed5(floor_div(difference+4,8));
        p[0]+=signed5(floor_div(difference+3,8));r[0]-=a;
        const int b=floor_div(a+1,2);p[1]+=b;r[1]-=b;
    }
    const unsigned writes=narrow?1:outer?3:2;
    for(unsigned k=0;k<writes;++k){
        q[-std::ptrdiff_t(k+1)*step]=sample(p[k]);
        q[std::ptrdiff_t(k)*step]=sample(r[k]);
    }
}
void edge(Vp8Plane& p,unsigned x,unsigned y,unsigned length,bool vertical,
          const Vp8FilterStrength& strength,bool outer,bool simple){
    auto* start=p.pixels.data()+std::size_t(y)*p.stride+x;
    const std::ptrdiff_t cross=vertical?1:p.stride,along=vertical?p.stride:1;
    for(unsigned i=0;i<length;++i)filter_sample(start+i*along,cross,strength,outer,simple);
}
void filter_block(Vp8Plane& p,unsigned x,unsigned y,unsigned n,const Vp8FilterStrength& st,bool inner,bool simple){
    if(x)edge(p,x,y,n,true,st,true,simple);
    if(inner)for(unsigned k=4;k<n;k+=4)edge(p,x+k,y,n,true,st,false,simple);
    if(y)edge(p,x,y,n,false,st,true,simple);
    if(inner)for(unsigned k=4;k<n;k+=4)edge(p,x,y+k,n,false,st,false,simple);
}
bool has_residual(const Vp8Residual& res){
    for(const auto& block:res.blocks)for(auto v:block)if(v)return true;
    return false;
}
void validate_plane(const Vp8Plane& p,unsigned w,unsigned h,unsigned stride,unsigned padded){
    if(p.width!=w||p.height!=h||p.stride!=stride||p.padded_height!=padded||
       p.pixels.size()!=std::size_t(stride)*padded)throw std::runtime_error("VP8 filter plane geometry");
}
}
Vp8FilterStrength vp8_filter_strength(const Vp8Header& h,unsigned segment,bool intra4){
    if(segment>=4||h.sharpness>7||h.filter_level>63)throw std::runtime_error("VP8 filter parameters");
    int level=static_cast<int>(h.filter_level);
    if(h.segmented)level=(h.absolute?0:level)+h.segment_filter[segment];
    if(h.filter_deltas)level+=h.ref_delta[0]+(intra4?h.mode_delta[0]:0);
    level=std::clamp(level,0,63);
    if(!level)return {};
    unsigned inside=static_cast<unsigned>(level);
    if(h.sharpness)inside=std::min(inside>>(h.sharpness>4?2:1),9-h.sharpness);
    inside=std::max(1u,inside);
    return {static_cast<unsigned>(level),inside,2*static_cast<unsigned>(level)+inside,
            level>=40?2u:level>=15?1u:0u};
}
void vp8_loop_filter(Vp8Yuv& yuv,const Vp8ResidualFrame& f){
    const auto& m=f.modes;const auto& h=m.header;
    if(!h.width||!h.height||m.mb_width!=(h.width+15)/16||m.mb_height!=(h.height+15)/16||
       m.macroblocks.size()!=std::size_t(m.mb_width)*m.mb_height||f.residuals.size()!=m.macroblocks.size())
        throw std::runtime_error("VP8 filter frame geometry");
    validate_plane(yuv.y,h.width,h.height,m.mb_width*16,m.mb_height*16);
    validate_plane(yuv.u,(h.width+1)/2,(h.height+1)/2,m.mb_width*8,m.mb_height*8);
    validate_plane(yuv.v,(h.width+1)/2,(h.height+1)/2,m.mb_width*8,m.mb_height*8);
    // libwebp still frames disable the whole filter when the frame level is zero.
    if(!h.filter_level)return;
    // Prediction has already finished on unfiltered neighbors.
    // Process each macroblock in raster order, vertical edges before horizontal.
    for(unsigned y=0;y<m.mb_height;++y)for(unsigned x=0;x<m.mb_width;++x){
        const auto i=std::size_t(y)*m.mb_width+x;
        const auto& mb=m.macroblocks[i];const bool intra4=mb.y==Vp8Mode::blocks;
        const auto st=vp8_filter_strength(h,mb.segment,intra4);
        if(!st.level)continue;
        const bool inner=intra4||(!mb.skip&&has_residual(f.residuals[i]));
        filter_block(yuv.y,x*16,y*16,16,st,inner,h.simple_filter);
        if(!h.simple_filter){
            filter_block(yuv.u,x*8,y*8,8,st,inner,false);
            filter_block(yuv.v,x*8,y*8,8,st,inner,false);
        }
    }
}
Vp8Yuv decode_vp8_filtered(std::span<const std::uint8_t> payload){
    auto frame=read_vp8_residuals(payload);
    auto yuv=reconstruct_vp8(frame);
    vp8_loop_filter(yuv,frame);
    return yuv;
}
}
