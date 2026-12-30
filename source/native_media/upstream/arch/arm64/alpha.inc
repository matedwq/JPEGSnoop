    // The high byte of every little-endian BGRA word must be FF.
    // Combine four loads before reducing, without a deinterleave.
#ifdef __APPLE__
    // Reduce once per cache-sized band for large opaque photos. Check
    // the first vector immediately so masks with a clear border stay cheap.
    if(n>=64){
        auto a=vandq_u8(vld1q_u8(p),vld1q_u8(p+16));
        auto b=vandq_u8(vld1q_u8(p+32),vld1q_u8(p+48));
        if(vminvq_u32(vreinterpretq_u32_u8(vandq_u8(a,b)))<0xff000000u)return true;
        p+=64;n-=64;
    }
    while(n>=1024){
        auto a=vdupq_n_u8(255),b=a,c=a,d=a;
        for(unsigned i=0;i<1024;i+=64){
            a=vandq_u8(a,vld1q_u8(p+i));b=vandq_u8(b,vld1q_u8(p+i+16));
            c=vandq_u8(c,vld1q_u8(p+i+32));d=vandq_u8(d,vld1q_u8(p+i+48));
        }
        const auto all=vandq_u8(vandq_u8(a,b),vandq_u8(c,d));
        if(vminvq_u32(vreinterpretq_u32_u8(all))<0xff000000u)return true;
        p+=1024;n-=1024;
    }
#endif
    while(n>=64){
        auto a=vandq_u8(vld1q_u8(p),vld1q_u8(p+16));
        auto b=vandq_u8(vld1q_u8(p+32),vld1q_u8(p+48));
        if(vminvq_u32(vreinterpretq_u32_u8(vandq_u8(a,b)))<0xff000000u)return true;
        p+=64;n-=64;
    }
