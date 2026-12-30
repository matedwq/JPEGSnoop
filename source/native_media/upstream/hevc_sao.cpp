#include "hevc_sao.hpp"
#include <algorithm>
#include <algorithm>
#include <stdexcept>
namespace cpv {
std::vector<std::uint16_t> hevc_sao_region(std::span<const std::uint16_t> source,
    unsigned width,unsigned height,unsigned x,unsigned y,unsigned rw,unsigned rh,
    unsigned depth,const HevcSaoComponent& sao){
    if((depth!=8&&depth!=10&&depth!=12)||!width||!height||width>30000||height>30000||
       std::uint64_t(width)*height>256ULL*1024*1024||
       source.size()!=std::size_t(width)*height||x>=width||y>=height||
       !rw||!rh||rw>64||rh>64||rw>width-x||rh>height-y||
       sao.type>2||sao.band>31||sao.edge>3)
        throw std::runtime_error("HEVC SAO configuration");
    int max=(1<<depth)-1,cap=(1<<(std::min(depth,10u)-5))-1;
    for(unsigned i=0;i<4;++i){
        int v=sao.offsets[i];
        if(v< -cap||v>cap||(!sao.type&&v)||
           (sao.type==2&&((i<2&&v<0)||(i>=2&&v>0))))
            throw std::runtime_error("HEVC SAO offsets");
    }
    auto at=[&](unsigned px,unsigned py){
        int v=source[std::size_t(py)*width+px];
        if(v>max)throw std::runtime_error("HEVC SAO sample range");
        return v;
    };
    constexpr std::array<int,4> dx{1,0,1,-1},dy{0,1,1,1};
    std::vector<std::uint16_t> out;out.reserve(std::size_t(rw)*rh);
    for(unsigned j=y;j<y+rh;++j)for(unsigned i=x;i<x+rw;++i){
        int v=at(i,j),offset=0;
        if(sao.type==1){
            unsigned relative=(unsigned(v>>(depth-5))+32-sao.band)%32;
            if(relative<4)offset=sao.offsets[relative];
        }else if(sao.type==2){
            int ax=int(i)-dx[sao.edge],ay=int(j)-dy[sao.edge];
            int bx=int(i)+dx[sao.edge],by=int(j)+dy[sao.edge];
            if(ax>=0&&ay>=0&&bx>=0&&by>=0&&unsigned(ax)<width&&unsigned(bx)<width&&
               unsigned(ay)<height&&unsigned(by)<height){
                int a=at(unsigned(ax),unsigned(ay)),b=at(unsigned(bx),unsigned(by));
                // Count the signs relative to the two original neighbours.
                // -2/-1 are valley classes; +1/+2 are peak classes; zero is flat.
                int cls=(v>a)-(v<a)+(v>b)-(v<b);
                if(cls<0)offset=sao.offsets[unsigned(cls+2)];
                else if(cls>0)offset=sao.offsets[unsigned(cls+1)];
            }
        }
        out.push_back(static_cast<std::uint16_t>(std::clamp(v+offset,0,max)));
    }
    return out;
}
} // namespace cpv
