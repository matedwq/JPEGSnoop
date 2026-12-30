#pragma once
#include "jxl_internal.hpp"
namespace cpv::jxl {

struct Shape {unsigned w,h,order;};
inline constexpr Shape shapes[]={
 {1,1,0},{1,1,1},{1,1,1},{1,1,1},{2,2,2},{4,4,3},{1,2,4},{2,1,4},{1,4,5},{4,1,5},{2,4,6},{4,2,6},
 {1,1,1},{1,1,1},{1,1,1},{1,1,1},{1,1,1},{1,1,1},{8,8,7},{4,8,8},{8,4,8},{16,16,9},{8,16,10},{16,8,10},{32,32,11},{16,32,12},{32,16,12}
};
void inverse(List<float>&,unsigned kind,unsigned channel,const Grid& low,unsigned stride,unsigned index);
float quantWeight(unsigned kind,unsigned channel,unsigned x,unsigned y);
Image display(Grid&,const Frame&,const JxlInfo&,const Plane*,const List<float>&,float cx=0,float cb=1,std::span<const Plane> extras={});
}
