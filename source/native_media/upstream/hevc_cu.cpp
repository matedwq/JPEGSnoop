#include "hevc_cu.hpp"
#include "hevc_substreams.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
std::array<unsigned,3> hevc_intra_candidates(unsigned l,unsigned u){
    if(l>34||u>34)throw std::runtime_error("HEVC intra neighbour");
    if(l==u){
        if(l<2)return {0,1,26};
        return {l,2+(l+29)%32,2+(l-1)%32};
    }
    return {l,u,(l&&u)?0u:(l!=1&&u!=1)?1u:26u};
}
unsigned hevc_intra_remaining(std::array<unsigned,3> a,unsigned k){
    std::sort(a.begin(),a.end());
    if(k>31||a[2]>34||a[0]==a[1]||a[1]==a[2])throw std::runtime_error("HEVC intra remainder");
    for(auto v:a)if(k>=v)++k;
    return k;
}
unsigned hevc_intra_chroma(unsigned luma,unsigned code){
    if(luma>34||code>4)throw std::runtime_error("HEVC chroma mode");
    constexpr unsigned mode[4]={0,26,10,1};
    if(code==4)return luma;
    return mode[code]==luma?34:mode[code];
}
namespace {
unsigned fixed(HevcCabac& a,unsigned n){unsigned v=0;while(n--)v=2*v+a.bypass();return v;}
struct Tree {
    HevcCabac& a;HevcIntraContexts& c;const HevcFirstCtuConfig& cfg;const HevcCuConsumer& consume;
    std::array<unsigned char,256> depths,modes;
    const HevcCuBoundary* left;const HevcCuBoundary* above;
    unsigned get(const std::array<unsigned char,256>& grid,unsigned x,unsigned y)const{return grid[(y/4)*16+x/4];}
    void fill(std::array<unsigned char,256>& grid,unsigned x,unsigned y,unsigned size,unsigned v){
        for(unsigned j=y;j<y+size;j+=4)for(unsigned i=x;i<x+size;i+=4)grid[(j/4)*16+i/4]=static_cast<unsigned char>(v);
    }
    unsigned candidate(unsigned x,unsigned y)const{auto v=get(modes,x,y);return v==255?1:v;}
    bool leaf(unsigned x,unsigned y,unsigned log,unsigned depth){
        HevcIntraCu out;out.x=x;out.y=y;out.log2_size=log;out.depth=depth;
        out.bypass=cfg.allow_bypass&&a.regular(c.transquant_bypass);
        out.nxn=log==cfg.min_cb_log2&&!a.regular(c.part_mode);
        const auto size=1u<<log,pu=out.nxn?size/2:size,count=out.pu_count();
        std::array<bool,4> prev{};
        for(unsigned i=0;i<count;++i)prev[i]=a.regular(c.prev_intra_luma);
        for(unsigned i=0;i<count;++i){
            unsigned px=x+(i%2)*pu,py=y+(i/2)*pu;
            unsigned lm=px?candidate(px-1,py):left?left->right_mode[py/4]:1;
            if(lm==255)lm=1;
            // The above MPM is DC at the top CTU boundary, independently of split-depth availability.
            auto cand=hevc_intra_candidates(lm,py?candidate(px,py-1):1);
            if(prev[i]){
                unsigned k=0;if(a.bypass())k=1+unsigned(a.bypass());out.luma[i]=cand[k];
            }else out.luma[i]=hevc_intra_remaining(cand,fixed(a,5));
            fill(modes,px,py,pu,out.luma[i]);
        }
        if(cfg.chroma){
            for(unsigned i=0;i<(cfg.chroma==3?count:1u);++i){
                unsigned code=a.regular(c.intra_chroma)?fixed(a,2):4;
                out.chroma_modes[i]=hevc_intra_chroma(out.luma[i],code);
            }
            out.chroma_mode=out.chroma_modes[0];
        }
        if(!consume(out,a,c))return false;
        fill(depths,x,y,size,depth);return true;
    }
    bool walk(unsigned x,unsigned y,unsigned log,unsigned depth,bool root,bool root_split){
        const unsigned size=1u<<log;
        bool split=false;
        if(log>cfg.min_cb_log2){
            if(root)split=root_split;
            else if(x+size>cfg.width||y+size>cfg.height)split=true;
            else{
                auto deeper=[&](unsigned v){return v!=255&&v>depth;};
                unsigned ld=x?get(depths,x-1,y):left?left->right_depth[y/4]:255;
                unsigned ud=y?get(depths,x,y-1):above?above->bottom_depth[x/4]:255;
                unsigned inc=unsigned(deeper(ld))+unsigned(deeper(ud));
                split=a.regular(c.split[inc]);
            }
        }
        if(!split)return leaf(x,y,log,depth);
        const unsigned half=size/2;
        for(unsigned i=0;i<4;++i){
            const unsigned px=x+(i%2)*half,py=y+(i/2)*half;
            if(px<cfg.width&&py<cfg.height&&!walk(px,py,log-1,depth+1,false,false))return false;
        }
        return true;
    }
};
}
bool read_hevc_cu_tree(HevcCabac& a,HevcIntraContexts& c,const HevcFirstCtuConfig& cfg,
    const HevcFirstCtu& prefix,const HevcCuBoundary* left,const HevcCuBoundary* above,
    HevcCuBoundary& output,const HevcCuConsumer& consume){
    if(!consume||!cfg.width||!cfg.height||cfg.min_cb_log2<3||cfg.ctb_log2>6||
       cfg.min_cb_log2>cfg.ctb_log2||cfg.chroma>3)throw std::runtime_error("HEVC CU config");
    const auto min=1u<<cfg.min_cb_log2,size=1u<<cfg.ctb_log2;
    if(cfg.width%min||cfg.height%min)throw std::runtime_error("HEVC coded dimensions");
    const bool coded=size>min&&cfg.width>=size&&cfg.height>=size;
    if(prefix.root_split_coded!=coded||(!coded&&prefix.root_split!=(size>min)))
        throw std::runtime_error("HEVC root split consistency");
    Tree t{a,c,cfg,consume,{},{},left,above};t.depths.fill(255);t.modes.fill(255);
    if(!t.walk(0,0,cfg.ctb_log2,0,true,prefix.root_split))return false;
    output=HevcCuBoundary{};
    const unsigned w=std::min(cfg.width,size)/4,h=std::min(cfg.height,size)/4;
    for(unsigned i=0;i<h;++i){
        output.right_depth[i]=t.depths[i*16+w-1];output.right_mode[i]=t.modes[i*16+w-1];
    }
    for(unsigned i=0;i<w;++i)output.bottom_depth[i]=t.depths[(h-1)*16+i];
    return true;
}
bool read_hevc_first_cu_tree(HevcCabac& a,HevcIntraContexts& c,const HevcFirstCtuConfig& cfg,
    const HevcFirstCtu& prefix,const HevcCuConsumer& consume){
    HevcCuBoundary out;return read_hevc_cu_tree(a,c,cfg,prefix,nullptr,nullptr,out,consume);
}
HevcIntraCu inspect_hevc_first_cu(const HevcPicture& p,std::size_t& bits){
    if(!inspect_hevc_scope(p).initial_candidate()||p.slices.size()!=1)
        throw std::runtime_error("HEVC first CU scope");
    const auto& s=p.slices.front();const auto& h=s.header;const auto& x=p.sps.core.prefix;
    if(!h.first||h.address||h.type!=2||s.first_ctb_ts||(!p.sps.core.sao&&(h.sao_luma||h.sao_chroma)))
        throw std::runtime_error("HEVC first CU slice");
    auto sub=map_hevc_substreams(s.nal,h);
    if(sub.size()!=1)throw std::runtime_error("HEVC CU subset");
    auto c=init_hevc_intra_contexts(h.qp);
    HevcCabac a(std::span<const std::uint8_t>(s.nal.rbsp).subspan(sub[0].rbsp_offset,sub[0].rbsp_size));
    HevcFirstCtuConfig cfg{x.width,x.height,x.min_cb_log2,x.ctb_log2,x.chroma,x.luma_depth,x.chroma_depth,h.sao_luma,h.sao_chroma};
    auto pre=read_hevc_first_ctu(a,c,cfg);HevcIntraCu out;bool found=false;
    (void)read_hevc_first_cu_tree(a,c,cfg,pre,[&](const HevcIntraCu& v,HevcCabac&,HevcIntraContexts&){out=v;found=true;return false;});
    if(!found)throw std::runtime_error("HEVC first CU missing");
    bits=a.bits_read();return out;
}
}
