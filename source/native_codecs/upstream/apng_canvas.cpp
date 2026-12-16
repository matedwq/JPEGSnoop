#include "apng_canvas.hpp"
#include "asset_pack.hpp"
#include <algorithm>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
using Byte=std::uint8_t;
void over(Byte* d,const Byte* s) noexcept{
    const unsigned sa=s[3],da=d[3];
    if(!sa)return;
    if(sa==255||!da){std::copy_n(s,4,d);return;}
    const unsigned sw=sa*255,dw=da*(255-sa),den=sw+dw;
    for(unsigned k=0;k<3;++k)d[k]=static_cast<Byte>((unsigned(s[k])*sw+unsigned(d[k])*dw+den/2)/den);
    d[3]=static_cast<Byte>((den+127)/255);
}
}
ApngCanvas::ApngCanvas(std::uint32_t w,std::uint32_t h){
    if(!w||!h||std::uint64_t(w)*h>pack::limit/4)throw std::runtime_error("APNG canvas dimensions");
    canvas_={w,h,std::vector<Byte>(std::size_t(w)*h*4)};
}
void ApngCanvas::dispose() noexcept{
    if(pending_!=ApngDispose::none){
        for(std::uint32_t y=0;y<h_;++y){
            auto* row=canvas_.pixels.data()+(std::size_t(y_+y)*canvas_.width+x_)*4;
            if(pending_==ApngDispose::background)std::fill_n(row,std::size_t(w_)*4,Byte{0});
            else std::copy_n(previous_.data()+std::size_t(y)*w_*4,std::size_t(w_)*4,row);
        }
    }
    pending_=ApngDispose::none;previous_.clear();
}
void ApngCanvas::reset() noexcept{
    std::fill(canvas_.pixels.begin(),canvas_.pixels.end(),Byte{0});
    pending_=ApngDispose::none;previous_.clear();x_=y_=w_=h_=0;
}
const Image& ApngCanvas::show(const ApngFrame& f){
    const auto w=f.image.width,h=f.image.height;
    if(!w||!h||f.x>canvas_.width||f.y>canvas_.height||w>canvas_.width-f.x||h>canvas_.height-f.y||
       f.image.pixels.size()!=std::size_t(w)*h*4||
       static_cast<unsigned>(f.dispose)>2||static_cast<unsigned>(f.blend)>1)
        throw std::runtime_error("APNG canvas frame");
    // Reserve new PREVIOUS storage before changing visible state. Only the
    // affected rectangle is saved, not an additional full canvas per frame.
    std::vector<Byte> next;
    if(f.dispose==ApngDispose::previous)next.resize(std::size_t(w)*h*4);
    dispose();
    for(std::uint32_t y=0;y<h;++y){
        auto* dst=canvas_.pixels.data()+(std::size_t(f.y+y)*canvas_.width+f.x)*4;
        const auto* src=f.image.pixels.data()+std::size_t(y)*w*4;
        if(!next.empty())std::copy_n(dst,std::size_t(w)*4,next.data()+std::size_t(y)*w*4);
        if(f.blend==ApngBlend::source)std::copy_n(src,std::size_t(w)*4,dst);
        else for(std::uint32_t x=0;x<w;++x)over(dst+std::size_t(x)*4,src+std::size_t(x)*4);
    }
    x_=f.x;y_=f.y;w_=w;h_=h;pending_=f.dispose;previous_=std::move(next);
    return canvas_;
}
}
