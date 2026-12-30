#include "av1_deblock_map.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
std::array<unsigned,4> av1_deblock_levels(const Av1Sequence& s,const Av1FramePrefix& f,
    const Av1Quantization& q,const Av1FilterHeader& h,const Av1FirstBlock& b){
    if(s.mono>1||f.frame_type||f.intrabc>1||q.segmentation>1||q.coded_lossless>1||
       q.delta_lf_present>1||q.delta_lf_multi>1||h.delta_enabled>1||
       b.segment>7||(!q.segmentation&&b.segment))
        throw std::runtime_error("AV1 deblock level context");
    for(unsigned i=0;i<4;++i)
        if(h.levels[i]>63||b.delta_lf[i]<-63||b.delta_lf[i]>63)
            throw std::runtime_error("AV1 deblock level input");
    if(h.ref_delta[0]<-64||h.ref_delta[0]>63)
        throw std::runtime_error("AV1 deblock intra ref delta");
    std::array<unsigned,4> out{};
    if(f.intrabc||q.coded_lossless||(!h.levels[0]&&!h.levels[1]))return out;
    for(unsigned i=0;i<(s.mono?2u:4u);++i){
        if(i>=2&&!h.levels[i])continue;
        const unsigned feature=8*b.segment+1+i;
        const int seg=q.segmentation&&q.feature_enabled[feature]?q.feature_data[feature]:0;
        if(seg<-63||seg>63)throw std::runtime_error("AV1 deblock segment delta");
        const int delta=q.delta_lf_present?b.delta_lf[q.delta_lf_multi?i:0]:0;
        int level=std::clamp(int(h.levels[i])+delta,0,63);
        level=std::clamp(level+seg,0,63);
        if(h.delta_enabled)level=std::clamp(level+h.ref_delta[0]*(level>=32?2:1),0,63);
        out[i]=static_cast<unsigned>(level);
    }
    return out;
}
Av1DeblockMap::Av1DeblockMap(const Av1Sequence& s,const Av1FramePrefix& f,
    const Av1Quantization& q,const Av1FilterHeader& h):s_(s),f_(f),q_(q),h_(h){
    if(s.sx>1||s.sy>s.sx||s.mono>1||!f.mi_cols||!f.mi_rows||
       f.mi_cols>16384||f.mi_rows>16384||(f.mi_cols|f.mi_rows)%2)
        throw std::runtime_error("AV1 deblock map geometry");
    std::uint64_t total=0;
    for(unsigned p=0;p<(s.mono?1u:3u);++p){
        auto& a=planes_[p];a.w=f.mi_cols>>(p?s.sx:0);a.h=f.mi_rows>>(p?s.sy:0);
        total+=std::uint64_t(a.w)*a.h;
    }
    if(total>8ull*1024*1024)throw std::runtime_error("AV1 deblock map budget");
    for(auto& a:planes_)a.cells.resize(std::size_t(a.w)*a.h);
}
void Av1DeblockMap::add(const Av1LeafPrefix& l,const Av1ResidualTx& t){
    if(finished_||t.plane>2||(t.plane&&(s_.mono||!l.modes.has_chroma))||
       (l.modes.use_intrabc&&!f_.intrabc))
        throw std::runtime_error("AV1 deblock map state");
    const auto g=av1_coeff_geometry(t.size);const unsigned w=g.width/4,h=g.height/4;
    auto& a=planes_[t.plane];
    const unsigned sx=t.plane?s_.sx:0,sy=t.plane?s_.sy:0;
    const auto& b=l.geometry;
    const unsigned bx=b.col>>sx,by=b.row>>sy,bw=(b.visible_width+sx)>>sx,bh=(b.visible_height+sy)>>sy;
    if(t.col>=a.w||t.row>=a.h||t.col<bx||t.row<by||t.col-bx>=bw||t.row-by>=bh||
       t.visible_width!=std::min(w,a.w-t.col)||t.visible_height!=std::min(h,a.h-t.row)||
       t.visible_width>bw-(t.col-bx)||t.visible_height>bh-(t.row-by))
        throw std::runtime_error("AV1 deblock map TX extent");
    auto header=h_;
    if(l.reference){
        if(l.ref_id<1||l.ref_id>7)throw std::runtime_error("AV1 filter reference");
        header.ref_delta[0]=h_.ref_delta[l.ref_id]+h_.mode_delta[!l.global_mv];
    }
    const auto levels=av1_deblock_levels(s_,f_,q_,header,l.block);
    const unsigned lv=t.plane?levels[t.plane+1]:levels[0],lh=t.plane?lv:levels[1];
    for(unsigned y=t.row;y<t.row+t.visible_height;++y)for(unsigned x=t.col;x<t.col+t.visible_width;++x)
        if(a.cells[std::size_t(y)*a.w+x].w)throw std::runtime_error("AV1 deblock map duplicate TX");
    for(unsigned y=t.row;y<t.row+t.visible_height;++y)for(unsigned x=t.col;x<t.col+t.visible_width;++x)
        a.cells[std::size_t(y)*a.w+x]={t.col,t.row,w,h,lv,lh,l.reference&&l.block.skip,bx,by};
}
std::vector<Av1DeblockBoundary> Av1DeblockMap::finish(){
    if(finished_)throw std::runtime_error("AV1 deblock map finished");
    for(const auto& a:planes_)for(const auto& c:a.cells)
        if(!c.w)throw std::runtime_error("AV1 deblock map missing TX");
    std::vector<Av1DeblockBoundary> out;
    for(unsigned p=0;p<(s_.mono?1u:3u);++p){
        const auto& a=planes_[p];
        const unsigned sx=p?s_.sx:0,sy=p?s_.sy:0;
        const unsigned vw=f_.width?((f_.width+4*(1u<<sx)-1)>>(2+sx)):a.w;
        const unsigned vh=f_.height?((f_.height+4*(1u<<sy)-1)>>(2+sy)):a.h;
        if(!vw||!vh||vw>a.w||vh>a.h)throw std::runtime_error("AV1 deblock visible geometry");
        for(unsigned dir=0;dir<2;++dir){
            for(unsigned y=0;y<vh;++y)for(unsigned x=0;x<vw;++x){
                if(dir?!y:!x)continue;
                const auto& q=a.cells[std::size_t(y)*a.w+x];
                const auto& b=a.cells[std::size_t(y-(dir?1:0))*a.w+x-(dir?0:1)];
                if(q.origin_x==b.origin_x&&q.origin_y==b.origin_y)continue;
                if(q.skipped_inter&&b.skipped_inter&&q.block_x==b.block_x&&q.block_y==b.block_y)continue;
                const unsigned level=dir?(q.lh?q.lh:b.lh):(q.lv?q.lv:b.lv);
                if(!level)continue;
                const unsigned n=dir?std::min(q.h,b.h):std::min(q.w,b.w);
                const unsigned width=p?(n==1?4:6):(n==1?4:n==2?8:16);
                out.push_back({p,4*x,4*y,width,level,dir?Av1DeblockEdge::horizontal:Av1DeblockEdge::vertical});
            }
        }
    }
    finished_=true;return out;
}
}
