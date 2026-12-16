#include "apng_canvas.hpp"
#include <array>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace cpv;
using Pixel=std::array<std::uint8_t,4>;
using Bytes=std::vector<std::uint8_t>;
void require(bool ok,const char* s){if(!ok)throw std::runtime_error(s);}
ApngFrame frame(unsigned x,unsigned y,unsigned w,unsigned h,Pixel p,ApngDispose d,ApngBlend b){
    ApngFrame f;f.x=x;f.y=y;f.image.width=w;f.image.height=h;f.dispose=d;f.blend=b;
    for(unsigned i=0;i<w*h;++i)f.image.pixels.insert(f.image.pixels.end(),p.begin(),p.end());
    return f;
}
void expect(const Image& im,std::initializer_list<Pixel> ps){
    Bytes b;for(auto p:ps)b.insert(b.end(),p.begin(),p.end());
    require(im.pixels==b,"canvas pixels");
}
int main(){try{
    constexpr auto N=ApngDispose::none,B=ApngDispose::background,P=ApngDispose::previous;
    constexpr auto S=ApngBlend::source,O=ApngBlend::over;
    constexpr Pixel clear{0,0,0,0},red{0,0,255,255},green{0,255,0,255},blue{255,0,0,255},halfBlue{255,0,0,128},
        purple{128,0,127,255},hidden{33,77,99,0};
    ApngCanvas c(3,2);
    expect(c.image(),{clear,clear,clear,clear,clear,clear});
    expect(c.show(frame(0,0,3,2,red,N,S)),{red,red,red,red,red,red});
    expect(c.show(frame(1,0,1,2,halfBlue,P,O)),{red,purple,red,red,purple,red});
    expect(c.show(frame(2,1,1,1,green,B,S)),{red,red,red,red,red,green});
    expect(c.show(frame(0,0,1,1,hidden,N,S)),{hidden,red,red,red,red,clear});
    expect(c.show(frame(0,0,1,1,blue,N,O)),{blue,red,red,red,red,clear});
    expect(c.show(frame(0,0,1,1,hidden,N,O)),{blue,red,red,red,red,clear});
    c.reset();expect(c.image(),{clear,clear,clear,clear,clear,clear});
    expect(c.show(frame(1,0,1,1,halfBlue,P,O)),{clear,halfBlue,clear,clear,clear,clear});
    expect(c.show(frame(2,1,1,1,red,N,S)),{clear,clear,clear,clear,clear,red});
    // Invalid frame must not change canvas or pending disposal.
    c.show(frame(0,0,1,1,green,B,S));auto before=c.image().pixels;
    auto invalid=[&](ApngFrame f){try{c.show(f);}catch(const std::runtime_error&){require(c.image().pixels==before,"invalid frame mutated canvas");return;}throw std::runtime_error("invalid canvas frame accepted");};
    invalid(frame(3,0,1,1,red,N,S));invalid(frame(0,2,1,1,red,N,S));invalid(frame(0,0,0,1,red,N,S));
    auto f=frame(0,0,1,1,red,N,S);f.image.pixels.pop_back();invalid(f);
    f=frame(0,0,1,1,red,static_cast<ApngDispose>(3),S);invalid(f);
    f=frame(0,0,1,1,red,N,static_cast<ApngBlend>(2));invalid(f);
    expect(c.show(frame(1,0,1,1,blue,N,S)),{clear,blue,clear,clear,clear,red});
    // Exact independent analytical half-alpha over half-alpha example:
    // alpha 192, blue 170, red 85.
    c.reset();c.show(frame(0,0,1,1,Pixel{0,0,255,128},N,S));
    expect(c.show(frame(0,0,1,1,halfBlue,N,O)),{Pixel{170,0,85,192},clear,clear,clear,clear,clear});
    for(auto dims:{std::array<unsigned,2>{0,1},std::array<unsigned,2>{1,0},std::array<unsigned,2>{65536,65536}}){
        bool rejected=false;try{ApngCanvas bad(dims[0],dims[1]);}catch(const std::runtime_error&){rejected=true;}require(rejected,"canvas budget");
    }
    std::cout<<"Native APNG canvas: SOURCE/OVER, NONE/BACKGROUND/PREVIOUS, reset and 9 invalid cases PASS\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
