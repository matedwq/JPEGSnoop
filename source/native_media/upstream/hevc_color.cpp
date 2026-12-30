#include "plane_range.hpp"
#include "decode_policy.hpp"
#include <cstring>
#include "yuv_pairs.hpp"
#include "hevc_color.hpp"
#include "heif_parallel.hpp"
#include <algorithm>
#include <cmath>
#include <array>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
struct Axis {unsigned a,b,w;};
Axis axis(unsigned x,unsigned offset,unsigned n){
    unsigned q=static_cast<unsigned>(std::clamp(2*int(x)-int(offset),0,4*int(n-1)));
    unsigned a=q/4;
    return {a,std::min(a+1,n-1),q%4};
}
int interp16(const HevcSamplePlane& p,Axis x,Axis y){
    auto at=[&](unsigned i,unsigned j){return int(p.samples[std::size_t(j)*p.width+i]);};
    return int((4-x.w)*(4-y.w))*at(x.a,y.a)+int(x.w*(4-y.w))*at(x.b,y.a)+
        int((4-x.w)*y.w)*at(x.a,y.b)+int(x.w*y.w)*at(x.b,y.b);
}
struct Coefficients {
    std::int64_t den,y,r,b,gu,gv;
    unsigned ymin,mid;
};
Coefficients coefficients(unsigned depth,const HevcColorConfig& cfg){
    // ITU-T H.273 non-constant luminance matrix coefficients, scaled by 10000.
    std::int64_t kr,kb;
    switch(cfg.matrix){
    case 0:case 1:kr=2126;kb=722;break;
    case 2:case 5:case 6:kr=2990;kb=1140;break;
    case 9:kr=2627;kb=593;break;
    default:fail("HEVC unsupported colour matrix");
    }
    switch(cfg.transfer){
    case 1:case 2:case 4:case 5:case 6:case 7:case 13:case 14:case 15:break;
    case 8:case 16:case 18:
        if(cfg.display)break;
        [[fallthrough]];
    default:fail("HEVC unsupported colour transfer");}
    if(cfg.location>5||cfg.primaries>255)fail("HEVC colour metadata");
    std::int64_t k=10000,kg=k-kr-kb,scale=1LL<<(depth-8);
    std::int64_t yr=cfg.full_range?(1LL<<depth)-1:219*scale;
    std::int64_t cr=cfg.full_range?(1LL<<depth)-1:224*scale;
    // Common rational denominator; no intermediate rounding of interpolated
    // chroma or 10-bit samples. All bounds fit signed 64-bit, including *255.
    return {yr*16*cr*k*kg,16*cr*k*kg,2*(k-kr)*yr*kg,
        2*(k-kb)*yr*kg,2*kb*(k-kb)*yr,2*kr*(k-kr)*yr,
        cfg.full_range?0u:unsigned(16*scale),1u<<(depth-1)};
}
std::uint8_t channel(std::int64_t num,std::int64_t den,double reciprocal){
    if(num<=0)return 0;
    if(num>=den)return 255;
    // One reciprocal per picture. Correct the estimate at half-code
    // boundaries using the original rational, preserving integer rounding.
    const auto scaled=num*255+den/2;
    const auto q=std::int64_t(double(scaled)*reciprocal);
    const auto remainder=scaled-q*den;
    return static_cast<std::uint8_t>(q+(remainder>=den)-(remainder<0));
}
}
namespace {
// Tables are initialized only when a corresponding transfer function occurs.
// Use linear interpolation before rounding once on the 8-bit sRGB surface.
struct Curve {
    static constexpr unsigned n=16384;
    std::array<double,n+1> values{};
    template<class F> explicit Curve(F fn){
        for(unsigned i=0;i<=n;++i)values[i]=fn(double(i)/n);
    }
    double operator()(double x)const{
        x=std::clamp(x,0.,1.)*n;
        const auto i=std::min(unsigned(x),n-1);
        return values[i]+(x-i)*(values[i+1]-values[i]);
    }
};
const Curve* inverse(unsigned transfer){
    switch(transfer){
    case 16:{
        static const Curve pq([](double code){
            const double x=std::pow(code,32./2523.);
            return (10000./203.)*std::pow(std::max(0.,x-3424./4096.)/(2413./128.-2392./128.*x),16384./2610.);
        });
        return &pq;
    }
    case 18:{
        static const Curve hlg([](double x){return x<=.5?x*x/3:(std::exp((x-.55991073)/.17883277)+.28466892)/12;});
        return &hlg;
    }
    case 8:return nullptr;
    case 13:case 2:{
        static const Curve srgb([](double x){return x<=.04045?x/12.92:std::pow((x+.055)/1.055,2.4);});
        return &srgb;
    }
    default:{
        static const Curve bt709([](double x){return x<.081?x/4.5:std::pow((x+.099)/1.099,1./.45);});
        return &bt709;
    }}
}
void display_color(std::uint8_t* dst,double red,double green,double blue,
                   const HevcColorConfig& cfg,const Curve* curve){
    const auto decode=[&](double x){return curve?(*curve)(x):std::clamp(x,0.,1.);};
    const double r=decode(red),g=decode(green),b=decode(blue);
    red=r;green=g;blue=b;
    if(cfg.primaries==9){
        red=1.660491*r-.587641*g-.072850*b;
        green=-.12455*r+1.1329*g-.00835*b;
        blue=-.018151*r-.100579*g+1.11873*b;
    }else if(cfg.primaries==12){
        red=1.22494*r-.22494*g;green=-.042057*r+1.042057*g;
        blue=-.019638*r-.078636*g+1.098274*b;
    }
    double gain=1;
    if(cfg.transfer==18){
        static const Curve system([](double x){return (1000./203.)*std::pow(x,.2);});
        gain=system(.2126*red+.7152*green+.0722*blue);
    }
    const double peak=std::max({red,green,blue})*gain;
    if((cfg.transfer==16||cfg.transfer==18)&&peak>.75)
        gain*=(1.-.25/(1.+4*(peak-.75)))/peak;
    static const Curve srgb([](double x){return 255*(x<=.0031308?12.92*x:1.055*std::pow(x,1./2.4)-.055);});
    auto encode=[&](double x){return std::uint8_t(.5+srgb(x*gain));};
    dst[0]=encode(blue);dst[1]=encode(green);dst[2]=encode(red);
}
}
HevcColorConfig hevc_vui_color(const std::optional<HevcVui>& v){
    HevcColorConfig c;
    if(v){
        if(v->field_seq)fail("HEVC field colour unsupported");
        if(v->signal_present){
            c.full_range=v->full_range;
            if(v->color_present){c.matrix=v->matrix;c.primaries=v->primaries;c.transfer=v->transfer;}
        }
        if(v->chroma_location_present){
            if(v->chroma_top!=v->chroma_bottom)fail("HEVC differing field chroma locations");
            c.location=v->chroma_top;
        }
    }
    return c;
}
static Image convert_picture(const HevcVisiblePicture& p,const HevcColorConfig& cfg,unsigned workers,unsigned reduction,const HevcStripSink* sink){
    const unsigned w=p.planes[0].width,h=p.planes[0].height,d=p.bit_depth;
    if(!w||!h||w>30000||h>30000||(d!=8&&d!=10&&d!=12)||p.chroma>3||
       std::uint64_t(w)*h>256ULL*1024*1024/4)
        fail("HEVC BGRA raster budget/format");
    unsigned comps=p.chroma?3:1,max=(1u<<d)-1;
    for(unsigned c=0;c<3;++c){
        const auto& q=p.planes[c];unsigned s=c&&p.chroma!=3?2:1;
        if(c>=comps){
            if(q.width||q.height||!q.samples.empty())fail("HEVC BGRA unexpected plane");
            continue;
        }
        if(q.width!=(w+s-1)/s||q.height!=(c&&p.chroma==1?(h+1)/2:h)||
           q.samples.size()!=std::size_t(q.width)*q.height||
           plane_exceeds(q.samples,max))
            fail("HEVC BGRA plane");
    }
    const auto k=coefficients(d,cfg);
    const bool rgb=cfg.matrix==0;
    if(rgb&&p.chroma!=3)fail("HEVC identity matrix requires full chroma");
    const bool map=cfg.display&&(cfg.transfer==8||cfg.transfer==16||cfg.transfer==18||
                                cfg.primaries==9||cfg.primaries==12);
    const Curve* curve=map?inverse(cfg.transfer):nullptr;
    const double factor=1./double(k.den);
    // CICP siting in half-luma-sample units: left/center, top/center/bottom.
    constexpr unsigned sx[]{0,1,0,1,0,1},sy[]{1,1,0,0,2,2};
    std::vector<Axis> ax;
    const bool pairs=!map&&(p.chroma==1||p.chroma==2)&&cfg.matrix!=9;
    if(p.chroma&&!pairs){
        ax.reserve(w);
        for(unsigned x=0;x<w;++x)ax.push_back(p.chroma==3?Axis{x,x,0}:axis(x,sx[cfg.location],p.planes[1].width));
    }
    // Box-filter *after* chroma reconstruction and SDR conversion. Keep one
    // line per worker rather than allocating a full BGRA image for the shell.
    if((reduction!=1&&reduction!=4)||w%reduction||h%reduction)fail("HEVC reduction geometry");
    const auto ow=w/reduction,oh=h/reduction;
    auto row=[&](unsigned y,std::uint8_t* line){
        Axis ay{};if(p.chroma)ay=p.chroma>=2?Axis{y,y,0}:axis(y,sy[cfg.location],p.planes[1].height);
        if(pairs){
            yuv::subsampled(p.planes,w,y,ay.a,ay.b,ay.w,sx[cfg.location],d,cfg.full_range,cfg.matrix==1,line);
            return;
        }
        for(unsigned x=0;x<w;++x){
            auto pos=std::size_t(y)*w+x;auto* dst=line+4*x;
            auto l=(std::int64_t(p.planes[0].samples[pos])-k.ymin)*k.y;
            std::int64_t u=0,v=0;
            if(p.chroma){
                u=interp16(p.planes[1],ax[x],ay)-16*int(k.mid);
                v=interp16(p.planes[2],ax[x],ay)-16*int(k.mid);
            }
            // Identity matrix codes are stored in G, B, R plane order.
            const auto blue=rgb?(std::int64_t(p.planes[1].samples[pos])-k.ymin)*k.y:l+k.b*u;
            const auto green=rgb?l:l-k.gu*u-k.gv*v;
            const auto red=rgb?(std::int64_t(p.planes[2].samples[pos])-k.ymin)*k.y:l+k.r*v;
            if(map)display_color(dst,double(red)*factor,double(green)*factor,double(blue)*factor,cfg,curve);
            else{
                dst[0]=channel(blue,k.den,factor);dst[1]=channel(green,k.den,factor);dst[2]=channel(red,k.den,factor);
            }
            dst[3]=255;
        }
    };
    if(std::uint64_t(w)*h<512*1024)workers=1;
    if(sink){
        // Cap the shared BGRA staging buffer at 8 MiB even for wide grids.
        const auto lines=std::min({h,512u,2097152u/w});
        Image band{w,lines,{}};
        for(unsigned first=0;first<h;first+=lines){
            band.height=std::min(lines,h-first);
            band.pixels.resize(std::size_t(band.height)*w*4);
            heif_parallel_for(0,(band.height+15)/16,workers,[&](std::size_t index){
                const auto begin=unsigned(index)*16;
                for(auto i=begin;i<std::min(begin+16,band.height);++i)
                    row(first+i,band.pixels.data()+std::size_t(i)*w*4);
            });
            (*sink)(band);
        }
        return {};
    }
    Image out{ow,oh,std::vector<std::uint8_t>(std::size_t(ow)*oh*4)};
    heif_parallel_for(0,(h+31)/32,workers,[&](std::size_t strip){
        const unsigned first=static_cast<unsigned>(strip)*32;
        const unsigned end=std::min(first+32,h);
        if(reduction==1){
            // Neighbouring luma rows often repeat in flat or tiled photos.
            // Reuse only within this worker and only if every contributing
            // chroma tap is constant vertically, even across a phase change.
            auto same=[](const auto& plane,unsigned a,unsigned b){
                auto* start=plane.samples.data()+std::size_t(a)*plane.width;
                return a==b||!std::memcmp(start,start+plane.width,
                    std::size_t(b-a)*plane.width*sizeof(*start));
            };
            for(unsigned y=first;y<end;++y){
                auto* dest=out.pixels.data()+std::size_t(y)*w*4;
                if(y>first&&!decode_policy.scalar&&same(p.planes[0],y-1,y)){
                    unsigned a=y-1,b=y;
                    if(p.chroma==1){
                        a=axis(y-1,sy[cfg.location],p.planes[1].height).a;
                        b=axis(y,sy[cfg.location],p.planes[1].height).b;
                    }
                    if(!p.chroma||(same(p.planes[1],a,b)&&same(p.planes[2],a,b))){
                        std::memcpy(dest,dest-4*w,4*w);
                        continue;
                    }
                }
                row(y,dest);
            }
            return;
        }
        std::vector<std::uint8_t> line(w*4);
        std::vector<unsigned> sum(ow*3);
        for(unsigned y=first;y<end;y+=4){
            std::fill(sum.begin(),sum.end(),0u);
            for(unsigned j=0;j<4;++j){
                row(y+j,line.data());
                for(unsigned x=0;x<w;++x)
                    for(unsigned c=0;c<3;++c)sum[3*(x/4)+c]+=line[4*x+c];
            }
            auto* dst=out.pixels.data()+std::size_t(y/4)*ow*4;
            for(unsigned x=0;x<ow;++x){
                for(unsigned c=0;c<3;++c)dst[4*x+c]=std::uint8_t((sum[3*x+c]+8)/16);
                dst[4*x+3]=255;
            }
        }
    });
    return out;
}
void hevc_bgra_strips(const HevcVisiblePicture& p,const HevcColorConfig& cfg,unsigned workers,const HevcStripSink& sink){
    convert_picture(p,cfg,workers,1,&sink);
}
Image hevc_to_bgra(const HevcVisiblePicture& p,const HevcColorConfig& cfg,unsigned workers,unsigned reduction){
    return convert_picture(p,cfg,workers,reduction,nullptr);
}
Image hevc_to_bgra(const HevcVisiblePicture& p){return hevc_to_bgra(p,hevc_vui_color(p.vui));}
} // namespace cpv
