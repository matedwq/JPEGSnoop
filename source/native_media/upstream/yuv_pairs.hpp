#pragma once
#include "pixel_ops.hpp"
#if defined(__APPLE__) && defined(CPV_ARM64)
#include "arch/arm64/neon.hpp"
#endif
#include <algorithm>
#include <cstdint>

namespace cpv::yuv {
// SDR BT.601 and BT.709, tight 4:2:0 or 4:2:2 rows. Interpolate two
// neighbouring luma pixels from a rolling triplet of chroma columns.
// Intermediate weights sum to 16. There is no intermediate rounding.
struct Row {
    const std::uint16_t *y,*u0,*u1,*v0,*v1;
    unsigned width,vertical,horizontal;
    std::uint8_t* out;

    template<int depth,bool full,bool hd>
    void convert(unsigned begin=0,unsigned end=~0u)const{
        using Wide=std::int64_t;
        constexpr Wide k=10000,kr=hd?2126:2990,kb=hd?722:1140,kg=k-kr-kb;
        constexpr int step=1<<(depth-8),base=full?0:16*step;
        constexpr Wide yr=full?(1<<depth)-1:219*step,cr=full?(1<<depth)-1:224*step;
        constexpr Wide den=yr*16*cr*k*kg;
        auto channel=[](Wide n)->std::uint8_t{
            if(n<=0)return 0;
            if(n>=den)return 255;
            return std::uint8_t((n*255+den/2)/den);
        };
        auto pixel=[&](unsigned x,int u,int v){
            const Wide l=(int(y[x])-base)*(16*cr*k*kg);
            auto dst=out+4*x;
            dst[0]=channel(l+2*(k-kb)*yr*kg*u);
            dst[1]=channel(l-2*kb*(k-kb)*yr*u-2*kr*(k-kr)*yr*v);
            dst[2]=channel(l+2*(k-kr)*yr*kg*v);
            dst[3]=255;
        };
        struct Pair{int u,v;};
        auto load=[&](unsigned i){
            const int t=int(vertical);
            constexpr int mid=1<<(depth+1);
            return Pair{(4-t)*u0[i]+t*u1[i]-mid,(4-t)*v0[i]+t*v1[i]-mid};
        };
        auto cur=load(begin/2),prev=begin?load(begin/2-1):cur;
        for(unsigned x=begin;x<std::min(width,end);x+=2){
            const auto next=x+2<width?load(x/2+1):cur;
            if(horizontal){
                pixel(x,prev.u+3*cur.u,prev.v+3*cur.v);
                if(x+1<width)pixel(x+1,3*cur.u+next.u,3*cur.v+next.v);
            }else{
                pixel(x,4*cur.u,4*cur.v);
                if(x+1<width)pixel(x+1,2*(cur.u+next.u),2*(cur.v+next.v));
            }
            prev=cur;cur=next;
        }
    }
    template<int depth>
    void dispatch(bool full,bool hd)const{
        if(full){
            if(hd)convert<depth,true,true>();else convert<depth,true,false>();
        }else{
            if(hd)convert<depth,false,true>();else convert<depth,false,false>();
        }
    }
};

#ifdef CPV_AMD64
void avx2_8bit(const Row&,bool full,bool hd);
#endif

#if defined(__APPLE__) && defined(CPV_ARM64)
#include "arch/arm64/yuv_neon.inc"
#endif
template<class Planes>
void subsampled(const Planes& planes,unsigned width,unsigned y,unsigned a,unsigned b,
                unsigned vertical,unsigned horizontal,unsigned depth,bool full,bool hd,std::uint8_t* dst){
    auto line=[&](unsigned c,unsigned j){return planes[c].samples.data()+std::size_t(j)*planes[c].width;};
    const Row row{line(0,y),line(1,a),line(1,b),line(2,a),line(2,b),width,vertical,horizontal,dst};
#ifdef CPV_AMD64
    if(depth==8&&width>=32&&pixel_ops::features().avx2){
        avx2_8bit(row,full,hd);
        return;
    }
#endif
#if defined(__APPLE__) && defined(CPV_ARM64)
    if(width>=32&&pixel_ops::features().neon){
        if(depth==8)neon_row<8>(row,full,hd);
        else if(depth==10)neon_row<10>(row,full,hd);
        else neon_row<12>(row,full,hd);
        return;
    }
#endif
    if(depth==8)row.dispatch<8>(full,hd);
    else if(depth==10)row.dispatch<10>(full,hd);
    else row.dispatch<12>(full,hd);
}
}
