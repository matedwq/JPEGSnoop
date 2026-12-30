#include "av1_reconstruct.hpp"
#include "decode_policy.hpp"
#include "av1_inter.hpp"
#include "av1_cfl_prediction.hpp"
#include "av1_palette_prediction.hpp"
#include "av1_intrabc_prediction.hpp"
#include "av1_inverse_transform.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
namespace cpv {
namespace {
bool depth_ok(unsigned d){return d==8||d==10||d==12;}
bool same(const Av1ResidualTx& a,const Av1ResidualTx& b){
    return a.plane==b.plane&&a.row==b.row&&a.col==b.col&&a.size==b.size&&
        a.visible_width==b.visible_width&&a.visible_height==b.visible_height&&
        a.block_width==b.block_width&&a.block_height==b.block_height;
}
}
void av1_reconstruct_samples(unsigned d,std::span<const std::uint16_t> pred,
    std::span<const std::int32_t> residual,std::span<std::uint16_t> dst){
    if(!depth_ok(d)||pred.empty()||pred.size()!=dst.size()||
       (!residual.empty()&&residual.size()!=pred.size()))
        throw std::runtime_error("AV1 reconstruction sample extent");
    const auto max=static_cast<std::int64_t>((1u<<d)-1);
    for(auto v:pred)if(v>max)throw std::runtime_error("AV1 reconstruction prediction range");
    for(std::size_t i=0;i<pred.size();++i){
        const auto v=std::int64_t(pred[i])+(residual.empty()?0:residual[i]);
        dst[i]=static_cast<std::uint16_t>(std::clamp(v,std::int64_t(0),max));
    }
}
Av1TileReconstruction::Av1TileReconstruction(const Av1Sequence& s,const Av1FramePrefix& f,
    const Av1Quantization& q,unsigned r0,unsigned r1,unsigned c0,unsigned c1):s_(s),f_(f),q_(q){
    const unsigned sb=s.sb128?32:16;
    if(!depth_ok(s.depth)||s.sx>1||s.sy>s.sx||s.mono>1||s.sb128>1||
       !f.mi_cols||!f.mi_rows||f.mi_cols>16384||f.mi_rows>16384||
       r0>=r1||c0>=c1||r1>f.mi_rows||c1>f.mi_cols||r0%sb||c0%sb||
       (r1%sb&&r1!=f.mi_rows)||(c1%sb&&c1!=f.mi_cols)||(r1|c1)%2)
        throw std::runtime_error("AV1 reconstruction tile bounds");
    std::uint64_t total=0;
    for(unsigned p=0;p<(s.mono?1u:3u);++p){
        auto& a=planes_[p];const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        a.w=4*(((c1+sb-1)/sb*sb)>>sx);a.h=4*(((r1+sb-1)/sb*sb)>>sy);
        a.x0=4*(c0>>sx);a.x1=4*(c1>>sx);a.y0=4*(r0>>sy);a.y1=4*(r1>>sy);
        total+=std::uint64_t(a.w)*a.h;
    }
    // Temporary qualification resource ceiling: no oversized allocation.
    if(total>128ull*1024*1024)throw std::runtime_error("AV1 reconstruction raster budget");
    for(unsigned p=0;p<(s.mono?1u:3u);++p){
        auto& a=planes_[p];a.pixels.resize(std::size_t(a.w)*a.h,65535);
        a.ready.resize(std::size_t(a.w/4)*(a.h/4));
    }
}
Av1PredictionPlane Av1TileReconstruction::plane(unsigned p)const{
    if(p>2||(p&&s_.mono)||failed_)throw std::runtime_error("AV1 reconstruction plane");
    const auto& a=planes_[p];return {a.pixels,a.w,a.h,a.w,a.ready,a.x0,a.y0,a.x1,a.y1,{}};
}
void Av1TileReconstruction::begin(const Av1LeafPrefix& l){
    if(next_!=plan_.size())throw std::runtime_error("AV1 reconstruction incomplete leaf");
    row_=l.geometry.row;col_=l.geometry.col;next_=0;
    av1_residual_plan_into(plan_,s_,f_,l);
    if(plan_.empty())throw std::runtime_error("AV1 reconstruction empty leaf");
    for(unsigned p=0;p<(s_.mono?1u:3u);++p){
        auto& a=planes_[p];a.intrabc.clear();
        if(!l.modes.use_intrabc||(p&&!l.modes.has_chroma))continue;
        const auto m=av1_intrabc_prediction_params(s_,l,p,a.x0,a.y0,a.x1,a.y1);
        a.ix=m.x;a.iy=m.y;a.iw=m.w;a.ih=m.h;
        a.intrabc.resize(m.w*m.h);
        av1_predict_decoded_intrabc(plane(p),s_,l,p,a.intrabc);
    }
}
void Av1TileReconstruction::write(const Av1LeafPrefix& l,const Av1ResidualUnit& u){
    if(failed_||finished_)throw std::runtime_error("AV1 reconstruction state");
    try{
        if(row_!=l.geometry.row||col_!=l.geometry.col)begin(l);
        const auto& t=u.geometry;const auto& c=u.coeff;
        if(next_>=plan_.size()||!same(plan_[next_],t)||u.skipped!=bool(l.block.skip)||
           t.plane>2||c.tx_size!=t.size)
            throw std::runtime_error("AV1 reconstruction TX order");
        const auto g=av1_coeff_geometry(t.size);
        auto& a=planes_[t.plane];const unsigned x=4*t.col,y=4*t.row,w=g.width,h=g.height;
        if(x<a.x0||y<a.y0||x>=a.x1||y>=a.y1||w>a.w-x||h>a.h-y||
           t.visible_width!=std::min(w,a.x1-x)/4||t.visible_height!=std::min(h,a.y1-y)/4||
           c.values.size()!=g.count||(u.skipped&&c.eob)||c.eob>g.count)
            throw std::runtime_error("AV1 reconstruction TX bounds");
        for(unsigned j=0;j<h;j+=4)for(unsigned i=0;i<w;i+=4)
            if(a.ready[std::size_t((y+j)/4)*(a.w/4)+(x+i)/4])
                throw std::runtime_error("AV1 reconstruction overlapping TX");
        // Clear only the active rectangle, including the nominal edge padding.
        std::array<std::uint16_t,4096> prediction;
        auto dst=std::span(prediction).first(w*h);
        bool constant=false;
        std::fill(dst.begin(),dst.end(),0);
        if(l.reference){
            av1_predict_reference(s_,f_,l,t,dst);
            if(l.blend_mode>=0)av1_blend_reference(plane(t.plane),s_,l,t,dst);
        }else if(l.modes.use_intrabc){
            if(a.intrabc.empty()||x<a.ix||y<a.iy||x-a.ix+w>a.iw||y-a.iy+h>a.ih)
                throw std::runtime_error("AV1 reconstruction IntraBC TX extent");
            for(unsigned j=0;j<h;++j)
                std::copy_n(a.intrabc.begin()+std::size_t(y-a.iy+j)*a.iw+x-a.ix,w,dst.begin()+j*w);
        }else if(t.plane?!l.tools.u.empty():!l.tools.y.empty()){
            av1_predict_decoded_palette(s_,l,t,dst);
        }else if(t.plane&&l.modes.uv_mode==13&&(t.plane==1?l.modes.alpha_u:l.modes.alpha_v)){
            std::array<std::int16_t,1024> ac{};
            if(w*h>ac.size())throw std::runtime_error("AV1 reconstruction CfL extent");
            av1_predict_decoded_cfl(plane(0),plane(t.plane),s_,l,t,std::span(ac).first(w*h),dst);
        }else{
            const auto m=av1_predict_decoded_intra(plane(t.plane),s_,l,t,dst).mode;
            using M=Av1PreparedMode;
            constant=!decode_policy.scalar&&(m==M::dc||m==M::dc_top||m==M::dc_left||m==M::dc_mid);
        }
        // DC-only DCTs need a single quantizer and two rounded rotations.
        // Validate the entire coefficient tail even for synthetic callers.
        if(c.eob==1&&!l.block.lossless&&!c.tx_type&&!decode_policy.scalar&&
           std::none_of(c.values.begin()+1,c.values.end(),[](auto v){return v!=0;})){
            const auto delta=av1_inverse_dc(s_.depth,w,h,av1_dequant_dc(s_,q_,l.block,t.plane,c));
            const int maximum=(1<<s_.depth)-1;
            // A validated DC predictor has identical samples. Round the
            // inverse exactly once and broadcast the final clipped sample.
            auto active=constant?dst.first(1):dst;
            if(*std::max_element(active.begin(),active.end())>maximum)
                throw std::runtime_error("AV1 reconstruction prediction range");
            for(auto& v:active)v=static_cast<std::uint16_t>(std::clamp(v+delta,0,maximum));
        }else if(c.eob){
            constant=false;
            const auto dq=av1_dequantize(s_,q_,l.block,t.plane,c);
            // All inverse transforms overwrite the full destination span.
            std::array<std::int32_t,4096> residual;
            auto r=std::span(residual).first(w*h);
            const unsigned side=std::max(w,h);
            if(side==4){const auto a=av1_inverse_transform4(s_.depth,t.size,c.tx_type,l.block.lossless!=0,dq);std::copy(a.begin(),a.end(),r.begin());}
            else if(side==8)av1_inverse_transform8(s_.depth,t.size,c.tx_type,dq,r);
            else if(side==16)av1_inverse_transform16(s_.depth,t.size,c.tx_type,dq,r);
            else if(side==32)av1_inverse_transform32(s_.depth,t.size,c.tx_type,dq,r);
            else if(side==64)av1_inverse_transform64(s_.depth,t.size,c.tx_type,dq,r);
            else throw std::runtime_error("AV1 reconstruction inverse extent");
            av1_reconstruct_samples(s_.depth,dst,r,dst);
        }else{
            if(std::any_of(c.values.begin(),c.values.end(),[](auto v){return v!=0;}))
                throw std::runtime_error("AV1 reconstruction zero EOB coefficients");
            if(!constant)av1_reconstruct_samples(s_.depth,dst,{},dst);
        }
        // Store the full nominal TX, including frame-edge padding for CfL.
        // Only reconstructed cells become available to subsequent predictors.
        for(unsigned j=0;j<h;++j){
            auto line=a.pixels.data()+std::size_t(y+j)*a.w+x;
            if(constant)std::fill_n(line,w,dst[0]);
            else std::copy_n(dst.data()+j*w,w,line);
        }
        for(unsigned j=0;j<h;j+=4)for(unsigned i=0;i<w;i+=4)
            a.ready[std::size_t((y+j)/4)*(a.w/4)+(x+i)/4]=1;
        ++next_;
    }catch(...){failed_=true;throw;}
}
// Only a complete, shared prefix of reconstructed rows is displayable.
// Never expose the unwritten sentinel, or blend a partial block into a
// finished row. Missing rows use neutral grey at the original precision.
bool Av1TileReconstruction::finish_prefix(){
    if(failed_||finished_)return false;
    unsigned rows=planes_[0].y1;
    const unsigned count=s_.mono?1:3;
    for(unsigned p=0;p<count;++p){
        const auto& a=planes_[p];
        if(a.x0||a.y0)return false;
        unsigned y=0;
        for(;y<a.y1/4;++y){
            auto start=a.ready.data()+std::size_t(y)*(a.w/4);
            if(std::find(start,start+a.x1/4,0)!=start+a.x1/4)break;
        }
        rows=std::min(rows,(y*4)<<(p?s_.sy:0));
    }
    rows&=~7u;
    if(!rows)return false;
    for(unsigned p=0;p<count;++p){
        auto& a=planes_[p];
        for(unsigned y=rows>>(p?s_.sy:0);y<a.y1;++y)
            std::fill_n(a.pixels.data()+std::size_t(y)*a.w,a.x1,std::uint16_t(1u<<(s_.depth-1)));
    }
    finished_=true;
    return true;
}
void Av1TileReconstruction::finish(){
    if(failed_||finished_||plan_.empty()||next_!=plan_.size())throw std::runtime_error("AV1 reconstruction incomplete tile");
    for(unsigned p=0;p<(s_.mono?1u:3u);++p){
        const auto& a=planes_[p];
        for(unsigned y=a.y0/4;y<a.y1/4;++y)for(unsigned x=a.x0/4;x<a.x1/4;++x)
            if(!a.ready[std::size_t(y)*(a.w/4)+x])throw std::runtime_error("AV1 reconstruction missing cell");
    }
    finished_=true;
}
}
