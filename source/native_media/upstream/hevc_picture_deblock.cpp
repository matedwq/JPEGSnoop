#include "plane_range.hpp"
#include "hevc_picture_deblock.hpp"
#include "hevc_deblock.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
constexpr std::int8_t unset_qp=127;
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
}
HevcDeblockMap::HevcDeblockMap(unsigned w,unsigned h,unsigned d):w_(w),h_(h),depth_(d){
    if(!w||!h||w>30000||h>30000||w%8||h%8||(d!=8&&d!=10&&d!=12)||
       std::uint64_t(w)*h>256ULL*1024*1024)fail("HEVC deblock map geometry");
    qw_=w/8;ew_=w/4;
    qp_.assign(std::size_t(qw_)*(h/8),unset_qp);
    edges_.assign(std::size_t(ew_)*(h/4),0);
}
void HevcDeblockMap::set_cu_qp(unsigned x,unsigned y,unsigned log,int q){
    if(log<3||log>6||x%8||y%8||x>=w_||y>=h_||
       q< -6*(int(depth_)-8)||q>51)fail("HEVC deblock CU QP");
    unsigned n=1u<<log;
    if(n>w_-x||n>h_-y)fail("HEVC deblock CU bounds");
    for(unsigned j=y/8;j<(y+n)/8;++j)for(unsigned i=x/8;i<(x+n)/8;++i){
        auto& dst=qp_[std::size_t(j)*qw_+i];
        if(dst!=unset_qp)fail("HEVC deblock QP overlap");
        dst=static_cast<std::int8_t>(q);
    }
}
void HevcDeblockMap::mark_tu(unsigned x,unsigned y,unsigned log){
    if(log<2||log>5||x%4||y%4||x>=w_||y>=h_)fail("HEVC deblock TU");
    unsigned n=1u<<log;
    if(n>w_-x||n>h_-y)fail("HEVC deblock TU bounds");
    if(x&&x%8==0)for(unsigned j=y;j<y+n;j+=4)edges_[std::size_t(j/4)*ew_+x/4]|=1;
    if(y&&y%8==0)for(unsigned i=x;i<x+n;i+=4)edges_[std::size_t(y/4)*ew_+i/4]|=2;
}
void HevcDeblockMap::mark_lossless(unsigned x,unsigned y,unsigned log){
    if(log<3||log>6||x%8||y%8||x>=w_||y>=h_||(1u<<log)>w_-x||(1u<<log)>h_-y)
        fail("HEVC lossless CU extent");
    for(unsigned j=y;j<y+(1u<<log);j+=8)for(unsigned i=x;i<x+(1u<<log);i+=8)
        edges_[std::size_t(j/4)*ew_+i/4]|=4;
}
bool HevcDeblockMap::lossless(unsigned x,unsigned y)const{
    if(x>=w_||y>=h_)fail("HEVC lossless lookup");
    return (edges_[std::size_t(y/8*2)*ew_+x/8*2]&4)!=0;
}
void HevcDeblockMap::restrict_ctu(unsigned x,unsigned y,unsigned side,unsigned mask){
    if(x>=w_||y>=h_||side>64)fail("HEVC filter boundary");
    if(mask&8)for(unsigned j=y;j<std::min(h_,y+side);j+=4)edges_[std::size_t(j/4)*ew_+x/4]|=8;
    if(mask&2)for(unsigned i=x;i<std::min(w_,x+side);i+=4)edges_[std::size_t(y/4)*ew_+i/4]|=16;
}
void HevcDeblockMap::set_prediction_edge(unsigned x,unsigned y,bool vertical,unsigned strength){
    if(x>=w_||y>=h_||x%4||y%4||strength>2)fail("HEVC prediction edge");
    auto& e=edges_[std::size_t(y/4)*ew_+x/4];
    const unsigned flag=vertical?1:2;
    e=std::uint8_t((e&~(flag*33u))|(strength==2?flag:strength==1?flag*32u:0u));
}
unsigned HevcDeblockMap::strength(unsigned x,unsigned y,bool vertical) const{
    if(x>=w_||y>=h_||x%4||y%4)fail("HEVC deblock map lookup");
    const auto e=edges_[std::size_t(y/4)*ew_+x/4];
    if(e&(vertical?8:16))return 0;
    if(e&(vertical?1:2))return 2;
    return e&(vertical?32:64)?1:0;
}
int HevcDeblockMap::qp(unsigned x,unsigned y) const{
    if(x>=w_||y>=h_)fail("HEVC deblock QP lookup");
    int q=qp_[std::size_t(y/8)*qw_+x/8];if(q==unset_qp)fail("HEVC deblock missing QP");return q;
}
void HevcDeblockMap::validate() const{
    if(!w_||!h_||qp_.empty()||std::find(qp_.begin(),qp_.end(),unset_qp)!=qp_.end())
        fail("HEVC deblock incomplete QP map");
}
HevcPictureDeblockStats hevc_deblock_planes(HevcReconstruction& image,const HevcDeblockMap& map,
    const HevcPictureDeblockConfig& cfg){
    map.validate();
    if(image.bit_depth!=map.depth()||image.chroma>3)fail("HEVC deblock picture format");
    // Validate all planes before modification, including disabled filtering.
    (void)hevc_deblock_thresholds(image.bit_depth,0,0,0,0,cfg.beta_div2,cfg.tc_div2);
    (void)hevc_deblock_thresholds(image.bit_depth,1,0,0,0,cfg.beta_div2,cfg.tc_div2,cfg.cb_offset);
    (void)hevc_deblock_thresholds(image.bit_depth,2,0,0,0,cfg.beta_div2,cfg.tc_div2,cfg.cr_offset);
    const unsigned comps=image.chroma?3:1,max=(1u<<image.bit_depth)-1;
    for(unsigned c=0;c<3;++c){
        const auto& p=image.planes[c];unsigned scale=c&&image.chroma!=3?2:1;
        if(c>=comps){if(p.width||p.height||!p.samples.empty())fail("HEVC unexpected chroma");continue;}
        if(p.width!=map.width()/scale||p.height!=map.height()/(c&&image.chroma==1?2:1)||
           p.samples.size()!=std::size_t(p.width)*p.height||
           plane_exceeds(p.samples,max))
            fail("HEVC deblock plane geometry/range");
    }
    HevcPictureDeblockStats stats;
    if(cfg.disabled)return stats;
    // Normative picture order: all vertical edges, then all horizontal edges.
    // Each group has four component rows. The second half of the existing
    // eight-line kernel is disabled so its beta can differ on adjacent groups.
    for(bool vertical:{true,false})for(unsigned c=0;c<comps;++c){
        auto& p=image.planes[c];const unsigned s=c&&image.chroma!=3?2:1;
        const unsigned normal=vertical?p.width:p.height,along=vertical?p.height:p.width;
        for(unsigned n=8;n<normal;n+=8)for(unsigned a=0;a<along;a+=4){
            const unsigned x=(vertical?n:a)*s,y=(vertical?a:n)*(c&&image.chroma==1?2:1);
            const unsigned bs=map.strength(x,y,vertical);
            if(!bs)continue;
            const int q=map.qp(x,y),prev=map.qp(x-(vertical?1u:0u),y-(vertical?0u:1u));
            const auto th=hevc_deblock_thresholds(image.bit_depth,c,prev,q,bs,cfg.beta_div2,cfg.tc_div2,
                c==1?cfg.cb_offset:c==2?cfg.cr_offset:0,image.chroma>=2);
            if(!th.tc||(!c&&!th.beta))continue;
            if(n<4||normal-n<4||along-a<4)fail("HEVC deblock patch extent");
            auto& count=vertical?stats.vertical[c]:stats.horizontal[c];++count;
            auto index=[&](unsigned row,unsigned col){
                return vertical?std::size_t(a+row)*p.width+n+col-4:
                    std::size_t(n+col-4)*p.width+a+row;
            };
            HevcDeblockPatch patch{};
            for(unsigned row=0;row<4;++row)for(unsigned col=0;col<8;++col)
                patch[8*row+col]=p.samples[index(row,col)];
            HevcDeblockConfig k{image.bit_depth,c,th.beta,{th.tc,0},{false,false},{false,false}};
            k.protect_p[0]=map.lossless(x-unsigned(vertical),y-unsigned(!vertical));
            k.protect_q[0]=map.lossless(x,y);
            auto filtered=hevc_deblock_edge(patch,k);
            for(unsigned row=0;row<4;++row)for(unsigned col=0;col<8;++col){
                auto& dst=p.samples[index(row,col)];auto value=static_cast<std::uint16_t>(filtered[8*row+col]);
                if(dst!=value){++stats.changed_writes[c];dst=value;}
            }
        }
    }
    return stats;
}
HevcReconstruction reconstruct_hevc_deblocked(const HevcPicture& picture,HevcPictureDeblockStats* stats,const HevcCtuConsumer& consume_ctu){
    HevcDeblockMap map;
    auto image=reconstruct_hevc_picture(picture,{},&map,consume_ctu);
    const auto& h=picture.slices.front().header;
    auto result=hevc_deblock_planes(image,map,{h.deblock_disabled,h.beta_div2,h.tc_div2,
        picture.pps.cb_offset,picture.pps.cr_offset});
    if(stats)*stats=result;
    return image;
}
} // namespace cpv
