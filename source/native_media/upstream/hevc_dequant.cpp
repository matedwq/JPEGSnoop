#include "hevc_dequant.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
int bd_offset(unsigned depth){if(depth!=8&&depth!=10&&depth!=12)throw std::runtime_error("HEVC QP bit depth");return 6*(int(depth)-8);}
void check_qp(int qp,int off){if(qp< -off||qp>51)throw std::runtime_error("HEVC luma QP");}
std::int64_t floor_div(std::int64_t n,std::int64_t d){return n>=0?n/d:-((-n+d-1)/d);}
}
int hevc_qp_delta(int predicted,int delta,unsigned depth){
    int off=bd_offset(depth);check_qp(predicted,off);
    if(delta<-(26+off/2)||delta>25+off/2)throw std::runtime_error("HEVC delta QP range");
    return (predicted+delta+52+2*off)%(52+off)-off;
}
int hevc_effective_qp(int luma,unsigned depth,unsigned component,int offset){
    int off=bd_offset(depth);check_qp(luma,off);
    if(component>2||offset< -24||offset>24||(!component&&offset))throw std::runtime_error("HEVC component QP");
    if(!component)return luma+off;
    int q=std::clamp(luma+offset,-off,57);
    constexpr int mapped[]={29,30,31,32,33,33,34,34,35,35,36,36,37,37};
    if(q>=30&&q<=43)q=mapped[q-30];else if(q>43)q-=6;
    return q+off;
}
// H.265 scaling_list_data. Only intra matrices can be used in a still IDR
// picture. Size 3 signals matrix IDs 0 and 3, with no chroma 32x32 blocks.
HevcWeights hevc_intra_weights(const HevcPicture& p){
    constexpr std::array<std::uint8_t,64> intra{
        16,16,16,16,17,18,21,24,
        16,16,16,16,17,19,22,25,
        16,16,17,18,20,22,25,29,
        16,16,18,21,24,27,31,36,
        17,17,20,24,30,35,41,47,
        18,19,22,27,35,44,54,65,
        21,22,25,31,41,54,70,88,
        24,25,29,36,47,65,88,115};
    HevcWeights out;
    if(!p.sps.core.scaling_enabled)return out;
    for(unsigned j=0;j<12;++j){
        out.dc[j]=16;
        if(j<3)out.values[j].fill(16);else out.values[j]=intra;
    }
    if(!p.pps.scaling_present&&!p.sps.core.scaling_present)return out;
    const auto& list=p.pps.scaling_present?p.pps.scaling:p.sps.core.scaling;
    if(list.size()!=20)throw std::runtime_error("HEVC incomplete scaling list");
    unsigned pos=0;
    for(unsigned s=0;s<4;++s)for(unsigned c=0;c<6;c+=s==3?3:1){
        const auto& m=list[pos++];
        if(m.size_id!=s||m.matrix_id!=c)throw std::runtime_error("HEVC scaling list order");
        if(c>=3)continue;
        unsigned j=3*s+c;
        if(!m.explicit_mode){
            if(m.pred_delta>c)throw std::runtime_error("HEVC scaling prediction");
            if(m.pred_delta){
                out.values[j]=out.values[j-m.pred_delta];out.dc[j]=out.dc[j-m.pred_delta];
            }
            continue;
        }
        unsigned n=s?8:4;
        if(m.deltas.size()!=n*n||m.dc_minus8< -7||m.dc_minus8>247)
            throw std::runtime_error("HEVC scaling coefficients");
        if(s>1)out.dc[j]=unsigned(8+m.dc_minus8);
        int v=s>1?int(out.dc[j]):8;
        unsigned k=0;
        for(unsigned diagonal=0;diagonal<2*n-1;++diagonal){
            for(unsigned x=diagonal<n?0:diagonal+1-n;x<n&&x<=diagonal;++x){
                v=(v+m.deltas[k++]+256)%256;
                out.values[j][(diagonal-x)*n+x]=static_cast<std::uint8_t>(v);
            }
        }
    }
    return out;
}
unsigned HevcWeights::weight(unsigned c,unsigned log,unsigned index)const{
    if(log<2||log>5||c>2||index>=(1u<<(2*log))||(log==5&&c))
        throw std::runtime_error("HEVC scaling position");
    unsigned j=(log-2)*3+c;
    if(log<=3)return values[j][index];
    if(!index)return dc[j];
    const unsigned shift=log-3;
    return values[j][((index>>(log+shift))<<3)+((index>>shift)&7)];
}
static int inverse_quant(int level,unsigned qp,unsigned log,unsigned depth,unsigned weight){
    int off=bd_offset(depth);
    if(level< -32768||level>32767||qp>unsigned(51+off)||log<2||log>5)throw std::runtime_error("HEVC inverse quant input");
    constexpr int scale[]={40,45,51,57,64,72};
    const unsigned shift=depth+log-5;
    const std::int64_t factor=std::int64_t(scale[qp%6])*weight*(std::int64_t(1)<<(qp/6));
    const auto value=floor_div(std::int64_t(level)*factor+(std::int64_t(1)<<(shift-1)),std::int64_t(1)<<shift);
    return int(std::clamp<std::int64_t>(value,-32768,32767));
}
int hevc_inverse_quant(int level,unsigned qp,unsigned log,unsigned depth){
    return inverse_quant(level,qp,log,depth,16);
}
HevcQpState::HevcQpState(HevcQpConfig cfg):cfg_(cfg),previous_(cfg.slice_qp){
    check_qp(previous_,bd_offset(cfg.bit_depth));
    if(cfg.cb_offset< -24||cfg.cb_offset>24||cfg.cr_offset< -24||cfg.cr_offset>24||
       (!cfg.delta_enabled&&cfg.qp_delta_depth))throw std::runtime_error("HEVC QP configuration");
    (void)hevc_qg_origin(0,0,cfg.ctb_log2,cfg.qp_delta_depth,cfg.min_cb_log2);
}
void HevcQpState::consume(unsigned ox,unsigned oy,const HevcIntegratedCtu& ctu,const HevcDequantConsumer& callback,const HevcCuQpConsumer& cu_qp,bool compact_dc){
    if(!callback||ctu.cus.empty())throw std::runtime_error("HEVC QP consumer");
    // Neighbours used in the QG predictor are restricted to the current CTU.
    constexpr int unset=1000;
    std::array<int,64> map;map.fill(unset);
    std::array<unsigned,2> origin{64,64};
    if(ctu.reset_qp)previous_=cfg_.slice_qp=ctu.slice_qp;
    if(cfg_.wpp&&ox==0)previous_=cfg_.slice_qp;
    int prediction=previous_,current=previous_;bool coded=false;
    for(const auto& cu:ctu.cus){
        const auto& c=cu.syntax;
        auto qg=hevc_qg_origin(c.x,c.y,cfg_.ctb_log2,cfg_.qp_delta_depth,cfg_.min_cb_log2);
        if(qg!=origin){
            previous_=current;origin=qg;coded=false;
            int left=origin[0]?map[origin[1]/8*8+origin[0]/8-1]:previous_;
            int above=origin[1]?map[(origin[1]/8-1)*8+origin[0]/8]:previous_;
            if(left==unset||above==unset)throw std::runtime_error("HEVC QP neighbour unavailable");
            prediction=int(floor_div(left+above+1,2));current=prediction;
        }
        for(const auto& tu:cu.tus){
            if(tu.qg_x!=origin[0]||tu.qg_y!=origin[1])throw std::runtime_error("HEVC QP group mismatch");
            if(tu.syntax.qp_read){
                if(coded||!cfg_.delta_enabled)throw std::runtime_error("HEVC duplicate QP delta");
                current=hevc_qp_delta(prediction,tu.syntax.qp_delta,cfg_.bit_depth);coded=true;
            }
            for(unsigned comp=0;comp<3;++comp){
                const auto& residual=tu.residual[comp];if(!residual)continue;
                int offset=comp==1?cfg_.cb_offset:comp==2?cfg_.cr_offset:0;
                const unsigned scale=cfg_.full_chroma?1:2;
                const int qp=comp&&cfg_.vertical_full?std::clamp(current+offset+bd_offset(cfg_.bit_depth),0,51+bd_offset(cfg_.bit_depth)):
                    hevc_effective_qp(current,cfg_.bit_depth,comp,offset);
                HevcDequantBlock block{comp,ox+(comp?scale*tu.syntax.chroma_x:tu.syntax.x),
                    oy+(comp?(cfg_.vertical_full?1:2)*tu.syntax.chroma_y:tu.syntax.y),residual->last.log2_size,
                    unsigned(qp),current,{}};
                if(compact_dc&&!c.bypass&&!tu.skip[comp]&&(comp||block.log2_size!=2)&&
                   residual->nonzero==1&&block.log2_size>=2&&block.log2_size<=5&&
                   residual->coefficients.size()==(1u<<(2*block.log2_size))&&residual->coefficients[0]){
                    const unsigned w=cfg_.weights?cfg_.weights->weight(comp,block.log2_size,0):16;
                    block.dc=inverse_quant(residual->coefficients[0],block.effective_qp,block.log2_size,cfg_.bit_depth,w);
                    callback(std::move(block));
                    continue;
                }
                block.coefficients.reserve(residual->coefficients.size());
                unsigned i=0;
                for(int v:residual->coefficients){
                    // Zero stays zero for every QP and scaling matrix.
                    if(c.bypass||!v)block.coefficients.push_back(v);
                    else{
                        unsigned w=cfg_.weights?cfg_.weights->weight(comp,block.log2_size,i):16;
                        block.coefficients.push_back(inverse_quant(v,block.effective_qp,block.log2_size,cfg_.bit_depth,w));
                    }
                    ++i;
                }
                callback(std::move(block));
            }
        }
        if(cu_qp)cu_qp(ox+c.x,oy+c.y,c.log2_size,current);
        unsigned size=1u<<c.log2_size;
        for(unsigned y=c.y;y<c.y+size;y+=8)for(unsigned x=c.x;x<c.x+size;x+=8)
            map[y/8*8+x/8]=current;
    }
    previous_=current;
}
HevcSliceSummary inspect_hevc_dequant_slice(const HevcPicture& p,const HevcDequantConsumer& consumer){
    if(p.slices.size()!=1)throw std::runtime_error("HEVC QP slice scope");
    const auto& h=p.slices.front().header;const auto& x=p.sps.core.prefix;
    const auto weights=hevc_intra_weights(p);
    HevcQpState state({h.qp,p.pps.cb_offset+h.cb_delta,p.pps.cr_offset+h.cr_delta,x.luma_depth,
                       x.ctb_log2,x.min_cb_log2,p.pps.qp_delta_depth,p.pps.cu_qp_delta,p.pps.wpp,
                       p.sps.core.scaling_enabled?&weights:nullptr,x.chroma==3,x.chroma>=2});
    return inspect_hevc_integrated_slice(p,[&](unsigned ox,unsigned oy,const HevcIntegratedCtu& ctu){state.consume(ox,oy,ctu,consumer);});
}
}
