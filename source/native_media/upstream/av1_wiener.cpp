#include "av1_wiener.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
int round_shift(int x,unsigned bits){
    const int den=1<<bits,n=x+(den>>1);
    return n>=0?n/den:-((-n+den-1)/den);
}
std::array<int,7> weights(const int* a){
    return {a[0],a[1],a[2],128-2*(a[0]+a[1]+a[2]),a[2],a[1],a[0]};
}
}
std::vector<std::uint16_t> av1_wiener_filter(std::span<const std::uint16_t> halo,
    unsigned w,unsigned h,unsigned depth,bool chroma,const std::array<int,6>& c){
    if((depth!=8&&depth!=10&&depth!=12)||!w||w>384||!h||h>64||
       halo.size()!=std::size_t(w+6)*(h+6))
        throw std::runtime_error("AV1 Wiener geometry");
    constexpr int lo[3]={-5,-23,-17},hi[3]={10,8,46};
    for(unsigned i=0;i<6;++i)
        if(c[i]<lo[i%3]||c[i]>hi[i%3]||(chroma&&i%3==0&&c[i]))
            throw std::runtime_error("AV1 Wiener coefficients");
    const unsigned max=(1u<<depth)-1;
    for(auto v:halo)if(v>max)throw std::runtime_error("AV1 Wiener sample range");
    const auto vertical=weights(c.data()),horizontal=weights(c.data()+3);
    const unsigned r0=depth==12?5:3,r1=14-r0;
    const int intermediate_max=(1<<(depth+8-r0))-1;
    // Offset is retained between passes, and removed in the second pass.
    // All accumulation fits signed 32-bit for AV1 legal coefficients.
    std::vector<std::uint16_t> intermediate(std::size_t(w)*(h+6)),out(std::size_t(w)*h);
    for(unsigned y=0;y<h+6;++y)for(unsigned x=0;x<w;++x){
        int sum=1<<(depth+6);
        for(unsigned k=0;k<7;++k)sum+=horizontal[k]*halo[std::size_t(y)*(w+6)+x+k];
        intermediate[std::size_t(y)*w+x]=static_cast<std::uint16_t>(std::clamp(round_shift(sum,r0),0,intermediate_max));
    }
    for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
        int sum=-(1<<(depth+r1-1));
        for(unsigned k=0;k<7;++k)sum+=vertical[k]*intermediate[std::size_t(y+k)*w+x];
        out[std::size_t(y)*w+x]=static_cast<std::uint16_t>(std::clamp(round_shift(sum,r1),0,int(max)));
    }
    return out;
}
}
