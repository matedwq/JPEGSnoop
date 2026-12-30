// Included inside cpv::yuv. Eight pixels from four 4:2:0 or 4:2:2 pairs.
// Keep the full interpolation weights. Q21 products fit int32 even on
// out-of-gamut colors (absolute RGB code below 600 for both matrices).
template<int depth,bool full,bool hd>
inline void neon_pairs(const Row& row){
    constexpr int k=10000,kr=hd?2126:2990,kb=hd?722:1140,kg=k-kr-kb;
    constexpr int step=1<<(depth-8),yr=full?(1<<depth)-1:219*step,cr=full?(1<<depth)-1:224*step;
    constexpr int q=1<<21;
    constexpr auto scaled=[](std::int64_t n,std::int64_t d){return int((n*255*q+d/2)/d);};
    constexpr int cy=scaled(1,yr),cb=scaled(2*(k-kb),16LL*k*cr),rv=scaled(2*(k-kr),16LL*k*cr);
    constexpr int gu=scaled(2*kb*(k-kb),16LL*k*kg*cr),gv=scaled(2*kr*(k-kr),16LL*k*kg*cr);
    // Each coefficient differs by at most half a unit. The maximum
    // combined error is (256 + 2048 + 2048) * step / 2 in Q21.
    constexpr int error=2176*step;
    const auto weight=std::int16_t(row.vertical);
    row.convert<depth,full,hd>(0,2);
    unsigned x=2;
    for(;x+14<=row.width;x+=8){
        auto chroma=[&](const std::uint16_t* top,const std::uint16_t* bottom){
            auto i=x/2-1;
            auto a=vreinterpretq_s16_u16(vld1q_u16(top+i));
            auto b=vreinterpretq_s16_u16(vld1q_u16(bottom+i));
            auto t=vmlaq_n_s16(vshlq_n_s16(a,2),vsubq_s16(b,a),weight);
            t=vsubq_s16(t,vdupq_n_s16(1<<(depth+1)));
            auto center=vextq_s16(t,t,1),right=vextq_s16(t,t,2);
            if(row.horizontal){
                auto z=vmulq_n_s16(center,3);
                return vzip1q_s16(vaddq_s16(z,t),vaddq_s16(z,right));
            }
            return vzip1q_s16(vshlq_n_s16(center,2),vshlq_n_s16(vaddq_s16(center,right),1));
        };
        auto u=chroma(row.u0,row.u1),v=chroma(row.v0,row.v1);
        auto y=vreinterpretq_s16_u16(vld1q_u16(row.y+x));
        if constexpr(!full)y=vsubq_s16(y,vdupq_n_s16(16*step));
        auto four=[&](int32x4_t luma,int32x4_t blue,int32x4_t red,unsigned start){
            auto base=vmlaq_n_s32(vdupq_n_s32(q/2),luma,cy);
            auto uncertain=vdupq_n_u32(0);
            auto code=[&](int32x4_t value){
                auto frac=vandq_s32(vaddq_s32(value,vdupq_n_s32(error)),vdupq_n_s32(q-1));
                uncertain=vorrq_u32(uncertain,vcleq_s32(frac,vdupq_n_s32(2*error)));
                return vminq_s32(vdupq_n_s32(255),vmaxq_s32(vdupq_n_s32(0),vshrq_n_s32(value,21)));
            };
            auto b=code(vmlaq_n_s32(base,blue,cb));
            auto g=code(vmlsq_n_s32(vmlsq_n_s32(base,blue,gu),red,gv));
            auto r=code(vmlaq_n_s32(base,red,rv));
            auto bg=vorrq_s32(b,vshlq_n_s32(g,8));
            auto ra=vorrq_s32(vshlq_n_s32(r,16),vdupq_n_s32(-16777216));
            vst1q_u8(row.out+4*start,vreinterpretq_u8_s32(vorrq_s32(bg,ra)));
            if(vmaxvq_u32(uncertain))row.convert<depth,full,hd>(start,start+4);
        };
        four(vmovl_s16(vget_low_s16(y)),vmovl_s16(vget_low_s16(u)),vmovl_s16(vget_low_s16(v)),x);
        four(vmovl_high_s16(y),vmovl_high_s16(u),vmovl_high_s16(v),x+4);
    }
    row.convert<depth,full,hd>(x);
}
template<int depth>inline void neon_row(const Row& row,bool full,bool hd){
    if(full){
        if(hd)neon_pairs<depth,true,true>(row);else neon_pairs<depth,true,false>(row);
    }else{
        if(hd)neon_pairs<depth,false,true>(row);else neon_pairs<depth,false,false>(row);
    }
}
