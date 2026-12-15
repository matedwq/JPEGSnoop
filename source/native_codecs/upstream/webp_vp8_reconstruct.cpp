#include "webp_vp8.hpp"
#include <algorithm>
#include <numeric>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* why){throw std::runtime_error(why);}
using Wide=std::int64_t;
using Line=std::array<Wide,4>;
Wide floor_shift(Wide x,unsigned n){const Wide d=Wide(1)<<n;return x>=0?x/d:-((-x+d-1)/d);}
std::uint8_t clip(Wide x){return static_cast<std::uint8_t>(std::clamp<Wide>(x,0,255));}
Line dct_line(const Line& x){
    const auto even0=x[0]+x[2],even1=x[0]-x[2];
    const auto odd0=floor_shift(x[1]*35468,16)-x[3]-floor_shift(x[3]*20091,16);
    const auto odd1=x[1]+floor_shift(x[1]*20091,16)+floor_shift(x[3]*35468,16);
    return {even0+odd1,even1+odd0,even1-odd0,even0-odd1};
}
Line wht_line(const Line& x){
    const auto a=x[0]+x[3],b=x[1]+x[2],c=x[1]-x[2],d=x[0]-x[3];
    // RFC 6386 section 14.3: output indices 2 and 3 are a-b and d-c.
    return {a+b,d+c,a-b,d-c};
}
template<typename F> Vp8TransformBlock transform(const Vp8TransformBlock& in,F fn,int rounding){
    std::array<Wide,16> work{};
    for(unsigned x=0;x<4;++x){
        const auto v=fn(Line{in[x],in[4+x],in[8+x],in[12+x]});
        for(unsigned y=0;y<4;++y)work[y*4+x]=v[y];
    }
    Vp8TransformBlock out{};
    for(unsigned y=0;y<4;++y){
        const auto v=fn(Line{work[y*4],work[y*4+1],work[y*4+2],work[y*4+3]});
        for(unsigned x=0;x<4;++x){
            const auto z=floor_shift(v[x]+rounding,3);
            if(z<INT32_MIN||z>INT32_MAX)fail("VP8 inverse transform range");
            out[y*4+x]=static_cast<std::int32_t>(z);
        }
    }
    return out;
}
int a2(int a,int b){return (a+b+1)/2;}
int a3(int a,int b,int c){return (a+2*b+c+2)/4;}
Vp8Plane plane(unsigned w,unsigned h,unsigned stride,unsigned ph){
    if(!w||!h||stride<w||ph<h||std::uint64_t(stride)*ph>256u*1024u*1024u)fail("VP8 plane budget");
    return {w,h,stride,ph,std::vector<std::uint8_t>(std::size_t(stride)*ph)};
}
int get(const Vp8Plane& p,unsigned x,unsigned y){return p.pixels[std::size_t(y)*p.stride+x];}
int top(const Vp8Plane& p,unsigned x,unsigned y){return y?get(p,std::min(x,p.stride-1),y-1):127;}
int left(const Vp8Plane& p,unsigned x,unsigned y){return x?get(p,x-1,y):129;}
int corner(const Vp8Plane& p,unsigned x,unsigned y){return !y?127:!x?129:get(p,x-1,y-1);}
void put(Vp8Plane& p,unsigned x,unsigned y,int v){p.pixels[std::size_t(y)*p.stride+x]=clip(v);}
void predict_whole(Vp8Plane& p,unsigned x,unsigned y,unsigned n,Vp8Mode m){
    int dc=128;
    if(m==Vp8Mode::dc){
        unsigned sum=0,count=0;
        if(y){for(unsigned i=0;i<n;++i)sum+=top(p,x+i,y);count+=n;}
        if(x){for(unsigned i=0;i<n;++i)sum+=left(p,x,y+i);count+=n;}
        if(count)dc=static_cast<int>((sum+count/2)/count);
    }
    std::array<int,16> t{},l{};
    for(unsigned i=0;i<n;++i){t[i]=top(p,x+i,y);l[i]=left(p,x,y+i);}
    const int c=corner(p,x,y);
    for(unsigned j=0;j<n;++j)for(unsigned i=0;i<n;++i){
        int v;
        switch(m){
        case Vp8Mode::dc:v=dc;break;
        case Vp8Mode::vertical:v=t[i];break;
        case Vp8Mode::horizontal:v=l[j];break;
        case Vp8Mode::true_motion:v=t[i]+l[j]-c;break;
        default:fail("VP8 whole predictor");
        }
        put(p,x+i,y+j,v);
    }
}
void add(Vp8Plane& p,unsigned x,unsigned y,const Vp8TransformBlock& coeff){
    const auto v=vp8_inverse_dct(coeff);
    for(unsigned j=0;j<4;++j)for(unsigned i=0;i<4;++i)
        p.pixels[std::size_t(y+j)*p.stride+x+i]=clip(Wide(get(p,x+i,y+j))+v[j*4+i]);
}
}
Vp8TransformBlock vp8_inverse_dct(const Vp8TransformBlock& b){return transform(b,dct_line,4);}
Vp8TransformBlock vp8_inverse_wht(const Vp8TransformBlock& b){return transform(b,wht_line,3);}
std::array<std::uint8_t,16> vp8_predict4(unsigned m,const std::array<std::uint8_t,8>& t,
    const std::array<std::uint8_t,4>& l,std::uint8_t c){
    if(m>9)fail("VP8 subblock predictor");
    std::array<std::uint8_t,16> p{};
    const int dc=(std::accumulate(t.begin(),t.begin()+4,0)+std::accumulate(l.begin(),l.end(),0)+4)/8;
    // Signed coordinates on the upper-left diagonal: 0=corner, +1=top0, -1=left0.
    auto diag=[&](int n)->int{return n==0?c:n>0?t[std::min(n-1,7)]:l[std::min(-n-1,3)];};
    auto smooth=[&](int n){return a3(diag(n-1),diag(n),diag(n+1));};
    auto upper=[&](unsigned n)->int{return t[std::min(n,7u)];};
    auto lower=[&](unsigned n)->int{return l[std::min(n,3u)];};
    for(int y=0;y<4;++y)for(int x=0;x<4;++x){
        int v=0;
        switch(m){
        case 0:v=dc;break;
        case 1:v=l[y]+t[x]-c;break;
        case 2:v=smooth(x+1);break;
        case 3:v=smooth(-y-1);break;
        case 4:{unsigned k=x+y;v=a3(upper(k),upper(k+1),upper(k+2));break;}
        case 5:v=smooth(x-y);break;
        case 6:{
            int z=2*x-y;
            if(z>=0)v=z%2?smooth((z+1)/2):a2(diag(z/2),diag(z/2+1));
            else v=smooth(z+1<0?z+1:0);
            break;
        }
        case 7:{
            unsigned k=x+y/2;
            v=(y%2|| (y==2&&x==3))?a3(upper(k),upper(k+1),upper(k+2)):a2(upper(k),upper(k+1));
            if(x==3&&y>=2)v=a3(upper(4+(y-2)),upper(5+(y-2)),upper(6+(y-2)));
            break;
        }
        case 8:{
            int z=2*y-x;
            if(z>=0)v=z%2?smooth(-(z+1)/2):a2(diag(-z/2),diag(-z/2-1));
            else v=smooth(-z-1);
            break;
        }
        case 9:{unsigned k=y+x/2;v=x%2?a3(lower(k),lower(k+1),lower(k+2)):a2(lower(k),lower(k+1));break;}
        }
        p[y*4+x]=clip(v);
    }
    return p;
}
Vp8Yuv reconstruct_vp8(const Vp8ResidualFrame& f){
    const auto& m=f.modes;const auto w=m.header.width,h=m.header.height;
    if(!w||!h||m.mb_width!=(w+15)/16||m.mb_height!=(h+15)/16||
       std::uint64_t(w)*h>256u*1024u*1024u/4||
       f.residuals.size()!=std::size_t(m.mb_width)*m.mb_height||m.macroblocks.size()!=f.residuals.size())
        fail("VP8 reconstruction geometry");
    Vp8Yuv out{plane(w,h,m.mb_width*16,m.mb_height*16),
        plane((w+1)/2,(h+1)/2,m.mb_width*8,m.mb_height*8),
        plane((w+1)/2,(h+1)/2,m.mb_width*8,m.mb_height*8)};
    for(unsigned my=0;my<m.mb_height;++my)for(unsigned mx=0;mx<m.mb_width;++mx){
        const auto index=std::size_t(my)*m.mb_width+mx;
        const auto& mb=m.macroblocks[index];const auto& r=f.residuals[index];
        if(mb.segment>=4||r.has_y2!=(mb.y!=Vp8Mode::blocks))fail("VP8 reconstruction mode");
        const auto& q=f.quant[mb.segment];const unsigned x=mx*16,y=my*16;
        Vp8TransformBlock ydc{};
        if(r.has_y2){
            predict_whole(out.y,x,y,16,mb.y);
            ydc=vp8_inverse_wht(vp8_dequantize(r.blocks[0],q.y2_dc,q.y2_ac));
        }
        std::array<std::uint8_t,4> right{};
        for(unsigned i=0;i<4;++i)right[i]=static_cast<std::uint8_t>(top(out.y,x+16+i,y));
        for(unsigned sy=0;sy<4;++sy)for(unsigned sx=0;sx<4;++sx){
            unsigned bx=x+sx*4,by=y+sy*4,k=sy*4+sx;
            if(!r.has_y2){
                std::array<std::uint8_t,8> t{};std::array<std::uint8_t,4> l{};
                for(unsigned i=0;i<4;++i){
                    t[i]=static_cast<std::uint8_t>(top(out.y,bx+i,by));
                    t[4+i]=sx==3?right[i]:static_cast<std::uint8_t>(top(out.y,bx+4+i,by));
                    l[i]=static_cast<std::uint8_t>(left(out.y,bx,by+i));
                }
                const auto p=vp8_predict4(mb.subblock[k],t,l,static_cast<std::uint8_t>(corner(out.y,bx,by)));
                for(unsigned j=0;j<4;++j)for(unsigned i=0;i<4;++i)put(out.y,bx+i,by+j,p[j*4+i]);
            }
            auto coeff=vp8_dequantize(r.blocks[1+k],q.y_dc,q.y_ac);
            if(r.has_y2)coeff[0]=ydc[k];
            add(out.y,bx,by,coeff);
        }
        auto chroma=[&](Vp8Plane& p,unsigned start){
            const unsigned cx=mx*8,cy=my*8;
            predict_whole(p,cx,cy,8,mb.uv);
            for(unsigned sy=0;sy<2;++sy)for(unsigned sx=0;sx<2;++sx)
                add(p,cx+sx*4,cy+sy*4,vp8_dequantize(r.blocks[start+sy*2+sx],q.uv_dc,q.uv_ac));
        };
        chroma(out.u,17);chroma(out.v,21);
    }
    return out;
}
Vp8Yuv decode_vp8_unfiltered(std::span<const std::uint8_t> payload){return reconstruct_vp8(read_vp8_residuals(payload));}
}
