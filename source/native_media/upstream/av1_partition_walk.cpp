#include "av1_partition_walk.hpp"
#include <algorithm>
#include <bit>
namespace cpv {
Av1PartitionWalker::Av1PartitionWalker(unsigned r0,unsigned r1,unsigned c0,unsigned c1,bool sb128):
    r0_(r0),r1_(r1),c0_(c0),c1_(c1),sb_(sb128?32:16),r_(r0),c_(c0){
    if(r0>=r1||c0>=c1||r1>16384||c1>16384||r0%sb_||c0%sb_||r1%2||c1%2)
        throw std::runtime_error("AV1 partition tile geometry");
    above_.resize(c1-c0);left_.resize(r1-r0);
}
void Av1PartitionWalker::emit(unsigned r,unsigned c,unsigned w,unsigned h,unsigned edges,const std::function<void(const Av1PartitionLeaf&)>& leaf){
    if(r>=r1_||c>=c1_)return;
    if(!std::has_single_bit(w)||!std::has_single_bit(h)||w>sb_||h>sb_||
       std::max(w,h)>4*std::min(w,h)||(std::max(w,h)==32&&std::min(w,h)<16))
        throw std::runtime_error("AV1 partition leaf geometry");
    const unsigned vw=std::min(w,c1_-c),vh=std::min(h,r1_-r);
    // Check the entire leading edges before delivering a block.
    for(unsigned x=0;x<vw;++x)if(r!=r0_&&above_[c-c0_+x].end!=r)throw std::runtime_error("AV1 partition missing above leaf");
    for(unsigned y=0;y<vh;++y)if(c!=c0_&&left_[r-r0_+y].end!=c)throw std::runtime_error("AV1 partition missing left leaf");
    leaf({r,c,w,h,vw,vh,edges});
    for(unsigned x=0;x<vw;++x)above_[c-c0_+x]={r+vh,w};
    for(unsigned y=0;y<vh;++y)left_[r-r0_+y]={c+vw,h};
    ++stats_.leaves;
}
void Av1PartitionWalker::walk(Av1RangeDecoder& d,unsigned r,unsigned c,unsigned n,unsigned edges,const std::function<void(const Av1PartitionLeaf&)>& leaf){
    if(r>=r1_||c>=c1_)return;
    const auto a=above_[c-c0_],l=left_[r-r0_];
    if((r!=r0_&&a.end!=r)||(c!=c0_&&l.end!=c))throw std::runtime_error("AV1 partition neighbor order");
    const unsigned ctx=unsigned(r!=r0_&&a.size<n)+2*unsigned(c!=c0_&&l.size<n);
    const unsigned half=n/2,q=n/4;
    const auto p=read_av1_partition(d,bank_,std::bit_width(n)-1,ctx,r+half<r1_,c+half<c1_);
    ++stats_.types[static_cast<unsigned>(p)];
    ++stats_.contexts[ctx];
    // Availability follows the recursive partition topology, not merely
    // whether a neighboring sample happens to exist in the raster.
    constexpr unsigned tr=av1_edge_all_tr,bl=av1_edge_all_bl,all=tr|bl;
    const unsigned h0=edges|bl,v0=edges|tr;
    const unsigned h1=edges&(bl|(n==2?4u:0u));
    const unsigned v1=edges&(tr|(n==2?48u:0u));
    auto e=[&](unsigned y,unsigned x,unsigned w,unsigned h,unsigned flags){emit(r+y,c+x,w,h,flags,leaf);};
    switch(p){
    case Av1Partition::none:e(0,0,n,n,edges);break;
    case Av1Partition::horz:e(0,0,n,half,h0);e(half,0,n,half,h1);break;
    case Av1Partition::vert:e(0,0,half,n,v0);e(0,half,half,n,v1);break;
    case Av1Partition::split:
        if(!half)throw std::runtime_error("AV1 partition depth");
        if(n==2){
            // 4x4 leaves share chroma references with the 8x8 parent;
            // the three layouts therefore differ at this final split.
            walk(d,r,c,half,all,leaf);
            walk(d,r,c+half,half,(edges&tr)|16u,leaf);
            walk(d,r+half,c,half,edges|1u,leaf);
            walk(d,r+half,c+half,half,edges&52u,leaf);
        }else{
            walk(d,r,c,half,all,leaf);
            walk(d,r,c+half,half,edges&tr,leaf);
            walk(d,r+half,c,half,tr|(edges&bl),leaf);
            walk(d,r+half,c+half,half,0,leaf);
        }
        break;
    case Av1Partition::horz_a:e(0,0,half,half,all);e(0,half,half,half,v1);e(half,0,n,half,h1);break;
    case Av1Partition::horz_b:e(0,0,n,half,h0);e(half,0,half,half,v0);e(half,half,half,half,0);break;
    case Av1Partition::vert_a:e(0,0,half,half,all);e(half,0,half,half,h1);e(0,half,half,n,v1);break;
    case Av1Partition::vert_b:e(0,0,half,n,v0);e(0,half,half,half,h0);e(half,half,half,half,0);break;
    case Av1Partition::horz4:e(0,0,n,q,h0);e(q,0,n,q,bl|(n==4?edges&4u:0u));e(2*q,0,n,q,bl);e(3*q,0,n,q,h1);break;
    case Av1Partition::vert4:e(0,0,q,n,v0);e(0,q,q,n,tr|(n==4?edges&48u:0u));e(0,2*q,q,n,tr);e(0,3*q,q,n,v1);break;
    default:throw std::runtime_error("AV1 partition type");
    }
}
bool Av1PartitionWalker::next(Av1RangeDecoder& d,const std::function<void(unsigned,unsigned)>& before_sb,const std::function<void(const Av1PartitionLeaf&)>& leaf){
    if(failed_||busy_||!leaf)throw std::runtime_error("AV1 partition walker state");
    if(r_>=r1_)return false;
    busy_=true;
    try{
        if(before_sb)before_sb(r_,c_);
        walk(d,r_,c_,sb_,av1_edge_all_tr,leaf);
        ++stats_.superblocks;
        c_+=sb_;if(c_>=c1_){c_=c0_;r_+=sb_;}
        busy_=false;
        return true;
    }catch(...){busy_=false;failed_=true;throw;}
}
}
