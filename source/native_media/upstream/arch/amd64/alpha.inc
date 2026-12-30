    const auto full=_mm_set1_epi8(-1);
    while(n>=64){
        auto a=_mm_loadu_si128(reinterpret_cast<const __m128i*>(p));
        for(unsigned i=16;i<64;i+=16)
            a=_mm_and_si128(a,_mm_loadu_si128(reinterpret_cast<const __m128i*>(p+i)));
        if((_mm_movemask_epi8(_mm_cmpeq_epi8(a,full))&0x8888)!=0x8888)return true;
        p+=64;n-=64;
    }
