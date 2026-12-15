#include "webp_canvas.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
constexpr std::uint64_t budget=256u*1024u*1024u;
// WebPAnimDecoder-compatible fixed-point source-over on straight BGRA.
// Arithmetic compatibility reference (BSD libwebp, anim_decode.c);
// implementation uses byte channels and a single retained canvas.
void composite(std::uint8_t* dst,const std::uint8_t* src) noexcept{
    const unsigned a=src[3];
    if(a==0)return;
    if(a==255){std::copy_n(src,4,dst);return;}
    const unsigned remain=unsigned(dst[3])*(256-a)/256;
    const unsigned total=a+remain;
    const unsigned reciprocal=16777216u/total;
    for(unsigned c=0;c<3;++c){
        const unsigned weighted=unsigned(src[c])*a+unsigned(dst[c])*remain;
        dst[c]=static_cast<std::uint8_t>(std::uint64_t(weighted)*reciprocal/16777216u);
    }
    dst[3]=static_cast<std::uint8_t>(total);
}
}
WebpCanvas::WebpCanvas(unsigned w,unsigned h){
    if(!w||!h||std::uint64_t(w)*h>budget/4)throw std::runtime_error("WebP canvas geometry");
    canvas_={w,h,std::vector<std::uint8_t>(std::size_t(w)*h*4)};
}
void WebpCanvas::reset() noexcept{
    std::fill(canvas_.pixels.begin(),canvas_.pixels.end(),std::uint8_t{0});
    first_=true;pending_=false;independent_=false;x_=y_=w_=h_=0;
}
const Image& WebpCanvas::show(const WebpAnimationFrame& f){
    const unsigned w=f.image.width,h=f.image.height;
    if(!w||!h||f.x>canvas_.width||f.y>canvas_.height||
       w>canvas_.width-f.x||h>canvas_.height-f.y||
       f.image.pixels.size()!=std::size_t(w)*h*4)
        throw std::runtime_error("WebP canvas frame bounds");
    const bool full=w==canvas_.width&&h==canvas_.height;
    const bool fresh=first_||(full&&(f.no_blend||!f.alpha_hint))||
        (pending_&&(independent_||(w_==canvas_.width&&h_==canvas_.height)));
    if(fresh)std::fill(canvas_.pixels.begin(),canvas_.pixels.end(),std::uint8_t{0});
    else if(pending_)for(unsigned y=0;y<h_;++y)
        std::fill_n(canvas_.pixels.data()+4*(std::size_t(y_+y)*canvas_.width+x_),
                    std::size_t(w_)*4,std::uint8_t{0});
    for(unsigned y=0;y<h;++y){
        const auto cy=f.y+y;
        auto* dst=canvas_.pixels.data()+4*(std::size_t(cy)*canvas_.width+f.x);
        const auto* src=f.image.pixels.data()+4*std::size_t(y)*w;
        if(fresh||f.no_blend){std::copy_n(src,std::size_t(w)*4,dst);continue;}
        for(unsigned x=0;x<w;++x){
            const auto cx=f.x+x;
            // In the previous disposed rectangle use source directly,
            // retaining hidden RGB exactly like the reference decoder.
            if(pending_&&cx>=x_&&cx-x_<w_&&cy>=y_&&cy-y_<h_)
                std::copy_n(src+4*x,4,dst+4*x);
            else composite(dst+4*x,src+4*x);
        }
    }
    first_=false;independent_=fresh;pending_=f.dispose_background;
    x_=f.x;y_=f.y;w_=w;h_=h;
    return canvas_;
}
}
