#include "gif_playback.hpp"
#include "asset_pack.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
using Byte=std::uint8_t;
void fill_pixels(Byte* p,std::size_t n,const std::array<Byte,4>& pixel) noexcept{
    if(pixel==std::array<Byte,4>{})std::fill_n(p,n*4,Byte{0});
    else for(std::size_t i=0;i<n;++i)std::copy_n(pixel.data(),4,p+4*i);
}
}
GifCanvas::GifCanvas(const Gif& g){
    if(g.frames.empty()||!g.width||!g.height||std::uint64_t(g.width)*g.height>pack::limit/4)
        throw std::runtime_error("GIF canvas dimensions");
    background_=g.background.value_or(Pixel{});
    // Viewer policy: a transparent first frame starts on a transparent
    // canvas; otherwise use the logical-screen global background.
    initial_=g.frames.front().transparent_index?Pixel{}:background_;
    canvas_={g.width,g.height,std::vector<Byte>(std::size_t(g.width)*g.height*4)};
    reset();
}
void GifCanvas::reset() noexcept{
    fill_pixels(canvas_.pixels.data(),canvas_.pixels.size()/4,initial_);
    pending_=GifDispose::unspecified;previous_.clear();x_=y_=w_=h_=0;
}
void GifCanvas::dispose() noexcept{
    if(pending_==GifDispose::background||pending_==GifDispose::previous){
        for(std::uint32_t y=0;y<h_;++y){
            auto* dst=canvas_.pixels.data()+(std::size_t(y_+y)*canvas_.width+x_)*4;
            if(pending_==GifDispose::background)fill_pixels(dst,w_,clear_);
            else std::copy_n(previous_.data()+std::size_t(y)*w_*4,std::size_t(w_)*4,dst);
        }
    }
    pending_=GifDispose::unspecified;previous_.clear();
}
const Image& GifCanvas::show(const GifFrame& f){
    const auto w=f.image.width,h=f.image.height;
    if(!w||!h||f.x>canvas_.width||f.y>canvas_.height||w>canvas_.width-f.x||h>canvas_.height-f.y||
       f.image.pixels.size()!=std::size_t(w)*h*4||static_cast<unsigned>(f.dispose)>3)
        throw std::runtime_error("GIF canvas frame");
    for(std::size_t i=3;i<f.image.pixels.size();i+=4)
        if(f.image.pixels[i]!=0&&f.image.pixels[i]!=255)throw std::runtime_error("GIF nonbinary alpha");
    std::vector<Byte> saved;
    if(f.dispose==GifDispose::previous)saved.resize(std::size_t(w)*h*4);
    dispose();
    for(std::uint32_t y=0;y<h;++y){
        auto* dst=canvas_.pixels.data()+(std::size_t(f.y+y)*canvas_.width+f.x)*4;
        const auto* src=f.image.pixels.data()+std::size_t(y)*w*4;
        if(!saved.empty())std::copy_n(dst,std::size_t(w)*4,saved.data()+std::size_t(y)*w*4);
        for(std::uint32_t x=0;x<w;++x)if(src[4*x+3])std::copy_n(src+4*x,4,dst+4*x);
    }
    x_=f.x;y_=f.y;w_=w;h_=h;pending_=f.dispose;
    // Transparency in a later delta frame only skips source pixels.
    // It must not turn an opaque logical screen into a transparent one.
    // Preserve the initial screen policy: transparent animations clear to
    // transparent; opaque animations restore the GLOBAL background color.
    clear_=initial_[3]==0?Pixel{}:background_;
    previous_=std::move(saved);
    return canvas_;
}
GifPlayback::GifPlayback(Gif g):gif_(std::move(g)),canvas_(gif_){
    canvas_.show(gif_.frames.front());
    // Single-frame GIF is static even with an explicit infinite loop.
    if(gif_.frames.size()==1)finished_=true;
}
std::uint32_t GifPlayback::delay_ms() const noexcept{
    // Browser-style viewer policy: 0/1 centisecond -> 100 ms, otherwise
    // preserve encoded centiseconds. Do not wait for user-input flag.
    auto cs=gif_.frames[index_].delay_cs;
    return cs<2?100u:10u*cs;
}
bool GifPlayback::advance(){
    if(finished_)return false;
    if(index_+1<gif_.frames.size()){
        canvas_.show(gif_.frames[index_+1]);++index_;return true;
    }
    if(completed_!=std::numeric_limits<std::uint64_t>::max())++completed_;
    const auto count=gif_.loop_count;
    // NETSCAPE loop count means additional repeats after the first pass.
    if(!count||(*count&&completed_>=std::uint64_t(*count)+1)){
        finished_=true;return false;
    }
    canvas_.reset();canvas_.show(gif_.frames.front());index_=0;return true;
}
}
