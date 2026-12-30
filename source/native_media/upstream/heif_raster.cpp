#include "heif_raster.hpp"
#include <algorithm>
#include <cstring>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
constexpr std::size_t budget=256u*1024u*1024u;
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
std::size_t raster_bytes(unsigned w,unsigned h){
    if(!w||!h||w>30000||h>30000||std::uint64_t(w)*h>budget/4)
        fail("HEIF raster dimensions/budget");
    return std::size_t(w)*h*4;
}
void check(const Image& p){
    if(p.pixels.size()!=raster_bytes(p.width,p.height))fail("HEIF raster size");
}
void copy_pixel(const Image& in,unsigned x,unsigned y,Image& out,unsigned dx,unsigned dy){
    auto a=(std::size_t(y)*in.width+x)*4,b=(std::size_t(dy)*out.width+dx)*4;
    std::copy_n(in.pixels.data()+a,4,out.pixels.data()+b);
}
unsigned crop_start(unsigned size,unsigned extent,std::int32_t offset,std::uint32_t denominator){
    if(!denominator||!extent||extent>size)fail("HEIF clap bounds");
    // origin = (size - extent)/2 + signed rational offset.
    // With size <= 30000 this remains well inside signed 64-bit.
    auto num=std::int64_t(size-extent)*denominator+2*std::int64_t(offset);
    auto den=2*std::int64_t(denominator);
    if(num<0||num%den||num/den>size-extent)fail("HEIF unsupported/nonintegral clap origin");
    return static_cast<unsigned>(num/den);
}
}
HeifGrid parse_heif_grid(std::span<const std::uint8_t> p,bool overview){
    if(p.size()<4||p[0]!=0||(p[1]&254))fail("HEIF grid header");
    unsigned n=(p[1]&1)?4:2;
    if(p.size()!=4+2*n)fail("HEIF grid payload size");
    auto read=[&](unsigned off){unsigned v=0;for(unsigned i=0;i<n;++i)v=(v<<8)|p[off+i];return v;};
    HeifGrid g{unsigned(p[2])+1,unsigned(p[3])+1,read(4),read(4+n)};
    if(overview){
        if((g.width|g.height)&3)fail("HEIF overview grid alignment");
        (void)raster_bytes(g.width/2,g.height/2);
    }else (void)raster_bytes(g.width,g.height);
    if(std::uint64_t(g.rows)*g.columns>4096)fail("HEIF grid tile budget");
    return g;
}
Image compose_heif_grid(const HeifGrid& g,std::span<const Image> tiles){
    auto size=raster_bytes(g.width,g.height);
    auto count=std::uint64_t(g.rows)*g.columns;
    if(!g.rows||!g.columns||g.rows>256||g.columns>256||count>4096||count!=tiles.size())
        fail("HEIF grid tile count");
    const unsigned tw=tiles[0].width,th=tiles[0].height;
    auto tilebytes=raster_bytes(tw,th);
    if(count>budget/tilebytes)fail("HEIF grid aggregate tile budget");
    if(std::uint64_t(tw)*(g.columns-1)>=g.width||std::uint64_t(tw)*g.columns<g.width||
       std::uint64_t(th)*(g.rows-1)>=g.height||std::uint64_t(th)*g.rows<g.height)
        fail("HEIF grid coverage");
    for(const auto& t:tiles){check(t);if(t.width!=tw||t.height!=th)fail("HEIF grid tile geometry");}
    Image out{g.width,g.height,std::vector<std::uint8_t>(size)};
    for(unsigned row=0;row<g.rows;++row)for(unsigned col=0;col<g.columns;++col){
        const auto& t=tiles[std::size_t(row)*g.columns+col];
        unsigned x=col*tw,y=row*th,w=std::min(tw,g.width-x),h=std::min(th,g.height-y);
        for(unsigned j=0;j<h;++j)
            std::copy_n(t.pixels.data()+std::size_t(j)*tw*4,std::size_t(w)*4,
                out.pixels.data()+(std::size_t(y+j)*g.width+x)*4);
    }
    return out;
}
HeifWindow heif_window(unsigned width,unsigned height,const HeifAperture& a){
    if(width>65536||height>65536)fail("HEIF aperture dimensions");
    if(!a.width_d||!a.height_d||!a.width_n||!a.height_n||
       a.width_n%a.width_d||a.height_n%a.height_d)
        fail("HEIF unsupported/nonintegral clap extent");
    unsigned w=a.width_n/a.width_d,h=a.height_n/a.height_d;
    return {crop_start(width,w,a.horizontal_n,a.horizontal_d),
            crop_start(height,h,a.vertical_n,a.vertical_d),w,h};
}
Image heif_crop(Image im,const HeifAperture& a){
    const auto rect=heif_window(im.width,im.height,a);
    return heif_crop_window(std::move(im),rect);
}
Image heif_crop_window(Image im,HeifWindow rect){
    check(im);
    const auto [x,y,w,h]=rect;
    if(!w||!h||w>im.width||h>im.height||x>im.width-w||y>im.height-h)fail("HEIF crop bounds");
    // Destination never follows source; compact the owned buffer in place.
    if(w==im.width&&h==im.height)return im;
    for(unsigned j=0;j<h;++j)
        std::memmove(im.pixels.data()+4*std::size_t(j)*w,
            im.pixels.data()+4*(std::size_t(y+j)*im.width+x),4*w);
    im.width=w;im.height=h;im.pixels.resize(raster_bytes(w,h));return im;
}
Image heif_rotate(Image im,HeifRotation r){
    check(im);unsigned n=r.quarter_turns_ccw;
    if(n>3)fail("HEIF irot value");
    if(!n)return im;
    if(n==2){
        auto count=std::size_t(im.width)*im.height;
        for(std::size_t i=0;i<count/2;++i)for(unsigned c=0;c<4;++c)
            std::swap(im.pixels[i*4+c],im.pixels[(count-1-i)*4+c]);
        return im;
    }
    Image out{im.height,im.width,std::vector<std::uint8_t>(im.pixels.size())};
    // Keep both the source and transposed destination hot in L1.
    for(unsigned top=0;top<im.height;top+=32)for(unsigned left=0;left<im.width;left+=32)
    for(unsigned y=top;y<std::min(im.height,top+32);++y)for(unsigned x=left;x<std::min(im.width,left+32);++x){
        if(n==1)copy_pixel(im,x,y,out,y,im.width-1-x);
        else copy_pixel(im,x,y,out,im.height-1-y,x);
    }
    return out;
}
Image heif_mirror(Image im,HeifMirror m){
    check(im);if(m.axis>1)fail("HEIF imir value");
    // Encoded 0: exchange top and bottom; encoded 1: left and right.
    for(unsigned y=0;y<(m.axis?im.height:im.height/2);++y)
        for(unsigned x=0;x<(m.axis?im.width/2:im.width);++x){
            auto a=4*(std::size_t(y)*im.width+x);
            auto b=4*(std::size_t(m.axis?y:im.height-1-y)*im.width+(m.axis?im.width-1-x:x));
            for(unsigned c=0;c<4;++c)std::swap(im.pixels[a+c],im.pixels[b+c]);
        }
    return im;
}
void heif_apply_alpha(Image& im,std::span<const std::uint16_t> alpha,unsigned w,unsigned h,unsigned depth){
    check(im);
    if(w!=im.width||h!=im.height||(depth!=8&&depth!=10&&depth!=12)||alpha.size()!=std::size_t(w)*h)
        fail("HEIF alpha geometry/depth");
    unsigned max=(1u<<depth)-1;
    if(std::any_of(alpha.begin(),alpha.end(),[&](auto v){return v>max;}))
        fail("HEIF alpha range");
    // Validate before changing any pixel. Alpha uses full sample range.
    for(std::size_t i=0;i<alpha.size();++i)
        im.pixels[4*i+3]=static_cast<std::uint8_t>((unsigned(alpha[i])*255+max/2)/max);
}
} // namespace cpv
