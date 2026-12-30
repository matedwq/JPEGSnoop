#include "hevc_intra_references.hpp"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <stdexcept>
namespace cpv {
HevcIntraReferences hevc_prepare_intra_references(unsigned log,unsigned depth,
    unsigned comp,unsigned mode,bool strong_enabled,bool smoothing_disabled,
    int corner,std::span<const int> top,std::span<const int> left){
    if(log<2||log>5||(depth!=8&&depth!=10&&depth!=12)||comp>2||mode>34)
        throw std::runtime_error("HEVC intra reference configuration");
    const unsigned n=1u<<log,edge=2*n,len=2*edge+1;
    const int maximum=(1<<depth)-1;
    auto valid=[&](int v){return v>=-1&&v<=maximum;};
    if(top.size()!=edge||left.size()!=edge||!valid(corner)||
       !std::all_of(top.begin(),top.end(),valid)||!std::all_of(left.begin(),left.end(),valid))
        throw std::runtime_error("HEVC intra reference range");
    // Follow the boundary from bottom-left, through the shared corner, to top-right.
    std::array<int,129> ring{};
    std::reverse_copy(left.begin(),left.end(),ring.begin());
    ring[edge]=corner;
    std::copy(top.begin(),top.end(),ring.begin()+edge+1);
    auto first=std::find_if(ring.begin(),ring.begin()+len,[](int v){return v>=0;});
    int sample=first==ring.begin()+len?1<<(depth-1):*first;
    for(unsigned i=0;i<len;++i){
        if(ring[i]>=0)sample=ring[i];
        else ring[i]=sample;
    }
    HevcReferenceFilter filter=HevcReferenceFilter::none;
    constexpr int threshold_by_log[4]={10,7,1,0};
    int axis_distance=std::min(std::abs(int(mode)-10),std::abs(int(mode)-26));
    if(!smoothing_disabled&&!comp&&log>2&&mode!=1&&axis_distance>threshold_by_log[log-2]){
        const int c=ring[edge],a=ring[0],z=ring[len-1],threshold=1<<(depth-5);
        if(strong_enabled&&log==5&&
           std::abs(a+c-2*ring[n])<threshold&&std::abs(c+z-2*ring[edge+n])<threshold){
            filter=HevcReferenceFilter::strong;
            for(unsigned i=1;i<edge;++i){
                ring[i]=int(((edge-i)*unsigned(a)+i*unsigned(c)+n)/edge);
                ring[edge+i]=int(((edge-i)*unsigned(c)+i*unsigned(z)+n)/edge);
            }
        }else{
            filter=HevcReferenceFilter::weak;
            int previous=ring[0];
            for(unsigned i=1;i+1<len;++i){
                int current=ring[i];
                ring[i]=(previous+2*current+ring[i+1]+2)/4;
                previous=current;
            }
        }
    }
    HevcIntraReferences out;out.filter=filter;out.corner=ring[edge];
    out.top.assign(ring.begin()+edge+1,ring.begin()+len);
    out.left.reserve(edge);
    for(unsigned i=0;i<edge;++i)out.left.push_back(ring[edge-1-i]);
    return out;
}
} // namespace cpv
