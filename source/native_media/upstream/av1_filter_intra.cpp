#include "av1_filter_intra.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
namespace cpv {
namespace {
// Normative AV1 FilterIntraTaps: five filters, eight outputs per 4x2
// group, seven nonzero-capable taps (the eighth spec tap is always zero).
// Stored directly in output/sample order, independent of reference DSP layout.
constexpr int taps[5][8][7]={
    {{-6,10,0,0,0,12,0},{-5,2,10,0,0,9,0},{-3,1,1,10,0,7,0},{-3,1,1,2,10,5,0},
     {-4,6,0,0,0,2,12},{-3,2,6,0,0,2,9},{-3,2,2,6,0,2,7},{-3,1,2,2,6,3,5}},
    {{-10,16,0,0,0,10,0},{-6,0,16,0,0,6,0},{-4,0,0,16,0,4,0},{-2,0,0,0,16,2,0},
     {-10,16,0,0,0,0,10},{-6,0,16,0,0,0,6},{-4,0,0,16,0,0,4},{-2,0,0,0,16,0,2}},
    {{-8,8,0,0,0,16,0},{-8,0,8,0,0,16,0},{-8,0,0,8,0,16,0},{-8,0,0,0,8,16,0},
     {-4,4,0,0,0,0,16},{-4,0,4,0,0,0,16},{-4,0,0,4,0,0,16},{-4,0,0,0,4,0,16}},
    {{-2,8,0,0,0,10,0},{-1,3,8,0,0,6,0},{-1,2,3,8,0,4,0},{0,1,2,3,8,2,0},
     {-1,4,0,0,0,3,10},{-1,3,4,0,0,4,6},{-1,2,3,4,0,4,4},{-1,2,2,3,4,3,3}},
    {{-12,14,0,0,0,14,0},{-10,0,14,0,0,12,0},{-9,0,0,14,0,11,0},{-8,0,0,0,14,10,0},
     {-10,12,0,0,0,0,14},{-9,1,12,0,0,0,12},{-8,0,0,12,0,1,11},{-7,0,0,1,12,1,9}}
};
constexpr bool dimension(unsigned v){return v==4||v==8||v==16||v==32;}
// Use explicit indices in constant evaluation: MSVC 14.44 mis-evaluated
// the nested range-for over the multidimensional array in a lambda.
// Keep the compile-time normalization check for every one of the 40 rows.
constexpr bool normalized_filter(unsigned mode){
    for(unsigned row=0;row<8;++row){
        int sum=0;
        for(unsigned k=0;k<7;++k)sum+=taps[mode][row][k];
        if(sum!=16)return false;
    }
    return true;
}
static_assert(normalized_filter(0)&&normalized_filter(1)&&normalized_filter(2)&&
              normalized_filter(3)&&normalized_filter(4));
}
void av1_predict_filter_intra(unsigned depth,unsigned w,unsigned h,unsigned mode,
    std::span<const std::uint16_t> top,std::span<const std::uint16_t> left,
    std::uint16_t corner,std::span<std::uint16_t> dst){
    if((depth!=8&&depth!=10&&depth!=12)||!dimension(w)||!dimension(h)||
       std::max(w,h)>4*std::min(w,h)||mode>=5||top.size()!=w||left.size()!=h||dst.size()!=w*h)
        throw std::runtime_error("AV1 filter intra parameters");
    const unsigned max=(1u<<depth)-1;
    if(corner>max||std::any_of(top.begin(),top.end(),[=](auto v){return v>max;})||
       std::any_of(left.begin(),left.end(),[=](auto v){return v>max;}))
        throw std::runtime_error("AV1 filter intra sample range");
    // Signed logical coordinates: -1 denotes the original reference border.
    // Interior references come exclusively from preceding 4x2 groups.
    const auto sample=[&](int x,int y)->int{
        if(y<0)return x<0?corner:top[static_cast<unsigned>(x)];
        if(x<0)return left[static_cast<unsigned>(y)];
        return dst[static_cast<unsigned>(y)*w+static_cast<unsigned>(x)];
    };
    for(int y=0;y<static_cast<int>(h);y+=2)for(int x=0;x<static_cast<int>(w);x+=4){
        const std::array<int,7> p{sample(x-1,y-1),sample(x,y-1),sample(x+1,y-1),
            sample(x+2,y-1),sample(x+3,y-1),sample(x-1,y),sample(x-1,y+1)};
        for(unsigned i=0;i<8;++i){
            int acc=0;
            for(unsigned k=0;k<p.size();++k)acc+=taps[mode][i][k]*p[k];
            // Since the final value is clipped to zero, negative rounded
            // values need no implementation-dependent signed right shift.
            const int v=std::clamp((acc+8)/16,0,static_cast<int>(max));
            dst[(static_cast<unsigned>(y)+i/4)*w+static_cast<unsigned>(x)+i%4]=
                static_cast<std::uint16_t>(v);
        }
    }
}
}
