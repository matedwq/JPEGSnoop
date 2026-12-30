#include "av1_block_state.hpp"
#include "av1_inter.hpp"
#include <algorithm>
#include <bit>
namespace cpv {
namespace {
unsigned segment_decode(unsigned diff,unsigned pred,unsigned max){
    if(diff>=max||pred>=max)throw std::runtime_error("AV1 invalid segment ID");
    if(!pred)return diff;
    if(pred==max-1)return max-diff-1;
    const unsigned limit=2*std::min(pred,max-1-pred);
    if(diff<=limit)return diff&1?pred+(diff+1)/2:pred-diff/2;
    return 2*pred<max?diff:max-diff-1;
}
int delta(Av1RangeDecoder& d,std::span<std::uint16_t> cdf,unsigned res){
    unsigned n=d.symbol(cdf);
    if(n==3){auto bits=d.literal(3)+1;n=d.literal(bits)+(1u<<bits)+1;}
    const int v=static_cast<int>(n*(1u<<res));
    return n&&d.boolean()?-v:v;
}
}
Av1BlockState::Av1BlockState(const Av1Sequence& s,const Av1FramePrefix& f,const Av1Quantization& q,const Av1FilterHeader& h,unsigned r0,unsigned r1,unsigned c0,unsigned c1):
    seq_(s),frame_(f),q_(q),h_(h),r0_(r0),r1_(r1),c0_(c0),c1_(c1),sb_(s.sb128?32:16),width_(c1>c0?c1-c0:0),next_r_(r0),next_c_(c0),qindex_(q.base_q){
    if(s.sb128>1||s.mono>1||s.cdef>1||f.intrabc>1||f.frame_type||!f.show_frame||f.show_existing||
       r0>=r1||c0>=c1||r1>f.mi_rows||c1>f.mi_cols||f.mi_rows>16384||f.mi_cols>16384||
       r0%sb_||c0%sb_||r1%2||c1%2||q.segmentation>1||q.pre_skip>1||q.last_active>7||q.base_q>255||
       q.delta_q_res>3||q.delta_lf_res>3||q.delta_q_present>1||q.delta_lf_present>1||q.delta_lf_multi>1||
       h.cdef_bits>3||q.coded_lossless>1||(q.delta_lf_present&&(!q.delta_q_present||f.intrabc)))
        throw std::runtime_error("AV1 block tile context");
    band_.resize((sb_+1)*width_);
}
Av1BlockState::Cell& Av1BlockState::cell(unsigned row,unsigned col){
    if(col<c0_||col>=c1_||row>=r1_||row+1<sr_||row>=sr_+sb_)throw std::runtime_error("AV1 block band bounds");
    return band_[(row+1-sr_)*width_+col-c0_];
}
void Av1BlockState::begin_sb(unsigned r,unsigned c){
    if(failed_||r!=next_r_||c!=next_c_||r>=r1_||c>=c1_)throw std::runtime_error("AV1 block superblock order");
    if(active_&&covered_!=std::min(sb_,r1_-sr_)*std::min(sb_,c1_-sc_))throw std::runtime_error("AV1 incomplete superblock");
    if(active_&&r!=sr_){
        std::copy_n(band_.begin()+sb_*width_,width_,band_.begin());
        std::fill(band_.begin()+width_,band_.end(),Cell{});
    }
    sr_=r;sc_=c;covered_=0;active_=true;read_deltas_=q_.delta_q_present!=0;cdef_.fill(-1);
    next_c_+=sb_;if(next_c_>=c1_){next_c_=c0_;next_r_+=sb_;}
}
Av1FirstBlock Av1BlockState::read(Av1RangeDecoder& d,const Av1PartitionLeaf& l,Av1VideoFrame* video){
    if(failed_||!active_)throw std::runtime_error("AV1 block state");
    try{
        const auto r=l.row,c=l.col,w=l.width,h=l.height;
        if(r<sr_||c<sc_||r>=r1_||c>=c1_||r>=sr_+sb_||c>=sc_+sb_||
           !std::has_single_bit(w)||!std::has_single_bit(h)||w>sb_||h>sb_||
           std::max(w,h)>4*std::min(w,h)||(std::max(w,h)==32&&std::min(w,h)<16)||
           r+h>sr_+sb_||c+w>sc_+sb_||l.visible_width!=std::min(w,c1_-c)||l.visible_height!=std::min(h,r1_-r))
            throw std::runtime_error("AV1 block leaf bounds");
        for(unsigned y=r;y<r+l.visible_height;++y)for(unsigned x=c;x<c+l.visible_width;++x)
            if(cell(y,x).segment>=0)throw std::runtime_error("AV1 duplicate leaf");
        const Cell u=r>r0_?cell(r-1,c):Cell{},left=c>c0_?cell(r,c-1):Cell{},ul=r>r0_&&c>c0_?cell(r-1,c-1):Cell{};
        if((r>r0_&&u.segment<0)||(c>c0_&&left.segment<0)||(r>r0_&&c>c0_&&ul.segment<0))throw std::runtime_error("AV1 missing block neighbor");
        const unsigned pred=static_cast<unsigned>(u.segment<0?std::max(0,left.segment):left.segment<0?u.segment:ul.segment==u.segment?u.segment:left.segment);
        const unsigned sctx=ul.segment<0?0:ul.segment==u.segment&&ul.segment==left.segment?2:ul.segment==u.segment||ul.segment==left.segment||u.segment==left.segment?1:0;
        const unsigned kctx=u.skip+left.skip;
        Av1FirstBlock b;b.mi_width=w;b.mi_height=h;
        unsigned predicted=0;
        auto segment=[&](){
            if(!q_.segmentation)return;
            const auto cells=std::size_t(frame_.mi_cols)*frame_.mi_rows;
            if(!current_.empty()&&current_.size()!=cells)throw std::runtime_error("AV1 segment extent");
            if(!current_.empty()&&q_.temporal_update&&!b.skip)
                predicted=d.symbol(predicted_[u.predicted+left.predicted]);
            if(!current_.empty()&&(!q_.update_map||predicted)){
                if(!previous_.empty()){
                    if(previous_.size()!=cells)throw std::runtime_error("AV1 segment reference size");
                    b.segment=7;
                    for(unsigned y=r;y<r+l.visible_height;++y)
                        for(unsigned x=c;x<c+l.visible_width;++x)
                            b.segment=std::min<unsigned>(b.segment,previous_[std::size_t(y)*frame_.mi_cols+x]);
                }
            }else b.segment=b.skip?pred:segment_decode(d.symbol(seg_[sctx]),pred,q_.last_active+1);
            if(!current_.empty())for(unsigned y=r;y<r+l.visible_height;++y)
                std::fill_n(current_.begin()+std::size_t(y)*frame_.mi_cols+c,l.visible_width,static_cast<unsigned char>(b.segment));
        };
        if(q_.pre_skip)segment();
        const unsigned base=b.segment*8;
        const bool forced=q_.pre_skip&&(q_.feature_enabled[base+5]||q_.feature_enabled[base+6]||q_.feature_enabled[base+7]);
        b.skip_mode=video&&!forced&&video->read_skip(d,l);
        b.skip=b.skip_mode||(q_.pre_skip&&q_.segmentation&&q_.feature_enabled[b.segment*8+6])?1:d.symbol(skip_[kctx]);
        if(!q_.pre_skip)segment();
        b.lossless=q_.lossless[b.segment];
        if(!b.skip&&!q_.coded_lossless&&seq_.cdef&&!frame_.intrabc){
            const unsigned yr=(r-sr_)/16,xc=(c-sc_)/16,idx=yr*2+xc;
            if(cdef_[idx]<0){
                cdef_[idx]=static_cast<int>(d.literal(h_.cdef_bits));
                for(unsigned y=yr;y<yr+(h+15)/16;++y)for(unsigned x=xc;x<xc+(w+15)/16;++x)cdef_[2*y+x]=cdef_[idx];
            }
            b.cdef_index=cdef_[idx];
        }
        if(read_deltas_&&!(b.skip&&w==sb_&&h==sb_)){
            qindex_=static_cast<unsigned>(std::clamp(static_cast<int>(qindex_)+delta(d,dq_,q_.delta_q_res),1,255));
            ++b.delta_q_count;
            if(q_.delta_lf_present){
                const unsigned n=q_.delta_lf_multi?(seq_.mono?2:4):1;
                for(unsigned i=0;i<n;++i){lf_[i]=std::clamp(lf_[i]+delta(d,q_.delta_lf_multi?multi_[i]:dlf_,q_.delta_lf_res),-63,63);++b.delta_lf_count;}
            }
        }
        read_deltas_=false;b.qindex=qindex_;b.delta_lf=lf_;b.skip_count=skip_[kctx].back();b.segment_count=seg_[sctx].back();
        for(unsigned y=r;y<r+l.visible_height;++y)for(unsigned x=c;x<c+l.visible_width;++x)cell(y,x)={static_cast<int>(b.segment),b.skip,predicted};
        covered_+=l.visible_width*l.visible_height;
        return b;
    }catch(...){failed_=true;throw;}
}
}
