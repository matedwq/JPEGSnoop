#pragma once
#include "neon.hpp"
#include <cstring>
#include "../../decode_policy.hpp"

namespace cpv::pixel_ops {
// Keep BGRA interleaved throughout. Each 16-byte load supplies four
// columns. AND detects any non-opaque alpha while those bytes are hot.
// No intermediate rounding, including at shared fractional boundaries.
template<bool CheckAlpha>
inline bool vertical_bgra(const std::uint8_t* src,std::size_t stride,unsigned width,
                          unsigned end,unsigned top,unsigned bottom,unsigned scale,unsigned* out){
    auto all=vdupq_n_u8(255);
    unsigned x=0;
    for(;x+4<=width;x+=4){
        const auto* row=src+4*x;
        auto first=vld1q_u8(row),last=vld1q_u8(row+end*stride);
        if constexpr(CheckAlpha)all=vandq_u8(all,vandq_u8(first,last));
        auto lo=vdupq_n_u16(0),hi=vdupq_n_u16(0);
        for(unsigned j=1;j<end;++j){
            auto v=vld1q_u8(row+j*stride);
            if constexpr(CheckAlpha)all=vandq_u8(all,v);
            lo=vaddw_u8(lo,vget_low_u8(v));
            hi=vaddw_u8(hi,vget_high_u8(v));
        }
        auto store=[&](unsigned* dst,uint8x8_t a,uint8x8_t b,uint16x8_t sum){
            const auto l=vmovl_u8(a),r=vmovl_u8(b);
            auto total=[&](uint16x4_t u,uint16x4_t v,uint16x4_t s){
                auto edges=vmlal_n_u16(vmull_n_u16(u,std::uint16_t(top)),v,std::uint16_t(bottom));
                return vmlal_n_u16(edges,s,std::uint16_t(scale));
            };
            vst1q_u32(dst,total(vget_low_u16(l),vget_low_u16(r),vget_low_u16(sum)));
            vst1q_u32(dst+4,total(vget_high_u16(l),vget_high_u16(r),vget_high_u16(sum)));
        };
        store(out+4*x,vget_low_u8(first),vget_low_u8(last),lo);
        store(out+4*x+8,vget_high_u8(first),vget_high_u8(last),hi);
    }
    if constexpr(CheckAlpha)if(vminvq_u32(vreinterpretq_u32_u8(all))<0xff000000u)return false;
    for(;x<width;++x){
        const auto* p=src+4*x;
        if constexpr(CheckAlpha)for(unsigned j=0;j<=end;++j)if(p[j*stride+3]!=255)return false;
        for(unsigned k=0;k<3;++k){
            unsigned v=p[k]*top+p[end*stride+k]*bottom;
            for(unsigned j=1;j<end;++j)v+=p[j*stride+k]*scale;
            out[4*x+k]=v;
        }
    }
    return true;
}

// Four 32-bit channels per source column. RGB accumulates colour * alpha
// before weighting. Alpha alone uses the same weights as opaque colour.
inline void vertical_alpha(const std::uint8_t* src,std::size_t stride,unsigned width,
                           unsigned end,unsigned top,unsigned bottom,unsigned scale,unsigned* out){
    unsigned x=0;
    for(;x+8<=width;x+=8){
        uint32x4x4_t lo{},hi{};
        // Interior rows share the same area weight. Widen byte products
        // before summing and apply that factor once per column.
        for(unsigned j=1;j<end;++j){
            const auto p=vld4_u8(src+j*stride+4*x);
            for(unsigned k=0;k<4;++k){
                auto v=k==3?vmovl_u8(p.val[3]):vmull_u8(p.val[k],p.val[3]);
                lo.val[k]=vaddw_u16(lo.val[k],vget_low_u16(v));
                hi.val[k]=vaddw_u16(hi.val[k],vget_high_u16(v));
            }
        }
        const auto first=vld4_u8(src+4*x),last=vld4_u8(src+end*stride+4*x);
        for(unsigned k=0;k<4;++k){
            auto a=k==3?vmovl_u8(first.val[3]):vmull_u8(first.val[k],first.val[3]);
            auto b=k==3?vmovl_u8(last.val[3]):vmull_u8(last.val[k],last.val[3]);
            auto l=vmlal_n_u16(vmull_n_u16(vget_low_u16(a),std::uint16_t(top)),vget_low_u16(b),std::uint16_t(bottom));
            auto h=vmlal_n_u16(vmull_n_u16(vget_high_u16(a),std::uint16_t(top)),vget_high_u16(b),std::uint16_t(bottom));
            lo.val[k]=vmlaq_n_u32(l,lo.val[k],scale);
            hi.val[k]=vmlaq_n_u32(h,hi.val[k],scale);
        }
        vst4q_u32(out+4*x,lo);
        vst4q_u32(out+4*x+16,hi);
    }
    for(;x<width;++x){
        auto* dst=out+4*x;
        dst[0]=dst[1]=dst[2]=dst[3]=0;
        for(unsigned j=0;j<=end;++j){
            const auto* p=src+j*stride+4*x;
            const auto w=(!j?top:j==end?bottom:scale)*p[3];
            for(unsigned k=0;k<3;++k)dst[k]+=w*p[k];
            dst[3]+=w;
        }
    }
}

// Eight adjacent columns at a time. At most 256 whole rows contribute
// to a 16-bit partial sum. A weighted column fits 32 bits (255 * height).
template<unsigned Step>
inline void vertical_sums(const std::uint8_t* src,std::size_t stride,unsigned width,
                          unsigned end,unsigned top,unsigned bottom,unsigned scale,unsigned* out){
    if constexpr(Step==4){
        vertical_bgra<false>(src,stride,width,end,top,bottom,scale,out);
        return;
    }
    auto load=[](const std::uint8_t* p){
        if constexpr(Step==3)return vld3_u8(p);
        else return vld4_u8(p);
    };
    unsigned x=0;
    for(;x+8<=width;x+=8){
        const auto* row=src+x*Step;
        auto first=load(row),last=load(row+end*stride);
        uint16x8_t sum[3]={vdupq_n_u16(0),vdupq_n_u16(0),vdupq_n_u16(0)};
        for(unsigned j=1;j<end;++j){
            auto v=load(row+j*stride);
            for(unsigned k=0;k<3;++k)sum[k]=vaddw_u8(sum[k],v.val[k]);
        }
        uint32x4x4_t lo{},hi{};
        for(unsigned k=0;k<3;++k){
            auto l=vmovl_u8(first.val[k]),r=vmovl_u8(last.val[k]);
            auto total=[&](uint16x4_t a,uint16x4_t b,uint16x4_t c){
                auto ends=vmlal_n_u16(vmull_n_u16(a,std::uint16_t(top)),b,std::uint16_t(bottom));
                return vmlal_n_u16(ends,c,std::uint16_t(scale));
            };
            lo.val[k]=total(vget_low_u16(l),vget_low_u16(r),vget_low_u16(sum[k]));
            hi.val[k]=total(vget_high_u16(l),vget_high_u16(r),vget_high_u16(sum[k]));
        }
        vst4q_u32(out+4*x,lo);
        vst4q_u32(out+4*x+16,hi);
    }
    for(;x<width;++x)for(unsigned k=0;k<3;++k){
        auto p=src+x*Step+k;
        unsigned v=p[0]*top+p[end*stride]*bottom;
        for(unsigned j=1;j<end;++j)v+=p[j*stride]*scale;
        out[4*x+k]=v;
    }
}

template<bool Alpha>
inline uint32x4_t weighted_span(const std::uint8_t* row,unsigned first,unsigned last,
                               unsigned left,unsigned right,unsigned scale) noexcept{
    auto term=[&](unsigned x){
        std::uint32_t bits;
        std::memcpy(&bits,row+x*4,4);
        auto bytes=vreinterpret_u8_u32(vdup_n_u32(bits));
        auto values=vget_low_u16(vmovl_u8(bytes));
        if constexpr(Alpha){
            // Each channel times A. Lane 3 carries A itself.
            return vmull_n_u16(vset_lane_u16(1,values,3),std::uint16_t(bits>>24));
        }
        return vmovl_u16(values);
    };
    auto v=vmulq_n_u32(term(first),left);
    if(first!=last){
        v=vmlaq_n_u32(v,term(last),right);
        if(first+1<last){
            auto sum=vdupq_n_u32(0);
            unsigned i=first+1;
            // Combine four contiguous pixels per load. In the alpha
            // variant the fourth lane contributes A rather than A*A.
            for(;i+4<=last;i+=4){
                auto block=vld1q_u8(row+i*4);
                uint16x8_t lo,hi;
                if constexpr(Alpha){
                    static constexpr std::uint8_t indices[]={3,3,3,3,7,7,7,7,11,11,11,11,15,15,15,15};
                    auto a=vqtbl1q_u8(block,vld1q_u8(indices));
                    auto rgb1=vreinterpretq_u8_u32(vorrq_u32(vandq_u32(vreinterpretq_u32_u8(block),
                        vdupq_n_u32(0xffffff)),vdupq_n_u32(0x1000000)));
                    lo=vmull_u8(vget_low_u8(rgb1),vget_low_u8(a));
                    hi=vmull_u8(vget_high_u8(rgb1),vget_high_u8(a));
                }else{
                    lo=vmovl_u8(vget_low_u8(block));hi=vmovl_u8(vget_high_u8(block));
                }
                sum=vaddw_u16(sum,vget_low_u16(lo));
                sum=vaddw_u16(sum,vget_high_u16(lo));
                sum=vaddw_u16(sum,vget_low_u16(hi));
                sum=vaddw_u16(sum,vget_high_u16(hi));
            }
            for(;i<last;++i)sum=vaddq_u32(sum,term(i));
            v=vmlaq_n_u32(v,sum,scale);
        }
    }
    return v;
}
// Integrate only full interior pixels. Boundary weights remain exact in the
// caller. Each component sum is bounded by 65536 * 255 * 255 < 2^32.
template<unsigned Step,bool Alpha>
inline unsigned accumulate_row(const std::uint8_t* row,unsigned x,unsigned end,unsigned* sum) noexcept{
    if(end<=x||end-x<8||decode_policy.scalar)return x;
    while(end-x>=16){
        uint8x16_t b,g,r,a;
        if constexpr(Step==4){
            const auto p=vld4q_u8(row+4*x);
            b=p.val[0];g=p.val[1];r=p.val[2];a=p.val[3];
        }else{
            static_assert(Step==3&&!Alpha);
            const auto p=vld3q_u8(row+3*x);
            b=p.val[0];g=p.val[1];r=p.val[2];
        }
        if constexpr(Alpha){
            auto weighted=[&](uint8x16_t v){
                auto lo=vmull_u8(vget_low_u8(v),vget_low_u8(a));
                auto hi=vmull_u8(vget_high_u8(v),vget_high_u8(a));
                return vaddvq_u32(vpadalq_u16(vpaddlq_u16(lo),hi));
            };
            sum[0]+=weighted(b);sum[1]+=weighted(g);sum[2]+=weighted(r);sum[3]+=vaddlvq_u8(a);
        }else{
            sum[0]+=vaddlvq_u8(b);sum[1]+=vaddlvq_u8(g);sum[2]+=vaddlvq_u8(r);
        }
        x+=16;
    }
    if(end-x>=8){
        uint8x8_t b,g,r,a;
        if constexpr(Step==4){
            auto p=vld4_u8(row+4*x);
            b=p.val[0];g=p.val[1];r=p.val[2];a=p.val[3];
        }else{
            auto p=vld3_u8(row+3*x);
            b=p.val[0];g=p.val[1];r=p.val[2];
        }
        if constexpr(Alpha){
            sum[0]+=vaddlvq_u16(vmull_u8(b,a));
            sum[1]+=vaddlvq_u16(vmull_u8(g,a));
            sum[2]+=vaddlvq_u16(vmull_u8(r,a));
            sum[3]+=vaddlv_u8(a);
        }else{
            sum[0]+=vaddlv_u8(b);sum[1]+=vaddlv_u8(g);sum[2]+=vaddlv_u8(r);
        }
        x+=8;
    }
    return x;
}
}
