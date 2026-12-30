#include "av1_directional_prediction.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>

namespace cpv {
namespace {
constexpr std::array<int,44> derivative{
    0,1023,0,547,372,0,0,273,215,0,178,151,0,132,116,0,102,0,
    90,80,0,71,64,0,57,51,0,45,0,40,35,0,31,27,0,23,19,0,
    15,0,11,0,7,3
};
constexpr bool dim(unsigned n){return n==4||n==8||n==16||n==32||n==64;}
constexpr bool valid_angle(unsigned a){
    for(int base:{45,67,90,113,135,157,180,203})
        for(int delta=-3;delta<=3;++delta)
            if(a==static_cast<unsigned>(base+3*delta))return true;
    return false;
}
int slope(unsigned a){
    if(a/2>=derivative.size()||!derivative[a/2])throw std::runtime_error("AV1 directional derivative");
    return derivative[a/2];
}
unsigned interp(unsigned a,unsigned b,int phase){
    return (a*(64-phase)+b*phase+32)>>6;
}
unsigned extend_interp(std::span<const std::uint16_t> edge,int pos){
    const unsigned index=static_cast<unsigned>(pos>>6);
    if(index>=edge.size()-1)return edge.back();
    return interp(edge[index],edge[index+1],pos&62);
}
unsigned corner_interp(std::span<const std::uint16_t> edge,std::uint16_t corner,int pos){
    // Index -1 denotes the shared top-left sample, index 0 the first edge.
    const int i=pos>>6;
    if(i< -1||i>=static_cast<int>(edge.size()))throw std::runtime_error("AV1 directional edge coordinate");
    const unsigned a=i<0?corner:edge[static_cast<unsigned>(i)];
    const unsigned b=i+1>=static_cast<int>(edge.size())?edge.back():edge[static_cast<unsigned>(i+1)];
    return interp(a,b,pos&62);
}
}
void av1_predict_directional(unsigned depth,unsigned w,unsigned h,unsigned angle,
                             std::span<const std::uint16_t> top,
                             std::span<const std::uint16_t> left,std::uint16_t corner,
                             std::span<std::uint16_t> dst){
    if((depth!=8&&depth!=10&&depth!=12)||!dim(w)||!dim(h)||
       std::max(w,h)>4*std::min(w,h)||!valid_angle(angle))
        throw std::runtime_error("AV1 directional parameters");
    const unsigned ext=std::min(w,h),max=(1u<<depth)-1;
    if(top.size()!=w+ext||left.size()!=h+ext||dst.size()!=w*h)
        throw std::runtime_error("AV1 directional extent");
    if(corner>max||std::any_of(top.begin(),top.end(),[=](auto v){return v>max;})||
       std::any_of(left.begin(),left.end(),[=](auto v){return v>max;}))
        throw std::runtime_error("AV1 directional sample range");
    if(angle==90||angle==180){
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x)
            dst[y*w+x]=angle==90?top[x]:left[y];
    }else if(angle<90){
        const int dx=slope(angle);
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x)
            dst[y*w+x]=static_cast<std::uint16_t>(extend_interp(top,int(x)*64+int(y+1)*dx));
    }else if(angle<180){
        const int dx=slope(180-angle),dy=slope(angle-90);
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
            const int p=int(x)*64-int(y+1)*dx;
            const int q=int(y)*64-int(x+1)*dy;
            dst[y*w+x]=static_cast<std::uint16_t>(p>=-64?
                corner_interp(top,corner,p):corner_interp(left,corner,q));
        }
    }else{
        const int dy=slope(270-angle);
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x)
            dst[y*w+x]=static_cast<std::uint16_t>(extend_interp(left,int(y)*64+int(x+1)*dy));
    }
}
namespace {
// Normative AV1 intra-edge strength thresholds and upsample conditions.
unsigned edge_strength(unsigned wh,unsigned delta,bool smooth){
    if(smooth){
        if(wh<=8)return delta>=64?2:delta>=40?1:0;
        if(wh<=16)return delta>=48?2:delta>=20?1:0;
        if(wh<=24)return delta>=4?3:0;
        return 3;
    }
    if(wh<=8)return delta>=56?1:0;
    if(wh<=16)return delta>=40?1:0;
    if(wh<=24)return delta>=32?3:delta>=16?2:delta>=8?1:0;
    if(wh<=32)return delta>=32?3:delta>=4?2:1;
    return 3;
}
bool edge_upsample(unsigned wh,unsigned delta,bool smooth){
    return delta<40&&wh<=(smooth?8u:16u);
}
struct PreparedEdge {
    std::array<std::uint16_t,257> values{};
    unsigned step=1,count=0;
};
PreparedEdge processed_edge(std::span<const std::uint16_t> input,std::uint16_t corner,
                            unsigned count,unsigned filter_limit,unsigned wh,
                            unsigned delta,bool smooth,unsigned max){
    PreparedEdge e;
    e.values[0]=corner;
    const auto at=[&](int i)->int{
        if(i<=0)return corner;
        return input[std::min<unsigned>(static_cast<unsigned>(i-1),static_cast<unsigned>(input.size()-1))];
    };
    if(edge_upsample(wh,delta,smooth)){
        e.step=2;e.count=count*2+1;
        for(unsigned i=0;i<=count;++i)e.values[2*i]=static_cast<std::uint16_t>(at(int(i)));
        for(unsigned i=0;i<count;++i){
            const int j=int(i);
            const int v=(-at(j-1)+9*at(j)+9*at(j+1)-at(j+2)+8)>>4;
            e.values[2*i+1]=static_cast<std::uint16_t>(std::clamp(v,0,int(max)));
        }
    }else{
        e.count=count+1;
        constexpr int kernel[3][5]={{0,4,8,4,0},{0,5,6,5,0},{2,4,4,4,2}};
        const unsigned strength=edge_strength(wh,delta,smooth);
        for(unsigned i=1;i<=count;++i){
            int v=at(int(i));
            if(strength&&i<=filter_limit){
                int sum=0;
                for(int k=0;k<5;++k)sum+=kernel[strength-1][k]*at(int(i)+k-2);
                v=(sum+8)>>4;
            }
            e.values[i]=static_cast<std::uint16_t>(v);
        }
    }
    return e;
}
unsigned sample_edge(const PreparedEdge& e,int pos){
    if(pos<0)throw std::runtime_error("AV1 filtered projection coordinate");
    const unsigned i=static_cast<unsigned>(pos>>6);
    if(i>=e.count-1)return e.values[e.count-1];
    return interp(e.values[i],e.values[i+1],pos&62);
}
}
void av1_predict_directional_filtered(unsigned depth,unsigned w,unsigned h,unsigned angle,
                             std::span<const std::uint16_t> top,
                             std::span<const std::uint16_t> left,std::uint16_t corner,
                             bool smooth,unsigned max_width,unsigned max_height,
                             std::span<std::uint16_t> dst){
    if((depth!=8&&depth!=10&&depth!=12)||!dim(w)||!dim(h)||
       std::max(w,h)>4*std::min(w,h)||!valid_angle(angle))
        throw std::runtime_error("AV1 filtered directional parameters");
    const unsigned ext=std::min(w,h),max=(1u<<depth)-1,wh=w+h;
    if(top.size()!=w+ext||left.size()!=h+ext||dst.size()!=w*h||
       !max_width||max_width>w||!max_height||max_height>h)
        throw std::runtime_error("AV1 filtered directional extent");
    if(corner>max||std::any_of(top.begin(),top.end(),[=](auto v){return v>max;})||
       std::any_of(left.begin(),left.end(),[=](auto v){return v>max;}))
        throw std::runtime_error("AV1 filtered directional sample range");
    if(angle==90||angle==180){
        av1_predict_directional(depth,w,h,angle,top,left,corner,dst);
    }else if(angle<90||angle>180){
        const bool above=angle<90;
        const unsigned delta=above?90-angle:angle-180;
        const auto edge=processed_edge(above?top:left,corner,wh,wh,wh,delta,smooth,max);
        const int step=int(edge.step),d=slope(above?angle:270-angle)*step;
        // If neither filter nor upsampling applies, the reference saturates
        // at the available extended edge; our extra samples are repetitions.
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
            const int pos=64*step*(int(above?x:y)+1)+int((above?y:x)+1)*d;
            dst[y*w+x]=static_cast<std::uint16_t>(sample_edge(edge,pos));
        }
    }else{
        // Zone 2 filters only nominal top/left edges, not their extensions.
        // The supplied corner is already the result of edge preparation.
        const auto a=processed_edge(top.first(w),corner,w,max_width,wh,angle-90,smooth,max);
        const auto b=processed_edge(left.first(h),corner,h,max_height,wh,180-angle,smooth,max);
        const int sx=int(a.step),sy=int(b.step);
        const int dx=slope(180-angle)*sx,dy=slope(angle-90)*sy;
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
            const int p=64*sx*int(x+1)-int(y+1)*dx;
            const int q=64*sy*int(y+1)-int(x+1)*dy;
            dst[y*w+x]=static_cast<std::uint16_t>(p>=0?sample_edge(a,p):sample_edge(b,q));
        }
    }
}

}
