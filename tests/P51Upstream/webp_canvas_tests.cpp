#include "webp_canvas.hpp"
#include <algorithm>
#include <iostream>
#include <stdexcept>
namespace {
using B=std::vector<std::uint8_t>;
void check(bool ok){if(!ok)throw std::runtime_error("WebP canvas assertion");}
cpv::WebpAnimationFrame frame(unsigned x,unsigned y,unsigned w,unsigned h,
    std::array<std::uint8_t,4> p,bool dispose=false,bool replace=false){
    cpv::WebpAnimationFrame f;f.x=x;f.y=y;f.dispose_background=dispose;f.no_blend=replace;
    f.alpha_hint=p[3]!=255;f.codec=cpv::WebpCodec::vp8l;f.image={w,h,B(std::size_t(w)*h*4)};
    for(std::size_t i=0;i<f.image.pixels.size();i+=4)std::copy_n(p.data(),4,f.image.pixels.data()+i);
    return f;
}
B pixel(const cpv::Image& im,unsigned x,unsigned y){
    const auto i=4*(std::size_t(y)*im.width+x);
    return B(im.pixels.begin()+i,im.pixels.begin()+i+4);
}
}
int main(){try{
    cpv::WebpCanvas c(4,4);
    check(pixel(c.image(),0,0)==B({0,0,0,0}));
    auto f=frame(0,0,4,4,{100,100,100,128});
    c.show(f);
    auto g=frame(2,2,2,2,{200,200,200,128},true);
    c.show(g);
    check(pixel(c.image(),2,2)==B({166,166,166,192}));
    check(pixel(c.image(),0,0)==B({100,100,100,128}));
    const auto snapshot=c.image().pixels;
    auto bad=frame(4,0,2,2,{1,2,3,255});bool rejected=false;
    try{c.show(bad);}catch(const std::runtime_error&){rejected=true;}
    check(rejected&&c.image().pixels==snapshot);
    c.show(frame(0,0,2,2,{1,2,3,0},false,true));
    check(pixel(c.image(),0,0)==B({1,2,3,0}));
    check(pixel(c.image(),2,2)==B({0,0,0,0}));
    c.show(frame(0,0,2,2,{9,8,7,0}));
    check(pixel(c.image(),0,0)==B({1,2,3,0}));
    c.reset();check(pixel(c.image(),0,0)==B({0,0,0,0}));
    c.show(frame(2,2,2,2,{9,8,7,0},true));
    check(pixel(c.image(),2,2)==B({9,8,7,0}));
    c.show(frame(2,2,2,2,{6,5,4,0}));
    check(pixel(c.image(),2,2)==B({6,5,4,0}));
    check(pixel(c.image(),0,0)==B({0,0,0,0}));
    c.show(frame(0,0,4,4,{255,0,1,255}));
    check(pixel(c.image(),2,2)==B({255,0,1,255}));
    std::cout<<"WebP canvas: blend/replace/disposal/reset/hidden RGB and invalid frame PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
