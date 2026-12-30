#include "av1_superres.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
// Normative numeric filter coefficients, AV1 specification, Upscaling
// process (section 7.16). Phases 33..63 mirror phases 31..1.
constexpr int taps[33][8]={
{0,0,0,128,0,0,0,0},{0,0,-1,128,2,-1,0,0},
{0,1,-3,127,4,-2,1,0},{0,1,-4,127,6,-3,1,0},
{0,2,-6,126,8,-3,1,0},{0,2,-7,125,11,-4,1,0},
{-1,2,-8,125,13,-5,2,0},{-1,3,-9,124,15,-6,2,0},
{-1,3,-10,123,18,-6,2,-1},{-1,3,-11,122,20,-7,3,-1},
{-1,4,-12,121,22,-8,3,-1},{-1,4,-13,120,25,-9,3,-1},
{-1,4,-14,118,28,-9,3,-1},{-1,4,-15,117,30,-10,4,-1},
{-1,5,-16,116,32,-11,4,-1},{-1,5,-16,114,35,-12,4,-1},
{-1,5,-17,112,38,-12,4,-1},{-1,5,-18,111,40,-13,5,-1},
{-1,5,-18,109,43,-14,5,-1},{-1,6,-19,107,45,-14,5,-1},
{-1,6,-19,105,48,-15,5,-1},{-1,6,-19,103,51,-16,5,-1},
{-1,6,-20,101,53,-16,6,-1},{-1,6,-20,99,56,-17,6,-1},
{-1,6,-20,97,58,-17,6,-1},{-1,6,-20,95,61,-18,6,-1},
{-2,7,-20,93,64,-18,6,-2},{-2,7,-20,91,66,-19,6,-1},
{-2,7,-20,88,69,-19,6,-1},{-2,7,-20,86,71,-19,6,-1},
{-2,7,-20,84,74,-20,7,-2},{-2,7,-20,81,76,-20,7,-1},
{-2,7,-20,79,79,-20,7,-2}
};
// MSVC C1001 in constexpr.cpp was triggered by the nested range-for
// static_assert on this array. All 64 phases are checked for constant
// preservation by the native unit test and independent scalar vectors.
}
std::vector<std::uint16_t> av1_superres_row(std::span<const std::uint16_t> src,
    unsigned output_width,unsigned depth){
    if(src.size()>65536||output_width<=src.size())
        throw std::runtime_error("AV1 superres row geometry");
    return av1_superres_padded_row(src,static_cast<unsigned>(src.size()),output_width,depth);
}
std::vector<std::uint16_t> av1_superres_padded_row(std::span<const std::uint16_t> src,
    unsigned coded_width,unsigned output_width,unsigned depth){
    if((depth!=8&&depth!=10&&depth!=12)||!coded_width||src.size()>65536||
       coded_width>src.size()||src.size()-coded_width>7||
       output_width<coded_width||output_width>65536)
        throw std::runtime_error("AV1 superres row geometry");
    const int n=static_cast<int>(coded_width),w=static_cast<int>(output_width);
    const int right=static_cast<int>(src.size())-1;
    const int max=(1<<depth)-1;
    if(std::any_of(src.begin(),src.end(),[&](auto v){return v>max;}))
        throw std::runtime_error("AV1 superres row sample");
    constexpr std::int64_t unit=16384;
    const auto step=(n*unit+w/2)/w;
    const auto error=w*step-n*unit;
    const auto initial=(-(w-n)*(unit/2)+w/2)/w+128-error/2;
    auto phase=static_cast<unsigned>(initial)&16383u;
    int center=-1;
    std::vector<std::uint16_t> dst(output_width);
    for(auto& out:dst){
        const unsigned f=phase>>8;
        const auto& filter=taps[f<=32?f:64-f];
        int sum=0;
        for(int k=0;k<8;++k)
            sum+=filter[f<=32?k:7-k]*src[std::clamp(center+k-3,0,right)];
        // Clipping negative rounded sums to zero makes signed shifts unnecessary.
        out=static_cast<std::uint16_t>(std::clamp((sum+64)/128,0,max));
        const auto next=phase+static_cast<unsigned>(step);
        center+=static_cast<int>(next>>14);phase=next&16383u;
    }
    return dst;
}
}
