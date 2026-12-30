#include "av1_deblock.hpp"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <stdexcept>
namespace cpv {
Av1DeblockThresholds av1_deblock_thresholds(unsigned level,unsigned sharpness){
    if(level>63||sharpness>7)throw std::runtime_error("AV1 deblock level/sharpness");
    unsigned i=level;
    if(sharpness)i=std::min(i>>((sharpness+3)/4),9-sharpness);
    i=std::max(1u,i);
    return {2*(level+2)+i,i,level>>4};
}
namespace {
int floor_shift(int x,unsigned n){
    const int d=1<<n;return x>=0?x/d:-((-x+d-1)/d);
}
void line(std::array<int,14>& a,unsigned width,int E,int I,int H,int scale,int max){
    // Index 7 is q0; p0 is 6. Keep all original samples until
    // the selected filter has completed.
    auto p=[&](int i){return a[6-i];};
    auto q=[&](int i){return a[7+i];};
    const int radius=width==4?2:width==6?3:width==8?4:7;
    if(2*std::abs(p(0)-q(0))+std::abs(p(1)-q(1))/2>E)return;
    for(int k=1;k<std::min(radius,4);++k)
        if(std::abs(p(k)-p(k-1))>I||std::abs(q(k)-q(k-1))>I)return;
    auto flat=[&](int n){
        for(int k=1;k<n;++k)
            if(std::abs(p(k)-p(0))>scale||std::abs(q(k)-q(0))>scale)return false;
        return true;
    };
    // Wide filters are normalized clamped symmetric sums. The extra
    // center tap(s) implement the normative 16/8/6 weighted kernels.
    const auto old=a;
    auto weighted=[&](int outer,int window,int first,int last,bool triple,unsigned shift){
        auto get=[&](int k){return old[7+std::clamp(k,-outer,outer-1)];};
        for(int k=first;k<=last;++k){
            int sum=1<<(shift-1);
            for(int j=-window;j<=window;++j)sum+=get(k+j);
            sum+=get(k);
            if(triple)sum+=get(k-1)+get(k+1);
            a[7+k]=sum>>shift;
        }
    };
    if(width==16&&flat(7)){weighted(7,6,-6,5,true,4);return;}
    if(width>=8&&flat(4)){weighted(4,3,-3,2,false,3);return;}
    if(width==6&&flat(3)){weighted(3,2,-2,1,true,3);return;}
    const bool hev=std::abs(p(1)-p(0))>H||std::abs(q(1)-q(0))>H;
    const int lo=-128*scale,hi=128*scale-1;
    int f=hev?std::clamp(p(1)-q(1),lo,hi):0;
    f=std::clamp(3*(q(0)-p(0))+f,lo,hi);
    const int f1=floor_shift(std::min(f+4,hi),3),f2=floor_shift(std::min(f+3,hi),3);
    a[6]=std::clamp(old[6]+f2,0,max);a[7]=std::clamp(old[7]-f1,0,max);
    if(!hev){const int half=floor_shift(f1+1,1);a[5]=std::clamp(old[5]+half,0,max);a[8]=std::clamp(old[8]-half,0,max);}
}
}
void av1_deblock_edge(std::span<std::uint16_t> pixels,unsigned w,unsigned h,
    std::size_t stride,unsigned x,unsigned y,Av1DeblockEdge edge,
    unsigned depth,unsigned width,unsigned level,unsigned sharpness){
    const auto t=av1_deblock_thresholds(level,sharpness);
    if((depth!=8&&depth!=10&&depth!=12)||(width!=4&&width!=6&&width!=8&&width!=16)||
       (edge!=Av1DeblockEdge::vertical&&edge!=Av1DeblockEdge::horizontal)||
       !w||!h||stride<w||h>pixels.size()/stride||x>=w||y>=h)
        throw std::runtime_error("AV1 deblock geometry");
    const bool vertical=edge==Av1DeblockEdge::vertical;
    const unsigned radius=width==16?7:width/2;
    if((vertical&&(x<radius||w-x<radius||h-y<4))||
       (!vertical&&(y<radius||h-y<radius||w-x<4)))
        throw std::runtime_error("AV1 deblock edge extent");
    if(!level)return;
    const int scale=1<<(depth-8),max=(1<<depth)-1;
    const std::size_t across=vertical?1:stride,along=vertical?stride:1;
    const std::size_t base=std::size_t(y)*stride+x;
    std::array<std::array<int,14>,4> input{};
    for(unsigned k=0;k<4;++k)for(unsigned j=0;j<2*radius;++j){
        const auto z=pixels[base+k*along-radius*across+j*across];
        if(z>max)throw std::runtime_error("AV1 deblock sample range");
        input[k][7-radius+j]=z;
    }
    for(unsigned k=0;k<4;++k){
        line(input[k],width,int(t.edge)*scale,int(t.interior)*scale,int(t.hev)*scale,scale,max);
        for(unsigned j=0;j<2*radius;++j)
            pixels[base+k*along-radius*across+j*across]=static_cast<std::uint16_t>(input[k][7-radius+j]);
    }
}
}
