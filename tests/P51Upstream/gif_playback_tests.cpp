#include "gif_playback.hpp"
#include <iostream>
#include <stdexcept>
#include <utility>
using namespace cpv;
using Pixel=std::array<std::uint8_t,4>;
using Bytes=std::vector<std::uint8_t>;
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
GifFrame frame(unsigned x,unsigned y,unsigned w,unsigned h,Pixel p,GifDispose d,unsigned delay=3){
    GifFrame f;f.x=x;f.y=y;f.image.width=w;f.image.height=h;f.dispose=d;f.delay_cs=static_cast<std::uint16_t>(delay);
    if(!p[3])f.transparent_index=0;
    for(unsigned i=0;i<w*h;++i)f.image.pixels.insert(f.image.pixels.end(),p.begin(),p.end());
    return f;
}
void expect(const Image& im,std::initializer_list<Pixel> ps){
    Bytes b;for(auto p:ps)b.insert(b.end(),p.begin(),p.end());require(im.pixels==b,"GIF canvas pixels");
}
int main(){try{
    constexpr Pixel T{0,0,0,0},H{11,22,33,0},R{0,0,255,255},G{0,255,0,255},B{255,0,0,255};
    constexpr auto K=GifDispose::keep,N=GifDispose::unspecified,D=GifDispose::background,P=GifDispose::previous;
    Gif g;g.width=3;g.height=2;g.background=B;
    g.frames={frame(0,0,1,1,R,K)};
    GifCanvas c(g);expect(c.image(),{B,B,B,B,B,B});
    expect(c.show(g.frames[0]),{R,B,B,B,B,B});
    expect(c.show(frame(1,0,1,2,G,P)),{R,G,B,B,G,B});
    expect(c.show(frame(2,1,1,1,R,D)),{R,B,B,B,B,R});
    expect(c.show(frame(0,0,1,1,H,N)),{R,B,B,B,B,B});
    c.reset();expect(c.image(),{B,B,B,B,B,B});
    // A later transparent delta on an opaque screen is not a request to
    // erase the logical-screen background alpha (P2.3a.2 regression).
    c.show(frame(0,0,3,2,R,K));
    auto delta=frame(0,0,2,1,G,D);delta.transparent_index=0;
    delta.image.pixels={0,255,0,255,11,22,33,0};
    expect(c.show(delta),{G,R,R,R,R,R});
    expect(c.show(frame(2,1,1,1,R,K)),{B,B,R,R,R,R});
    std::cout<<"GIF opaque screen transparent delta disposal: exact PASS\n";
    g.frames={frame(0,0,1,1,H,K)};
    GifCanvas t(g);expect(t.image(),{T,T,T,T,T,T});
    expect(t.show(frame(0,0,1,1,R,K)),{R,T,T,T,T,T});
    expect(t.show(frame(1,0,1,1,G,D)),{R,G,T,T,T,T});
    expect(t.show(frame(0,0,1,1,H,N)),{R,T,T,T,T,T});
    expect(t.show(frame(0,0,1,1,B,P)),{B,T,T,T,T,T});
    expect(t.show(frame(2,1,1,1,G,K)),{R,T,T,T,T,G});
    t.reset();expect(t.image(),{T,T,T,T,T,T});
    auto valid=frame(0,0,1,1,R,D);t.show(valid);auto before=t.image().pixels;
    auto reject=[&](GifFrame f){try{t.show(f);}catch(const std::runtime_error&){require(t.image().pixels==before,"invalid frame mutated canvas");return;}throw std::runtime_error("accepted invalid frame");};
    reject(frame(3,0,1,1,R,K));reject(frame(0,0,0,1,R,K));reject(frame(0,0,1,1,Pixel{0,0,0,128},K));
    auto invalid=valid;invalid.image.pixels.pop_back();reject(invalid);
    invalid=valid;invalid.dispose=static_cast<GifDispose>(4);reject(invalid);
    expect(t.show(frame(2,1,1,1,G,K)),{T,T,T,T,T,G});
    g.width=2;g.height=1;g.background=B;
    g.frames={frame(0,0,1,1,R,K,0),frame(1,0,1,1,G,P,7)};
    for(auto count:{std::optional<std::uint16_t>{},std::optional<std::uint16_t>{0},std::optional<std::uint16_t>{1},std::optional<std::uint16_t>{2}}){
        g.loop_count=count;GifPlayback p(g);
        unsigned plays=!count?1:*count?unsigned(*count)+1:5;
        auto first=p.image().pixels;
        for(unsigned i=0;i<plays;++i){
            require(p.index()==0&&!p.finished()&&p.delay_ms()==100&&p.image().pixels==first,"GIF first frame");
            require(p.advance()&&p.index()==1&&p.delay_ms()==70,"GIF second frame");
            auto last=p.image().pixels;
            if((!count||*count)&&i+1==plays)require(!p.advance()&&p.finished()&&p.completed_plays()==plays&&p.image().pixels==last&&!p.advance(),"GIF finite stop");
            else require(p.advance()&&p.index()==0&&p.completed_plays()==i+1,"GIF repeat");
        }
    }
    g.loop_count=0;g.frames.resize(1);GifPlayback still(g);require(still.finished()&&!still.advance(),"GIF static no timer");
    g.frames.push_back(frame(1,0,1,1,G,K,1));GifPlayback shortDelay(g);require(shortDelay.advance()&&shortDelay.delay_ms()==100,"GIF short delay");
    std::cout<<"Native GIF canvas: transparency, global background, KEEP/BACKGROUND/PREVIOUS, reset and 5 invalid cases PASS\n";
    std::cout<<"Native GIF playback: absent loop, infinite, 1/2 extra repeats, terminal frame, static and delay policy PASS\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
