#include "yuv_pairs.hpp"
#include "av1_color.hpp"
#include "decode_policy.hpp"
#include <algorithm>
#include <cmath>
#include "plane_range.hpp"
#include "heif_parallel.hpp"
#include <stdexcept>
namespace cpv {
namespace {
struct Axis{unsigned a,b,frac;};
Axis locate(unsigned x,unsigned sub,unsigned offset,unsigned n){
    if(!sub)return {x,x,0};
    const unsigned q=static_cast<unsigned>(std::clamp(2*int(x)-int(offset),0,4*int(n-1)));
    return {q/4,std::min(q/4+1,n-1),q%4};
}
int interp(const Av1NativePlane& p,Axis x,Axis y){
    auto at=[&](unsigned i,unsigned j){return int(p.samples[std::size_t(j)*p.width+i]);};
    return int((4-x.frac)*(4-y.frac))*at(x.a,y.a)+int(x.frac*(4-y.frac))*at(x.b,y.a)
         + int((4-x.frac)*y.frac)*at(x.a,y.b)+int(x.frac*y.frac)*at(x.b,y.b);
}
std::uint8_t channel(std::int64_t n,std::int64_t d){
    if(n<=0)return 0;
    if(n>=d)return 255;
    return static_cast<std::uint8_t>((n*255+d/2)/d);
}
}
Image av1_to_bgra(const Av1NativeRaster& r,bool display,unsigned edge,unsigned workers,const Av1DisplayColor* color){
    auto s=r.sequence;
    if(color){
        s.primaries=color->primaries;s.transfer=color->transfer;
        s.matrix=color->matrix;s.full_range=color->full_range;
    }
    const unsigned d=s.depth,w=r.planes[0].width,h=r.planes[0].height;
    if(r.grain_pending||(d!=8&&d!=10&&d!=12)||s.mono>1||s.sx>1||s.sy>s.sx||s.full_range>1||
       s.chroma_position>2||!w||!h||w>65536||h>65536||
       std::uint64_t(w)*h>64ull*1024*1024||r.plane_count!=(s.mono?1u:3u))
        throw std::runtime_error("AV1 color context");
    const bool hdr=display&&(s.transfer==16||s.transfer==18||s.transfer==8);
    switch(s.transfer){case 1:case 2:case 4:case 5:case 6:case 7:case 13:case 14:case 15:break;
        default:if(!hdr)throw Av1FrameUnsupported("AV1 color transfer deferred");}
    if(s.primaries>255)throw std::runtime_error("AV1 color primaries");
    const int max=(1<<d)-1,step=1<<(d-8);
    const int ymin=s.full_range?0:16*step,yr=s.full_range?max:219*step,cr=s.full_range?max:224*step;
    for(unsigned p=0;p<3;++p){
        const auto& a=r.planes[p];
        if(p>=r.plane_count){
            if(a.width||a.height||!a.samples.empty())throw std::runtime_error("AV1 color excess plane");
            continue;
        }
        const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        if(a.width!=((w+sx)>>sx)||a.height!=((h+sy)>>sy)||a.samples.size()!=std::size_t(a.width)*a.height||
           plane_exceeds(a.samples,max))
            throw std::runtime_error("AV1 color plane geometry/sample");
    }
    const bool rgb=s.matrix==0&&!s.mono;
    if(rgb&&(s.sx||s.sy))throw std::runtime_error("AV1 identity subsampling");
    std::int64_t kr=2990,kb=1140;
    switch(s.matrix){
        case 0:case 2:case 5:case 6:break;
        case 1:kr=2126;kb=722;break;
        case 4:kr=3000;kb=1100;break;
        case 7:kr=2120;kb=870;break;
        case 8:case 16:case 17:
            if(!display || s.mono || (s.matrix!=8 && (s.sx||s.sy||!s.full_range||d<10)))
                throw Av1FrameUnsupported("AV1 YCgCo sampling");
            break;
        case 12:
            if(display&&s.primaries==12){kr=2290;kb=793;break;} // Display P3
            if(!display||s.primaries!=9)throw Av1FrameUnsupported("AV1 chromaticity matrix");
            [[fallthrough]];
        case 9:kr=2627;kb=593;break;
        default:throw Av1FrameUnsupported("AV1 color matrix deferred");
    }
    const std::int64_t k=10000,kg=k-kr-kb;
    // Common denominator for normalized luma, chroma and exact bilinear
    // interpolation. Clip only at the final 8-bit quantization; all
    // products (including *255) fit int64 for 12-bit samples.
    const std::int64_t den=std::int64_t(yr)*16*cr*k*kg;
    const std::int64_t cy=16*cr*k*kg,cb=2*(k-kb)*yr*kg,cv=2*(k-kr)*yr*kg;
    const std::int64_t gu=2*kb*(k-kb)*yr,gv=2*kr*(k-kr)*yr;
    // AV1 CSP_VERTICAL: horizontal co-site, vertical center.
    // CSP_COLOCATED: co-site on both axes. 422 unspecified is centered.
    const unsigned ox=s.chroma_position?0:1,oy=s.chroma_position==2?0:1;
    std::vector<Axis> xs;
    const bool pairs=!hdr&&!s.mono&&s.sx&&(s.matrix==1||s.matrix==2||s.matrix==5||s.matrix==6);
    if(!s.mono&&!rgb&&!pairs){
        xs.reserve(w);for(unsigned x=0;x<w;++x)xs.push_back(locate(x,s.sx,ox,r.planes[1].width));
    }
    if(edge>1024)throw std::runtime_error("AV1 reduced edge");
    const auto longest=std::max(w,h);
    const auto scaled=[&](unsigned n){
        return !edge||edge>=longest?n:std::max(1u,(n*edge+longest/2)/longest);
    };
    const unsigned ow=scaled(w),oh=scaled(h);
    Image im{ow,oh,std::vector<std::uint8_t>(std::size_t(ow)*oh*4)};
    // Convert HDR directly from the native precision. PQ in units of 203
    // nits, HLG with a 1000 nit display. Shared shoulder preserves hue.
    const auto linear=[&](double v){
        v=std::clamp(v,0.,1.);
        if(s.transfer==8)return v;
        if(s.transfer==18)return v<=.5?v*v/3:(std::exp((v-.55991073)/.17883277)+.28466892)/12;
        double p=std::pow(v,32./2523);
        return (10000./203)*std::pow(std::max(0.,p-3424./4096)/(2413./128-2392./128*p),16384./2610);
    };
    // Identity and monochrome planes have a finite code alphabet. Evaluate
    // PQ/HLG at every native code, without interpolation or 8-bit staging.
    std::vector<double> light;
    if(hdr&&(rgb||s.mono)&&s.transfer!=8&&!decode_policy.scalar&&std::uint64_t(w)*h>=16384){
        light.reserve(max+1);
        for(unsigned i=0;i<=max;++i)light.push_back(linear(double(int(i)-ymin)/yr));
    }
    const auto toneLinear=[&](std::uint8_t* dst,double z,double y,double x){
        double red,g,b;
        if(s.primaries==9){
            red=1.660491*x-.587641*y-.072850*z;g=-.124550*x+1.1329*y-.00835*z;b=-.018151*x-.100579*y+1.11873*z;
        }else if(s.primaries==12){
            red=1.22494*x-.22494*y;g=-.042057*x+1.042057*y;b=-.019638*x-.078636*y+1.098274*z;
        }else{red=x;g=y;b=z;}
        double scale=s.transfer==18?(1000./203)*std::pow(std::max(0.,.2126*red+.7152*g+.0722*b),.2):1.;
        const double peak=std::max({red,g,b})*scale;
        if(s.transfer!=8&&peak>.75)scale*=(1.-.25/(1.+4*(peak-.75)))/peak;
        auto encode=[&](double v){
            v=std::clamp(v*scale,0.,1.);
            return std::uint8_t(.5+255*(v<=.0031308?12.92*v:1.055*std::pow(v,1./2.4)-.055));
        };
        dst[0]=encode(b);dst[1]=encode(g);dst[2]=encode(red);
    };
    const auto tone=[&](std::uint8_t* dst,double b,double g,double red){
        toneLinear(dst,linear(b),linear(g),linear(red));
    };
    auto convert=[&](unsigned y,std::uint8_t* line){
        Axis ay{};if(!s.mono&&!rgb)ay=locate(y,s.sy,oy,r.planes[1].height);
        if(pairs){
            yuv::subsampled(r.planes,w,y,ay.a,ay.b,ay.frac,ox,d,s.full_range,s.matrix==1,line);
            return;
        }
        for(unsigned x=0;x<w;++x){
            const auto pos=std::size_t(y)*w+x;
            auto* dst=line+4*x;
            const int l=int(r.planes[0].samples[pos])-ymin;
            if(s.mono){
                if(!light.empty()){
                    const auto v=light[r.planes[0].samples[pos]];
                    toneLinear(dst,v,v,v);
                }else if(hdr)tone(dst,double(l)/yr,double(l)/yr,double(l)/yr);
                else dst[0]=dst[1]=dst[2]=channel(l,yr);
            }else if(s.matrix==16||s.matrix==17){
                // ITU-T H.273 reversible YCgCo-Re / YCgCo-Ro lifting.
                const int center=1<<(d-1);
                const int cg=int(r.planes[1].samples[pos])-center;
                const int co=int(r.planes[2].samples[pos])-center;
                const int t=l-(cg>>1), green=t+cg, blue=t-(co>>1), red=blue+co;
                const int range=(1<<(d-(s.matrix==16?2:1)))-1;
                if(hdr)tone(dst,double(blue)/range,double(green)/range,double(red)/range);
                else{dst[0]=channel(blue,range);dst[1]=channel(green,range);dst[2]=channel(red,range);}
            }else if(rgb){
                // AV1 identity orders the planes G, B, R.
                if(!light.empty())toneLinear(dst,light[r.planes[1].samples[pos]],light[r.planes[0].samples[pos]],
                                             light[r.planes[2].samples[pos]]);
                else if(hdr)tone(dst,double(int(r.planes[1].samples[pos])-ymin)/yr,double(l)/yr,
                            double(int(r.planes[2].samples[pos])-ymin)/yr);
                else{
                dst[0]=channel(int(r.planes[1].samples[pos])-ymin,yr);
                dst[1]=channel(l,yr);
                dst[2]=channel(int(r.planes[2].samples[pos])-ymin,yr);
                }
            }else{
                const int u=(s.sx?interp(r.planes[1],xs[x],ay):16*r.planes[1].samples[pos])-16*(1<<(d-1));
                const int v=(s.sx?interp(r.planes[2],xs[x],ay):16*r.planes[2].samples[pos])-16*(1<<(d-1));
                if(s.matrix==8){
                    const auto base=std::int64_t(l)*cr*16;
                    const auto range=std::int64_t(yr)*cr*16;
                    const auto blue=base-std::int64_t(u+v)*yr, green=base+std::int64_t(u)*yr, red=base+std::int64_t(v-u)*yr;
                    if(hdr)tone(dst,double(blue)/range,double(green)/range,double(red)/range);
                    else{dst[0]=channel(blue,range);dst[1]=channel(green,range);dst[2]=channel(red,range);}
                    dst[3]=255;
                    continue;
                }
                const auto a=std::int64_t(l)*cy;
                if(hdr)tone(dst,double(a+cb*u)/double(den),double(a-gu*u-gv*v)/double(den),double(a+cv*v)/double(den));
                else{dst[0]=channel(a+cb*u,den);dst[1]=channel(a-gu*u-gv*v,den);dst[2]=channel(a+cv*v,den);}
            }
            dst[3]=255;
        }
    };
    if(std::uint64_t(w)*h<524288)workers=1;
    // Opaque display grids only. Integrate the same quantized samples as
    // the full raster path, including chroma across tile boundaries, using
    // one temporary scanline and one row of accumulators per worker.
    heif_parallel_for(0,oh,workers,[&](std::size_t row){
        auto* out=im.pixels.data()+row*ow*4;
        if(w==ow&&h==oh){convert(unsigned(row),out);return;}
        using Sum=std::array<std::uint64_t,3>;
        std::vector<Sum> sums(ow);
        std::vector<std::uint8_t> line(4*w);
        const unsigned top=unsigned(row)*h,bottom=top+h;
        for(unsigned y=top/oh;y<=(bottom-1)/oh;y++){
            convert(y,line.data());
            const unsigned wy=std::min(bottom,(y+1)*oh)-std::max(top,y*oh);
            for(unsigned i=0;i<ow;i++){
                const unsigned left=i*w,right=left+w;
                unsigned total[3]{};
                for(unsigned x=left/ow;x<=(right-1)/ow;x++){
                    const unsigned wx=std::min(right,(x+1)*ow)-std::max(left,x*ow);
                    for(unsigned c=0;c<3;c++)total[c]+=line[4*x+c]*wx;
                }
                for(unsigned c=0;c<3;c++)sums[i][c]+=std::uint64_t(total[c])*wy;
            }
        }
        const auto area=std::uint64_t(w)*h;
        for(unsigned i=0;i<ow;i++){
            for(unsigned c=0;c<3;c++)out[4*i+c]=std::uint8_t((sums[i][c]+area/2)/area);
            out[4*i+3]=255;
        }
    });
    return im;
}
}
