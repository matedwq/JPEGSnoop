#include "webp_animation.hpp"
#include <iostream>
#include <stdexcept>
namespace {
using B=std::vector<std::uint8_t>;
void check(bool v){if(!v)throw std::runtime_error("WebP animation assertion");}
void le(B& b,unsigned v,unsigned n){for(unsigned i=0;i<n;++i)b.push_back(static_cast<std::uint8_t>(v>>(8*i)));}
void chunk(B& b,const char* tag,const B& data){
    b.insert(b.end(),tag,tag+4);le(b,static_cast<unsigned>(data.size()),4);
    b.insert(b.end(),data.begin(),data.end());if(data.size()&1)b.push_back(0);
}
B fixture(unsigned frames,unsigned w=4,unsigned h=4,bool huge=false){
    B body{'W','E','B','P'},x{0x12,0,0,0};
    le(x,w-1,3);le(x,h-1,3);chunk(body,"VP8X",x);
    chunk(body,"ANIM",B{9,8,7,6,2,0});
    for(unsigned i=0;i<frames;++i){
        B f;le(f,huge?0:i%2,3);le(f,huge?0:i%2,3);
        le(f,huge?w-1:1,3);le(f,huge?h-1:1,3);le(f,i?0xffffff:0,3);f.push_back(static_cast<std::uint8_t>(i%4));
        // Independent Pillow/libwebp 2x2 constant RGBA (30,20,10,128).
        B p{0x2f,0x01,0x40,0x00,0x10,0x07,0x50,0x8a,0x7a,0x54,0xa1,0x80,0x81,0x88,0xe8,0x7f,0x00};
        if(huge){
            const unsigned v=(w-1)|((h-1)<<14)|(1u<<28);
            for(unsigned j=0;j<4;++j)p[j+1]=static_cast<std::uint8_t>(v>>(8*j));
        }
        chunk(f,"VP8L",p);chunk(body,"ANMF",f);
    }
    B b{'R','I','F','F'};le(b,static_cast<unsigned>(body.size()),4);b.insert(b.end(),body.begin(),body.end());return b;
}
}
int main(){try{
    const auto raw=fixture(4);const auto a=cpv::decode_webp_animation(raw);
    check(a.width==4&&a.height==4&&a.loop_count==2&&a.frames.size()==4);
    check(a.background_bgra==std::array<std::uint8_t,4>{9,8,7,6});
    for(unsigned i=0;i<4;++i){
        const auto& f=a.frames[i];check(f.x==2*(i%2)&&f.y==2*(i%2)&&f.duration_ms==(i?0xffffff:0));
        check(f.dispose_background==bool(i&1)&&f.no_blend==bool(i&2)&&f.codec==cpv::WebpCodec::vp8l);
        check(f.image.width==2&&f.image.height==2&&f.image.pixels==B({10,20,30,128,10,20,30,128,10,20,30,128,10,20,30,128}));
    }
    unsigned rejected=0;
    // 3 x 4096x4096 BGRA =192MiB retained; reject before entropy decode.
    for(auto b:{fixture(0),fixture(3,4096,4096,true),B{'R','I','F','F'}}){
        try{(void)cpv::decode_webp_animation(b);}catch(const std::runtime_error&){++rejected;}
    }
    check(rejected==3);
    std::cout<<"WebP animation: 4 exact rectangles, flags/timing/loop preserved, 3 invalid/budget rejected\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
