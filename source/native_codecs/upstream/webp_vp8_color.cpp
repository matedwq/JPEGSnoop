#include "webp_vp8.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
constexpr std::size_t budget=256u*1024u*1024u;
void check(const Vp8Plane& p,unsigned w,unsigned h){
    if(p.width!=w||p.height!=h||p.stride<w||p.padded_height<h||
       p.padded_height>budget/p.stride||
       p.pixels.size()!=std::size_t(p.stride)*p.padded_height)
        throw std::runtime_error("VP8 color plane geometry");
}
// Chroma is centered in each 2x2 luma square. A single rounded
// separable bilinear sum avoids double rounding. Replicate visible edges.
int chroma(const Vp8Plane& p,unsigned x,unsigned y){
    const unsigned a=x/2,b=y/2;
    const unsigned c=x%2?std::min(a+1,p.width-1):(a?a-1:0);
    const unsigned d=y%2?std::min(b+1,p.height-1):(b?b-1:0);
    const auto i=std::size_t(b)*p.stride,j=std::size_t(d)*p.stride;
    return (9*p.pixels[i+a]+3*p.pixels[i+c]+3*p.pixels[j+a]+p.pixels[j+c]+8)/16;
}
int scaled(int value,int coefficient){return value*coefficient/256;}
std::uint8_t channel(int v){
    // Negative values clip to zero, so no signed shift is needed.
    return static_cast<std::uint8_t>(std::clamp(v,0,255*64)/64);
}
}
Image vp8_to_bgra(const Vp8Yuv& p){
    const unsigned w=p.y.width,h=p.y.height;
    if(!w||!h||w>16383||h>16383||std::size_t(w)>budget/4/h)
        throw std::runtime_error("VP8 color raster budget");
    check(p.y,w,h);check(p.u,(w+1)/2,(h+1)/2);check(p.v,(w+1)/2,(h+1)/2);
    Image result{w,h,std::vector<std::uint8_t>(std::size_t(w)*h*4)};
    for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
        const int l=scaled(p.y.pixels[std::size_t(y)*p.y.stride+x],19077);
        const int u=chroma(p.u,x,y),v=chroma(p.v,x,y);
        // Fixed-point limited-range BT.601 conversion with per-product
        // truncation, round-to-nearest bias and saturation.
        auto* dst=result.pixels.data()+4*(std::size_t(y)*w+x);
        dst[0]=channel(l+scaled(u,33050)-17685);
        dst[1]=channel(l-scaled(u,6419)-scaled(v,13320)+8708);
        dst[2]=channel(l+scaled(v,26149)-14234);
        dst[3]=255;
    }
    return result;
}
Image decode_vp8(std::span<const std::uint8_t> payload){
    return vp8_to_bgra(decode_vp8_filtered(payload));
}
}
