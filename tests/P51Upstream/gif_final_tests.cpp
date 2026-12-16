#include "gif_playback.hpp"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <stdexcept>
#include <utility>
using namespace cpv;
using Pixel=std::array<std::uint8_t,4>;
void require(bool ok,const char* what){if(!ok)throw std::runtime_error(what);}
GifFrame frame(unsigned x,unsigned y,unsigned w,unsigned h,Pixel p,GifDispose d){
    GifFrame f;f.x=x;f.y=y;f.image.width=w;f.image.height=h;f.dispose=d;f.delay_cs=3;
    if(!p[3])f.transparent_index=0;
    f.image.pixels.resize(std::size_t(w)*h*4);
    for(std::size_t i=0;i<f.image.pixels.size();i+=4)std::copy(p.begin(),p.end(),f.image.pixels.begin()+i);
    return f;
}
int main(){try{
    constexpr Pixel red{0,0,255,255},green{0,255,0,255},blue{255,0,0,255},transparent{0,0,0,0};
    Gif g;g.width=128;g.height=96;g.background=blue;g.loop_count=0;
    g.frames={frame(0,0,128,96,red,GifDispose::keep),
              frame(10,15,40,30,green,GifDispose::previous),
              frame(20,20,32,24,blue,GifDispose::background),
              frame(0,0,1,1,transparent,GifDispose::keep)};
    // Expected canvases built directly, not from decoder output.
    std::array<std::vector<std::uint8_t>,4> expected;
    expected[0]=g.frames[0].image.pixels;
    auto rectangle=[&](auto& pixels,unsigned x,unsigned y,unsigned w,unsigned h,Pixel p){
        for(unsigned yy=y;yy<y+h;++yy)for(unsigned xx=x;xx<x+w;++xx)
            std::copy(p.begin(),p.end(),pixels.begin()+(std::size_t(yy)*128+xx)*4);
    };
    expected[1]=expected[0];rectangle(expected[1],10,15,40,30,green);
    expected[2]=expected[0];rectangle(expected[2],20,20,32,24,blue);
    expected[3]=expected[2]; // BACKGROUND restores the same blue, transparent delta is a no-op.
    GifPlayback playback(std::move(g));
    const auto start=std::chrono::steady_clock::now();
    constexpr unsigned cycles=5000;
    for(unsigned i=0;i<cycles*4;++i){
        require(playback.index()==i%4&&playback.image().pixels==expected[i%4]&&!playback.finished(),"long GIF cycle pixels/state");
        require(playback.advance(),"infinite GIF stopped");
    }
    require(playback.completed_plays()==cycles&&playback.index()==0&&playback.image().pixels==expected[0],"long GIF cycle reset");
    auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count();
    std::cout<<"GIF long playback: "<<cycles<<" cycles, "<<cycles*4<<" exact canvases PASS, elapsed_ms="<<elapsed<<"\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
