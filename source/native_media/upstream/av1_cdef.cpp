#include "av1_cdef.hpp"
#include <algorithm>
#include <bit>
#include <cstdlib>
#include <stdexcept>
namespace cpv {
namespace {
void depth_check(unsigned d){if(d!=8&&d!=10&&d!=12)throw std::runtime_error("AV1 CDEF depth");}
int rounded(int sum){const int n=sum+8-(sum<0);return n>=0?n/16:-((-n+15)/16);}
struct Offset{int x,y;};
constexpr Offset offsets[8][2]={
    {{1,-1},{2,-2}},{{1,0},{2,-1}},{{1,0},{2,0}},{{1,0},{2,1}},
    {{1,1},{2,2}},{{0,1},{1,2}},{{0,1},{0,2}},{{0,1},{-1,2}}
};
int constrain(int delta,unsigned strength,unsigned damping){
    const int a=std::abs(delta);
    const unsigned lg=std::bit_width(strength)-1;
    const unsigned shift=damping>lg?damping-lg:0;
    const int v=std::min(a,std::max(0,int(strength)-(a>>shift)));
    return delta<0?-v:v;
}
}
Av1CdefDirection av1_cdef_direction(std::span<const std::uint16_t> block,unsigned depth){
    depth_check(depth);if(block.size()!=64)throw std::runtime_error("AV1 CDEF direction extent");
    std::array<std::array<int,15>,8> sums{};
    std::array<std::array<unsigned,15>,8> counts{};
    for(unsigned y=0;y<8;++y)for(unsigned x=0;x<8;++x){
        const auto v=block[y*8+x];if(v>=(1u<<depth))throw std::runtime_error("AV1 CDEF sample");
        const int a=int(v>>(depth-8))-128;
        const std::array<unsigned,8> k{y+x,y+x/2,y,3+y-x/2,7+y-x,3+x-y/2,x,x+y/2};
        for(unsigned d=0;d<8;++d){sums[d][k[d]]+=a;++counts[d][k[d]];}
    }
    std::array<std::uint64_t,8> costs{};
    for(unsigned d=0;d<8;++d)for(unsigned k=0;k<15;++k)if(counts[d][k]){
        const auto a=sums[d][k];
        costs[d]+=std::uint64_t(a*a)*(840/counts[d][k]);
    }
    unsigned best=0;for(unsigned d=1;d<8;++d)if(costs[d]>costs[best])best=d;
    return {best,static_cast<unsigned>((costs[best]-costs[best^4])>>10)};
}
std::array<std::uint16_t,64> av1_cdef_filter(std::span<const std::uint16_t> halo,
    unsigned w,unsigned h,unsigned depth,unsigned dir,unsigned pri,unsigned sec,unsigned damping){
    depth_check(depth);
    const unsigned scale=1u<<(depth-8),max=(1u<<depth)-1;
    if((w!=4&&w!=8)||(h!=4&&h!=8)||w>h||halo.size()!=std::size_t(w+4)*(h+4)||
       dir>7||pri>15*scale||(sec!=0&&sec!=scale&&sec!=2*scale&&sec!=4*scale)||damping>depth)
        throw std::runtime_error("AV1 CDEF filter context");
    for(auto v:halo)if(v!=65535&&v>max)throw std::runtime_error("AV1 CDEF halo sample");
    std::array<std::uint16_t,64> out{};
    const int stride=int(w+4);
    const bool odd=(pri/scale)&1;
    for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
        const int pos=int(y+2)*stride+int(x+2),px=halo[pos];
        if(px>int(max))throw std::runtime_error("AV1 CDEF missing center");
        int sum=0,lo=px,hi=px;
        auto pair=[&](unsigned d,unsigned k,unsigned strength,int tap){
            const auto o=offsets[d][k];const int delta=o.y*stride+o.x;
            for(int sign:{-1,1}){
                const int v=halo[pos+sign*delta];if(v==65535)continue;
                sum+=tap*constrain(v-px,strength,damping);
                lo=std::min(lo,v);hi=std::max(hi,v);
            }
        };
        for(unsigned k=0;k<2;++k){
            if(pri)pair(dir,k,pri,odd?3:(k?2:4));
            if(sec){pair((dir+2)&7,k,sec,2-int(k));pair((dir+6)&7,k,sec,2-int(k));}
        }
        int v=px+rounded(sum);
        if(pri&&sec)v=std::clamp(v,lo,hi);
        if(v<0||v>int(max))throw std::runtime_error("AV1 CDEF output range");
        out[y*w+x]=static_cast<std::uint16_t>(v);
    }
    return out;
}
}
