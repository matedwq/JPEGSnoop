#include "webp_container.hpp"
#include <iostream>
#include <stdexcept>
using B=std::vector<std::uint8_t>;
void require(bool v,const char* s){if(!v)throw std::runtime_error(s);}
void put(B& b,unsigned v,unsigned n){for(unsigned i=0;i<n;++i)b.push_back(static_cast<std::uint8_t>(v>>(8*i)));}
void append(B& b,const B& a){b.insert(b.end(),a.begin(),a.end());}
B chunk(const char* tag,B payload){B b(tag,tag+4);put(b,static_cast<unsigned>(payload.size()),4);append(b,payload);if(payload.size()&1)b.push_back(0);return b;}
B riff(B payload){B b{'R','I','F','F'};put(b,static_cast<unsigned>(payload.size()+4),4);append(b,{'W','E','B','P'});append(b,payload);return b;}
B lossless(unsigned w,unsigned h,bool alpha=false){B b{0x2f};put(b,(w-1)|((h-1)<<14)|(unsigned(alpha)<<28),4);b.push_back(0);return chunk("VP8L",b);}
B lossy(unsigned w,unsigned h){B b{0x30,0,0,0x9d,1,0x2a};put(b,w,2);put(b,h,2);b.push_back(0);return chunk("VP8 ",b);}
B ext(unsigned flags,unsigned w,unsigned h){B b;put(b,flags,4);put(b,w-1,3);put(b,h-1,3);return chunk("VP8X",b);}
B frame(unsigned x,unsigned y,unsigned w,unsigned h,unsigned ms,unsigned flags,B chunks){B b;put(b,x,3);put(b,y,3);put(b,w-1,3);put(b,h-1,3);put(b,ms,3);put(b,flags,1);append(b,chunks);return chunk("ANMF",b);}
int main(){try{
    unsigned good=0,bad=0;
    auto check=[&](B b,unsigned w,unsigned h,unsigned n){
        auto c=cpv::parse_webp(b);require(c.width==w&&c.height==h&&c.frames.size()==n,"WebP dimensions/count");
        for(auto& f:c.frames)require(f.image.size&&f.image.offset<=b.size()&&f.image.size<=b.size()-f.image.offset,"WebP range");++good;return c;
    };
    auto reject=[&](const B& b){bool failed=false;try{(void)cpv::parse_webp(b);}catch(const std::runtime_error&){failed=true;}require(failed,"malformed WebP accepted");++bad;};
    auto l=riff(lossless(13,7,true));auto c=check(l,13,7,1);require(c.frames[0].alpha_hint&&c.frames[0].codec==cpv::WebpCodec::vp8l,"VP8L");
    auto v=riff(lossy(17,19));require(check(v,17,19,1).frames[0].codec==cpv::WebpCodec::vp8,"VP8");
    B p=ext(0x3c,3,2);append(p,chunk("ICCP",{1,2}));append(p,chunk("EXIF",{9}));append(p,chunk("ALPH",{0,1,2,3,4,5,6}));append(p,lossy(3,2));append(p,chunk("XMP ",{8}));append(p,chunk("abcd",{1,2,3}));
    auto extended=riff(p);c=check(extended,3,2,1);require(c.extended&&c.alpha_flag&&c.icc&&c.exif&&c.xmp&&c.frames[0].alpha,"extended features");
    B anim=ext(0x12,10,12);append(anim,chunk("ANIM",{1,2,3,4,2,0}));append(anim,frame(1,2,3,4,17,3,lossless(3,4,true)));append(anim,frame(0,0,10,12,42,0,lossy(10,12)));
    auto animated=riff(anim);c=check(animated,10,12,2);require(c.animated&&c.loop_count==2&&c.background_bgra[3]==4&&c.frames[0].x==2&&c.frames[0].y==4&&c.frames[0].duration_ms==17&&c.frames[0].dispose_background&&c.frames[0].no_blend,"animation params");
    for(auto* b:{&l,&v,&extended,&animated})for(std::size_t i=0;i<b->size();++i)reject(B(b->begin(),b->begin()+i));
    auto mutate=[&](B b,std::size_t i,unsigned x){b.at(i)=static_cast<std::uint8_t>(x);reject(b);};
    mutate(l,20,0);mutate(l,24,0xe0);mutate(v,23,0);mutate(v,20,0x31);
    mutate(extended,20,0xc1);mutate(extended,21,1);mutate(extended,extended.size()-1,1);
    mutate(animated,20,0);mutate(animated,52,255); // ANMF x offset outside canvas
    B a=lossless(2,2);append(a,lossless(2,2));reject(riff(a));
    reject(riff(ext(0,2,2)));a=ext(0,2,2);append(a,lossless(3,2));reject(riff(a));
    a=ext(16,2,2);append(a,chunk("ALPH",{0,1}));append(a,lossy(2,2));reject(riff(a));
    a=ext(16,2,2);append(a,chunk("ALPH",{1,1}));append(a,lossless(2,2));reject(riff(a));
    a=ext(2,2,2);append(a,frame(0,0,2,2,1,0,lossless(2,2)));reject(riff(a));
    a=ext(2,2,2);append(a,chunk("ANIM",{0,0,0,0,0,0}));append(a,frame(0,0,2,2,1,0,lossless(1,2)));reject(riff(a));
    reject(riff(lossless(16384,16384)));reject(riff(ext(0,16777216,16777216)));
    a=ext(2,1,1);append(a,chunk("ANIM",{0,0,0,0,0,0}));auto f=frame(0,0,1,1,0,0,lossless(1,1));for(unsigned i=0;i<4096;++i)append(a,f);check(riff(a),1,1,4096);append(a,f);reject(riff(a));
    a=lossless(1,1);auto empty=chunk("TEST",{});for(unsigned i=0;i<65535;++i)append(a,empty);check(riff(a),1,1,1);append(a,empty);reject(riff(a));
    require(good==6,"test census");
    std::cout<<"Native WebP container: "<<good<<" valid structures, "<<bad<<" malformed/truncated rejected PASS (no pixel decode)\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
