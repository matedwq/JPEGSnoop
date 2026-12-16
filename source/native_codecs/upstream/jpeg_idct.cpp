#include "jpeg_idct.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>
#ifndef CPV_JPEG_FORCE_SCALAR
#if defined(_MSC_VER)
#include <intrin.h>
#else
#include <cpuid.h>
#endif
#endif
namespace cpv::jpeg_idct {
const Basis& basis(){
    static const auto t=[]{
        Basis a{};
        for(unsigned x=0;x<8;++x)for(unsigned u=0;u<8;++u)
            a[u][x]=(u?1.0:std::sqrt(0.5))*std::cos((2*x+1)*u*std::numbers::pi/16.0);
        return a;
    }();
    return t;
}
namespace {
std::uint8_t sample(double v){return static_cast<std::uint8_t>(std::lround(std::clamp(v,0.0,255.0)));}
bool dc_only(const Block& c){return std::all_of(c.begin()+1,c.end(),[](int v){return v==0;});}
Samples dc(const Block& c){Samples r{};r.fill(sample(128.0+c[0]/8.0));return r;}
#ifndef CPV_JPEG_FORCE_SCALAR
bool detect() noexcept{
#if defined(_MSC_VER)
    int r[4]{};__cpuid(r,0);if(r[0]<7)return false;
    __cpuidex(r,1,0);const auto flags=static_cast<unsigned>(r[2]);
    if((flags&0x1c000000u)!=0x1c000000u)return false;
    if((_xgetbv(0)&6)!=6)return false;
    __cpuidex(r,7,0);return (static_cast<unsigned>(r[1])&32u)!=0;
#else
    unsigned a=0,b=0,c=0,d=0;
    if(__get_cpuid_max(0,nullptr)<7||!__get_cpuid(1,&a,&b,&c,&d))return false;
    if((c&0x1c000000u)!=0x1c000000u)return false;
    unsigned lo=0,hi=0;
    __asm__ volatile("xgetbv":"=a"(lo),"=d"(hi):"c"(0));
    if((lo&6)!=6)return false;
    __cpuid_count(7,0,a,b,c,d);return (b&32u)!=0;
#endif
}
#endif
}
bool avx2_available() noexcept{
#ifdef CPV_JPEG_FORCE_SCALAR
    return false;
#else
    static const bool available=detect();return available;
#endif
}
Samples scalar(const Block& c){
    if(dc_only(c))return dc(c);
    const auto& a=basis();Samples result{};
    std::array<std::array<double,8>,8> tmp{};
    for(unsigned v=0;v<8;++v)for(unsigned x=0;x<8;++x)
        for(unsigned u=0;u<8;++u)tmp[v][x]+=a[u][x]*c[v*8+u];
    for(unsigned y=0;y<8;++y)for(unsigned x=0;x<8;++x){
        double sum=0;for(unsigned v=0;v<8;++v)sum+=a[v][y]*tmp[v][x];
        result[y*8+x]=sample(128.0+sum*0.25);
    }
    return result;
}
Samples transform(const Block& c){
    if(dc_only(c))return dc(c);
#ifndef CPV_JPEG_FORCE_SCALAR
    if(avx2_available())return avx2_kernel(c,basis());
#endif
    return scalar(c);
}
}
