#include "av1_tile_prefix.hpp"
#include "av1_inter.hpp"
#include "av1_coeff_scan.hpp"
#include <algorithm>
namespace cpv {
namespace {
constexpr bool smooth_mode(int m){return m>=9&&m<=11;}
}
Av1TilePrefixReader::Av1TilePrefixReader(Av1RangeDecoder& d,const Av1Sequence& s,const Av1FramePrefix& f,const Av1Quantization& q,const Av1FilterHeader& h,unsigned r0,unsigned r1,unsigned c0,unsigned c1):
    d_(d),s_(s),f_(f),h_(h),r0_(r0),r1_(r1),c0_(c0),c1_(c1),sb_(s.sb128?32:16),sr_(r0),
    walker_(r0,r1,c0,c1,s.sb128!=0),blocks_(s,f,q,h,r0,r1,c0,c1),
    above_(c1-c0),left_(sb_){
    if(!s_.mono){
        smooth_uv_above_.resize((c1_-c0_)>>s_.sx);
        smooth_uv_left_.resize(sb_>>s_.sy);
    }
    if(f_.intrabc)mv_band_.resize(static_cast<std::size_t>(sb_+5)*(c1_-c0_));
}
Av1IntrabcNeighbor& Av1TilePrefixReader::mv_cell(unsigned row,unsigned col){
    if(mv_band_.empty()||row<r0_||row>=r1_||row+5<sr_||row>=sr_+sb_||col<c0_||col>=c1_)
        throw std::runtime_error("AV1 IntraBC rolling MI bounds");
    return mv_band_[static_cast<std::size_t>((row-r0_)%(sb_+5))*(c1_-c0_)+col-c0_];
}
bool Av1TilePrefixReader::next(const ResidualReader& residual,const RestorationVisitor& observe){
    if(!residual)throw std::runtime_error("AV1 tile requires residual reader");
    return walker_.next(d_,[&](unsigned r,unsigned c){
        if(c==c0_){
            std::fill(left_.begin(),left_.end(),Edge{});sr_=r;
            std::fill(smooth_uv_left_.begin(),smooth_uv_left_.end(),0);
            if(!mv_band_.empty())for(unsigned y=r;y<std::min(r+sb_,r1_);++y)
                std::fill_n(&mv_cell(y,c0_),c1_-c0_,Av1IntrabcNeighbor{});
        }
        blocks_.begin_sb(r,c);
        auto units=read_av1_restoration(d_,restoration_,s_,f_,h_,r,c);
        if(observe)observe(r,c,units);
    },[&](const Av1PartitionLeaf& l){
        const unsigned r=l.row,c=l.col;
        const Edge a=r==r0_?Edge{}:above_[c-c0_],b=c==c0_?Edge{}:left_[r-sr_];
        if((r!=r0_&&(a.mode<0||a.end!=r))||(c!=c0_&&(b.mode<0||b.end!=c)))
            throw std::runtime_error("AV1 missing tile prediction neighbor");
        Av1LeafPrefix p;p.geometry=l;
        p.block=blocks_.read(d_,l,video_);
        p.skip_mode=p.block.skip_mode;
        if(video_)video_->modes(d_,p,modes_,s_,f_,a.mode,b.mode);
        else p.modes=read_av1_intra_modes(d_,modes_,s_,f_,p.block,r,c,a.mode,b.mode);
        p.smooth_y=smooth_mode(a.mode)||smooth_mode(b.mode);
        if(p.modes.has_chroma){
            const unsigned cx=(c-c0_)>>s_.sx,cy=(r-sr_)>>s_.sy;
            p.smooth_uv=smooth_uv_above_.at(cx)||smooth_uv_left_.at(cy);
        }
        if(p.modes.use_intrabc){
            const Av1IntrabcGeometry g{r,c,4*l.width,4*l.height,r0_,r1_,c0_,c1_,
                s_.sb128!=0,p.modes.has_chroma!=0,s_.sx!=0,s_.sy!=0};
            const auto stack=av1_intrabc_stack(g,f_.mi_rows,f_.mi_cols,
                [&](unsigned y,unsigned x){return mv_cell(y,x);});
            p.predictor=av1_intrabc_predictor(g,stack.entries[0].mv,stack.entries[1].mv);
            p.displacement=av1_intrabc_add(p.predictor,read_av1_intrabc_difference(d_,dv_));
            if(!av1_intrabc_valid(g,p.displacement))throw std::runtime_error("AV1 invalid IntraBC source");
            p.modes.y_mode=0;p.modes.uv_mode=0;
        }
        if(p.reference||p.modes.use_intrabc){
            std::vector<unsigned> aw,lh;
            if(r!=r0_)for(unsigned x=0;x<l.visible_width;++x)aw.push_back(above_[c-c0_+x].var_tx);
            if(c!=c0_)for(unsigned y=0;y<l.visible_height;++y)lh.push_back(left_[r-sr_+y].var_tx);
            p.inter_tx=read_av1_var_tx(d_,var_tx_,l.width,l.height,l.visible_width,l.visible_height,
                h_.tx_mode,p.block.lossless!=0,p.block.skip!=0,aw,lh);
            const unsigned sz=static_cast<unsigned>(p.inter_tx.sizes.at(0));
            const auto tx=av1_coeff_geometry(sz);
            p.tx={false,sz,tx.width,tx.height,0,0}; // first transform only
        }else{
        std::array<unsigned,8> ay{},au{},by{},bu{};
        std::copy_n(a.y.begin(),a.ny,ay.begin());std::copy_n(a.u.begin(),a.nu,au.begin());
        std::copy_n(b.y.begin(),b.ny,by.begin());std::copy_n(b.u.begin(),b.nu,bu.begin());
        const Av1PaletteNeighbors nb{std::span<const unsigned>(ay).first(a.ny),std::span<const unsigned>(by).first(b.ny),std::span<const unsigned>(au).first(a.nu),std::span<const unsigned>(bu).first(b.nu)};
        p.tools=read_av1_intra_tools(d_,tools_,s_,f_,p.block,p.modes,r,nb);
        p.maps=read_av1_palette_maps(d_,maps_,s_,f_,p.block,p.tools,r,c);
        p.tx=read_av1_intra_tx_size(d_,tx_,p.block,h_,p.maps,a.tx,b.tx);
        }
        // Never advance to the next partition before the caller consumes residual syntax.
        residual(d_,p);
        if(p.modes.has_chroma){
            const unsigned cx=(c-c0_)>>s_.sx,cy=(r-sr_)>>s_.sy;
            const unsigned cw=std::max(1u,l.visible_width>>s_.sx);
            const unsigned ch=std::max(1u,l.visible_height>>s_.sy);
            if(cx+cw>smooth_uv_above_.size()||cy+ch>smooth_uv_left_.size())
                throw std::runtime_error("AV1 chroma smooth context bounds");
            const std::uint8_t v=!p.reference&&!p.modes.use_intrabc&&smooth_mode(p.modes.uv_mode);
            std::fill_n(smooth_uv_above_.begin()+cx,cw,v);
            std::fill_n(smooth_uv_left_.begin()+cy,ch,v);
        }
        Edge e;e.mode=p.modes.y_mode;e.ny=static_cast<unsigned>(p.tools.y.size());e.nu=static_cast<unsigned>(p.tools.u.size());
        if(e.ny>8||e.nu>8||e.mode<0||e.mode>12||p.tx.deferred_intrabc)throw std::runtime_error("AV1 tile prefix output");
        std::copy(p.tools.y.begin(),p.tools.y.end(),e.y.begin());std::copy(p.tools.u.begin(),p.tools.u.end(),e.u.begin());
        if(!mv_band_.empty())for(unsigned y=r;y<r+l.visible_height;++y)
            for(unsigned x=c;x<c+l.visible_width;++x){
                auto& n=mv_cell(y,x);
                if(n.decoded)throw std::runtime_error("AV1 duplicate IntraBC MI record");
                n={true,p.modes.use_intrabc!=0,l.width,l.height,p.displacement};
            }
        if(p.reference||p.modes.use_intrabc){
            // Intra tx_depth uses nominal inter block dimensions; txfm_split
            // uses actual neighboring TX dimensions, or nominal dimensions on skip.
            e.end=r+l.visible_height;e.tx=l.width*4;
            for(unsigned x=0;x<l.visible_width;++x){
                const auto sz=p.inter_tx.sizes[(l.visible_height-1)*l.width+x];
                if(sz<0)throw std::runtime_error("AV1 missing IntraBC bottom TX");
                e.var_tx=p.block.skip?e.tx:av1_coeff_geometry(static_cast<unsigned>(sz)).width;
                above_[c-c0_+x]=e;
            }
            e.end=c+l.visible_width;e.tx=l.height*4;
            for(unsigned y=0;y<l.visible_height;++y){
                const auto sz=p.inter_tx.sizes[y*l.width+l.visible_width-1];
                if(sz<0)throw std::runtime_error("AV1 missing IntraBC right TX");
                e.var_tx=p.block.skip?e.tx:av1_coeff_geometry(static_cast<unsigned>(sz)).height;
                left_[r-sr_+y]=e;
            }
        }else{
            e.end=r+l.visible_height;e.tx=e.var_tx=p.tx.width;
            std::fill_n(above_.begin()+c-c0_,l.visible_width,e);
            e.end=c+l.visible_width;e.tx=e.var_tx=p.tx.height;
            std::fill_n(left_.begin()+r-sr_,l.visible_height,e);
        }
    });
}
}
