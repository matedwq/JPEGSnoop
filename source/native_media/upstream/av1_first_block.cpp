#include "av1_first_block.hpp"
#include "av1_block_state.hpp"
#include <algorithm>
namespace cpv {
Av1FirstBlock read_av1_first_block(Av1RangeDecoder& d,const Av1Sequence& s,const Av1FramePrefix& f,
    const Av1Quantization& q,const Av1FilterHeader& h,unsigned y,unsigned x){
    const unsigned sb=s.sb128?32:16;
    if(s.sb128>1||s.mono>1||s.cdef>1||f.intrabc>1||!f.mi_rows||!f.mi_cols||
       f.mi_rows>16384||f.mi_cols>16384||x>=f.mi_cols||y>=f.mi_rows||x%sb||y%sb||
       q.segmentation>1||q.pre_skip>1||q.last_active>7||q.base_q>255||
       q.delta_q_res>3||q.delta_lf_res>3||q.delta_q_present>1||q.delta_lf_present>1||
       q.delta_lf_multi>1||h.cdef_bits>3||q.coded_lossless>1)
        throw std::runtime_error("AV1 first block context");
    Av1FirstBlock b;Av1PartitionCdfs bank;
    for(unsigned l=s.sb128?5:4;;--l){
        const unsigned n=1u<<l;
        const auto part=read_av1_partition(d,bank,l,0,y+n/2<f.mi_rows,x+n/2<f.mi_cols);
        b.partition_path.push_back(static_cast<unsigned>(part));
        b.mi_width=b.mi_height=n;
        switch(part){
        case Av1Partition::none:break;
        case Av1Partition::split:if(!l)throw std::runtime_error("AV1 partition depth");continue;
        case Av1Partition::horz:case Av1Partition::horz_b:b.mi_height=n/2;break;
        case Av1Partition::vert:case Av1Partition::vert_b:b.mi_width=n/2;break;
        case Av1Partition::horz_a:case Av1Partition::vert_a:b.mi_width=b.mi_height=n/2;break;
        case Av1Partition::horz4:b.mi_height=n/4;break;
        case Av1Partition::vert4:b.mi_width=n/4;break;
        default:throw std::runtime_error("AV1 partition type");
        }
        break;
    }
    if(!b.mi_width||!b.mi_height)throw std::runtime_error("AV1 invalid leaf size");
    Av1BlockState state(s,f,q,h,y,f.mi_rows,x,f.mi_cols);
    state.begin_sb(y,x);
    auto out=state.read(d,{y,x,b.mi_width,b.mi_height,std::min(b.mi_width,f.mi_cols-x),std::min(b.mi_height,f.mi_rows-y)});
    out.partition_path=std::move(b.partition_path);
    return out;
}
}
