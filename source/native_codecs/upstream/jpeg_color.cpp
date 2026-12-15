#include "jpeg_color.hpp"
#include "jpeg_idct.hpp"
#include <algorithm>
#include <cmath>
namespace cpv::jpeg_color {
namespace {
std::uint8_t sample(double v){return static_cast<std::uint8_t>(std::lround(std::clamp(v,0.0,255.0)));}
}
void scalar(const std::uint8_t* y,const std::uint8_t* cb,const std::uint8_t* cr,std::uint8_t* dst,std::size_t n){
    for(std::size_t i=0;i<n;++i){
        const int b=int(cb[i])-128,r=int(cr[i])-128;
        dst[4*i]=sample(y[i]+1.772*b);
        dst[4*i+1]=sample(y[i]-0.344136*b-0.714136*r);
        dst[4*i+2]=sample(y[i]+1.402*r);
        dst[4*i+3]=255;
    }
}
void convert(const std::uint8_t* y,const std::uint8_t* cb,const std::uint8_t* cr,std::uint8_t* dst,std::size_t n){
#ifndef CPV_JPEG_FORCE_SCALAR
    if(n>=4&&jpeg_idct::avx2_available()){avx2_kernel(y,cb,cr,dst,n);return;}
#endif
    scalar(y,cb,cr,dst,n);
}
}
