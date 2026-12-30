#include "av1_intra_edges.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
constexpr bool dim(unsigned n){return n==4||n==8||n==16||n==32||n==64;}
void edge_fill(std::span<std::uint16_t> dst,std::span<const std::uint16_t> src,
               unsigned n,bool extend,std::uint16_t substitute){
    const auto have=std::min<std::size_t>(n,src.size());
    if(have){
        std::copy_n(src.begin(),have,dst.begin());
        std::fill(dst.begin()+have,dst.begin()+n,src[have-1]);
    }else std::fill_n(dst.begin(),n,substitute);
    if(extend){
        const auto extra=src.size()>n?std::min<std::size_t>(n,src.size()-n):0;
        if(extra)std::copy_n(src.begin()+n,extra,dst.begin()+n);
        std::fill(dst.begin()+n+extra,dst.begin()+2*n,dst[n+extra-1]);
    }
}
}
Av1PreparedEdges av1_prepare_intra_edges(unsigned depth,unsigned w,unsigned h,
    unsigned coded,int delta,std::span<const std::uint16_t> top,
    std::span<const std::uint16_t> left,std::uint16_t corner,
    bool tr,bool bl,bool filter){
    if((depth!=8&&depth!=10&&depth!=12)||!dim(w)||!dim(h)||
       std::max(w,h)>4*std::min(w,h)||coded>13||top.size()>2*w||left.size()>2*h)
        throw std::runtime_error("AV1 edge parameters");
    if((coded>=1&&coded<=8)?(delta< -3||delta>3):
       coded==13?(delta<0||delta>4):delta!=0)
        throw std::runtime_error("AV1 edge angle delta");
    const unsigned max=(1u<<depth)-1,mid=1u<<(depth-1);
    if(corner>max||std::any_of(top.begin(),top.end(),[=](auto v){return v>max;})||
       std::any_of(left.begin(),left.end(),[=](auto v){return v>max;}))
        throw std::runtime_error("AV1 edge sample range");
    const bool ht=!top.empty(),hl=!left.empty();
    using M=Av1PreparedMode;
    Av1PreparedEdges out;
    out.angle=delta;
    if(coded>=1&&coded<=8){
        constexpr int angles[]={90,180,45,135,113,157,203,67};
        out.angle=angles[coded-1]+3*delta;
        if(out.angle<=90)out.mode=out.angle<90&&ht?M::zone1:M::vertical;
        else if(out.angle<180)out.mode=M::zone2;
        else out.mode=out.angle>180&&hl?M::zone3:M::horizontal;
    }else if(coded==0)out.mode=ht?(hl?M::dc:M::dc_top):(hl?M::dc_left:M::dc_mid);
    else if(coded==12)out.mode=ht?(hl?M::paeth:M::vertical):(hl?M::horizontal:M::dc_mid);
    else out.mode=static_cast<M>(coded);
    const M m=out.mode;
    const bool both=m==M::dc||m==M::zone2||m==M::smooth||m==M::smooth_vertical||
        m==M::smooth_horizontal||m==M::paeth||m==M::filter;
    const bool need_top=both||m==M::vertical||m==M::dc_top||m==M::zone1;
    const bool need_left=both||m==M::horizontal||m==M::dc_left||m==M::zone3;
    const bool need_corner=m==M::zone1||m==M::zone2||m==M::zone3||m==M::paeth||m==M::filter;
    if(need_top)edge_fill(out.top,top,w,m==M::zone1,
        static_cast<std::uint16_t>(hl?left.front():mid-1));
    if(need_left)edge_fill(out.left,left,h,m==M::zone3,
        static_cast<std::uint16_t>(ht?top.front():mid+1));
    // If partition availability forbids the extension, overwrite it
    // with the final nominal sample, irrespective of supplied pixels.
    if(m==M::zone1&&!tr)std::fill_n(out.top.begin()+w,w,out.top[w-1]);
    if(m==M::zone3&&!bl)std::fill_n(out.left.begin()+h,h,out.left[h-1]);
    if(need_corner){
        out.corner=hl?(ht?corner:left.front()):(ht?top.front():static_cast<std::uint16_t>(mid));
        if(m==M::zone2&&w+h>=24&&filter)
            out.corner=static_cast<std::uint16_t>((5u*(out.top[0]+out.left[0])+6u*out.corner+8)>>4);
    }
    return out;
}
}
