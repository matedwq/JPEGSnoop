#include "hevc_tu.hpp"
#include "hevc_substreams.hpp"
#include <stdexcept>
namespace cpv {
HevcTransformContexts init_hevc_transform_contexts(int qp){
    auto i=[&](unsigned v){return init_hevc_cabac(v,qp);};
    return {{i(153),i(138),i(138)},{i(111),i(141)},{i(154),i(154)},
            {i(94),i(138),i(182),i(154),i(154)}};
}
int read_hevc_qp_delta(HevcCabac& a,HevcTransformContexts& c,unsigned depth){
    if(depth!=8&&depth!=10&&depth!=12)throw std::runtime_error("HEVC QP bit depth");
    unsigned v=0;
    while(v<5&&a.regular(c.qp[v!=0]))++v;
    if(v==5){
        unsigned k=0;
        while(a.bypass()){
            if(k==6)throw std::runtime_error("HEVC QP suffix");
            v+=1u<<k++;
        }
        unsigned suffix=0;while(k--)suffix=suffix*2+a.bypass();
        v+=suffix;
    }
    int delta=int(v);
    if(v&&a.bypass())delta=-delta;
    const int extra=3*(int(depth)-8);
    if(delta<-(26+extra)||delta>25+extra)throw std::runtime_error("HEVC QP delta range");
    return delta;
}
namespace {
struct Tree {
    HevcCabac& a;HevcTransformContexts& c;const HevcTransformConfig& cfg;const HevcIntraCu& cu;
    HevcQpDeltaState& qp;const HevcTuConsumer& consume;
    bool walk(unsigned x,unsigned y,unsigned log,unsigned depth,unsigned idx,bool cb,bool cr,bool cb2=false,bool cr2=false){
        const unsigned max_depth=cfg.intra_depth+unsigned(cu.nxn);
        bool split=log>cfg.max_log2||(cu.nxn&&!depth)||
                   (cfg.inter&&cfg.partitioned&&!depth&&!max_depth&&log>cfg.min_log2);
        if(!split&&log>cfg.min_log2&&depth<max_depth)split=a.regular(c.split[5-log]);
        if(cfg.chroma==3||(cfg.chroma&&log>2)){
            if(depth>=c.chroma.size())throw std::runtime_error("HEVC chroma transform depth");
            const bool paired=cfg.chroma==2&&(!split||log==3);
            const bool parent_cb=cb,parent_cr=cr;
            cb=parent_cb&&a.regular(c.chroma[depth]);
            cb2=paired&&parent_cb&&a.regular(c.chroma[depth]);
            cr=parent_cr&&a.regular(c.chroma[depth]);
            cr2=paired&&parent_cr&&a.regular(c.chroma[depth]);
        }
        if(split){
            const auto half=1u<<(log-1);
            for(unsigned k=0;k<4;++k)
                if(!walk(x+(k%2)*half,y+(k/2)*half,log-1,depth+1,k,cb,cr,cb2,cr2))return false;
            return true;
        }
        HevcTu t;t.x=x;t.y=y;t.log2_size=log;t.depth=depth;
        // The root inter CBF already guarantees a coded component.
        t.y_cbf=(cfg.inter&&!depth&&!cb&&!cr)||a.regular(c.luma[depth==0]);
        if(cfg.chroma==3){
            t.chroma_log2=log;t.chroma_x=x;t.chroma_y=y;
            t.cb_cbf=cb;t.cr_cbf=cr;
        }else if(cfg.chroma&&(log>2||idx==3)){
            t.chroma_log2=log>2?log-1:2;
            t.chroma_x=log>2?x/2:(x-4)/2;
            t.chroma_y=(log>2?y:y-4)/(cfg.chroma==2?1:2);
            t.cb_lower=cb2;t.cr_lower=cr2;
            t.cb_cbf=cb;t.cr_cbf=cr;
        }
        // At 4x4 luma, inherited chroma CBF belongs to the entire 8x8
        // group; QP syntax may precede the first luma TU even when
        // the chroma coefficients themselves are only read at index 3.
        if(cfg.qp_delta_enabled&&!qp.coded&&(t.y_cbf||cb||cr||cb2||cr2)){
            qp.delta=read_hevc_qp_delta(a,c,cfg.bit_depth);qp.coded=true;t.qp_read=true;
        }
        t.qp_delta=qp.delta;
        return consume(t,a);
    }
};
}
bool read_hevc_transform_tree(HevcCabac& a,HevcTransformContexts& c,const HevcTransformConfig& cfg,
    const HevcIntraCu& cu,HevcQpDeltaState& qp,const HevcTuConsumer& consume){
    if(!consume||cfg.min_log2<2||cfg.max_log2>5||cfg.min_log2>cfg.max_log2||
       cfg.intra_depth>4||cfg.chroma>3||(cfg.bit_depth!=8&&cfg.bit_depth!=10&&cfg.bit_depth!=12)||
       cu.log2_size<3||cu.log2_size>6||cfg.min_log2>cu.log2_size||
       (cu.nxn&&cu.log2_size<=cfg.min_log2))throw std::runtime_error("HEVC TU config");
    const unsigned size=1u<<cu.log2_size;
    if(cu.x>64-size||cu.y>64-size||cu.x%size||cu.y%size)throw std::runtime_error("HEVC TU geometry");
    Tree t{a,c,cfg,cu,qp,consume};return t.walk(cu.x,cu.y,cu.log2_size,0,0,cfg.chroma!=0,cfg.chroma!=0);
}
HevcTu inspect_hevc_first_tu(const HevcPicture& p,std::size_t& bits){
    if(!inspect_hevc_scope(p).initial_candidate()||p.slices.size()!=1)throw std::runtime_error("HEVC first TU scope");
    const auto& s=p.slices.front();const auto& h=s.header;const auto& x=p.sps.core.prefix;
    if(!h.first||h.address||h.type!=2||s.first_ctb_ts||(!p.sps.core.sao&&(h.sao_luma||h.sao_chroma)))
        throw std::runtime_error("HEVC first TU slice");
    auto sub=map_hevc_substreams(s.nal,h);
    if(sub.size()!=1)throw std::runtime_error("HEVC TU subset");
    HevcCabac a(std::span<const std::uint8_t>(s.nal.rbsp).subspan(sub[0].rbsp_offset,sub[0].rbsp_size));
    auto c=init_hevc_intra_contexts(h.qp);auto t=init_hevc_transform_contexts(h.qp);
    HevcFirstCtuConfig ctu{x.width,x.height,x.min_cb_log2,x.ctb_log2,x.chroma,x.luma_depth,x.chroma_depth,h.sao_luma,h.sao_chroma};
    HevcTransformConfig cfg{x.min_tb_log2,x.max_tb_log2,x.intra_depth,x.chroma,x.luma_depth,p.pps.cu_qp_delta};
    auto pre=read_hevc_first_ctu(a,c,ctu);HevcTu out;bool found=false;HevcQpDeltaState qp;
    (void)read_hevc_first_cu_tree(a,c,ctu,pre,[&](const HevcIntraCu& cu,HevcCabac&,HevcIntraContexts&){
        (void)read_hevc_transform_tree(a,t,cfg,cu,qp,[&](const HevcTu& v,HevcCabac&){out=v;found=true;return false;});
        return false;
    });
    if(!found)throw std::runtime_error("HEVC first TU missing");
    bits=a.bits_read();return out;
}
}
