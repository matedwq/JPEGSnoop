#include "av1_tile_residual.hpp"
#include <algorithm>
namespace cpv {
namespace {
constexpr unsigned blocks[22][2]={{1,1},{1,2},{2,1},{2,2},{2,4},{4,2},{4,4},{4,8},{8,4},{8,8},{8,16},{16,8},{16,16},{16,32},{32,16},{32,32},{1,4},{4,1},{2,8},{8,2},{4,16},{16,4}};
constexpr int subsampled[22][2][2]={{{0,0},{0,0}},{{1,0},{-1,0}},{{2,-1},{0,0}},{{3,2},{1,0}},{{4,3},{-1,1}},{{5,-1},{3,2}},{{6,5},{4,3}},{{7,6},{-1,4}},{{8,-1},{6,5}},{{9,8},{7,6}},{{10,9},{-1,7}},{{11,-1},{9,8}},{{12,11},{10,9}},{{13,12},{-1,10}},{{14,-1},{12,11}},{{15,14},{13,12}},{{16,1},{-1,1}},{{17,-1},{2,2}},{{18,4},{-1,16}},{{19,-1},{5,17}},{{20,7},{-1,18}},{{21,-1},{8,19}}};
constexpr unsigned max_tx[]{0,5,6,1,7,8,2,9,10,3,11,12,4,4,4,4,13,14,15,16,17,18};
unsigned block_size(unsigned w,unsigned h){
    for(unsigned i=0;i<22;++i)if(blocks[i][0]==w&&blocks[i][1]==h)return i;
    throw std::runtime_error("AV1 residual block size");
}
unsigned plane_size(unsigned b,unsigned sx,unsigned sy){
    const int i=subsampled[b][sx][sy];
    if(i<0)throw std::runtime_error("AV1 invalid subsampled residual size");
    return static_cast<unsigned>(i);
}
unsigned chroma_tx(unsigned b){
    const unsigned sz=max_tx[b];const auto g=av1_coeff_geometry(sz);
    if(g.width==64||g.height==64)return g.width==16?9u:g.height==16?10u:3u;
    return sz;
}
} // namespace
std::vector<Av1ResidualTx> av1_residual_plan(const Av1Sequence& s,const Av1FramePrefix& f,const Av1LeafPrefix& l){
    std::vector<Av1ResidualTx> out;
    av1_residual_plan_into(out,s,f,l);
    return out;
}
void av1_residual_plan_into(std::vector<Av1ResidualTx>& out,const Av1Sequence& s,const Av1FramePrefix& f,const Av1LeafPrefix& l){
    const auto& p=l.geometry;const auto& b=l.block;
    if(s.sx>1||s.sy>1||s.mono>1||s.sb128>1||!f.mi_rows||!f.mi_cols||f.mi_rows>16384||f.mi_cols>16384||
       p.row>=f.mi_rows||p.col>=f.mi_cols||p.width!=b.mi_width||p.height!=b.mi_height||
       p.visible_width!=std::min(p.width,f.mi_cols-p.col)||p.visible_height!=std::min(p.height,f.mi_rows-p.row)||
       l.modes.use_intrabc>1||l.tx.deferred_intrabc||b.lossless>1||b.skip>1)
        throw std::runtime_error("AV1 residual leaf geometry");
    const unsigned block=block_size(p.width,p.height),sb=s.sb128?32:16;
    if(p.width>sb||p.height>sb||p.row%sb+p.height>sb||p.col%sb+p.width>sb)
        throw std::runtime_error("AV1 residual SB geometry");
    const bool has_chroma=!s.mono&&!(s.sy&&p.height==1&&!(p.row&1))&&!(s.sx&&p.width==1&&!(p.col&1));
    if(l.modes.has_chroma!=unsigned(has_chroma))throw std::runtime_error("AV1 residual chroma presence");
    const auto y=av1_coeff_geometry(l.tx.size);
    if(y.width!=l.tx.width||y.height!=l.tx.height||(b.lossless&&l.tx.size!=0))
        throw std::runtime_error("AV1 residual luma TX geometry");
    const bool inter=l.reference||l.modes.use_intrabc!=0;
    if(inter&&(l.inter_tx.width!=p.width||l.inter_tx.height!=p.height||
              l.inter_tx.sizes.size()!=p.width*p.height))
        throw std::runtime_error("AV1 residual inter TX map");
    const unsigned nx=std::max(1u,p.width/16),ny=std::max(1u,p.height/16);
    const unsigned chunk=nx>1||ny>1?12u:block;
    out.clear();
    for(unsigned cy=0;cy<ny;++cy)for(unsigned cx=0;cx<nx;++cx)for(unsigned plane=0;plane<(has_chroma?3u:1u);++plane){
        const unsigned sx=plane?s.sx:0,sy=plane?s.sy:0;
        const unsigned pb=plane_size(block,sx,sy),pc=plane_size(chunk,sx,sy);
        const unsigned sz=b.lossless?0u:plane?chroma_tx(pb):l.tx.size;
        const auto g=av1_coeff_geometry(sz);
        const unsigned tw=g.width/4,th=g.height/4,cw=blocks[pc][0],ch=blocks[pc][1];
        const unsigned r0=(p.row+16*cy)>>sy,c0=(p.col+16*cx)>>sx,r1=f.mi_rows>>sy,c1=f.mi_cols>>sx;
        if(inter&&!plane&&!b.lossless){
            // transform_tree starts at the entire chunk, not a raster scan of
            // the smallest leaves. Split the long dimension first, then quads.
            auto walk=[&](auto&& self,unsigned r,unsigned c,unsigned w,unsigned h)->void{
                if(r0+r>=r1||c0+c>=c1)return;
                const unsigned ry=16*cy+r,cx0=16*cx+c;
                const int id=l.inter_tx.sizes.at(ry*p.width+cx0);
                if(id<0)throw std::runtime_error("AV1 residual unwritten inter TX");
                const auto g=av1_coeff_geometry(static_cast<unsigned>(id));
                if(w<=g.width/4&&h<=g.height/4){
                    unsigned tx=0;
                    for(;tx<19;++tx){const auto v=av1_coeff_geometry(tx);if(v.width==4*w&&v.height==4*h)break;}
                    if(tx>=19)throw std::runtime_error("AV1 residual inter tree size");
                    const unsigned vw=std::min(w,c1-c0-c),vh=std::min(h,r1-r0-r);
                    for(unsigned y=0;y<vh;++y)for(unsigned x=0;x<vw;++x)
                        if(l.inter_tx.sizes.at((ry+y)*p.width+cx0+x)!=id)throw std::runtime_error("AV1 residual inter map mismatch");
                    out.push_back({0,r0+r,c0+c,tx,vw,vh,p.width*4,p.height*4});
                }else if(w>h){self(self,r,c,w/2,h);self(self,r,c+w/2,w/2,h);}
                else if(h>w){self(self,r,c,w,h/2);self(self,r+h/2,c,w,h/2);}
                else if(w>1){self(self,r,c,w/2,h/2);self(self,r,c+w/2,w/2,h/2);
                    self(self,r+h/2,c,w/2,h/2);self(self,r+h/2,c+w/2,w/2,h/2);}
                else throw std::runtime_error("AV1 residual inter tree depth");
            };
            walk(walk,0,0,cw,ch);
            continue;
        }
        if(tw>cw||th>ch||cw%tw||ch%th)throw std::runtime_error("AV1 residual TX tiling");
        for(unsigned r=0;r<ch;r+=th)for(unsigned c=0;c<cw;c+=tw){
            const unsigned row=r0+r,col=c0+c;
            if(row>=r1||col>=c1)continue;
            out.push_back({plane,row,col,sz,std::min(tw,c1-col),std::min(th,r1-row),blocks[pb][0]*4,blocks[pb][1]*4});
        }
    }
}
Av1TransformEdges av1_transform_edges(const Av1Sequence& s,const Av1LeafPrefix& l,const Av1ResidualTx& t){
    const auto& p=l.geometry;
    if(t.plane>2||s.sx>1||s.sy>1||(s.sy&&!s.sx)||p.intra_edges>=64||
       l.modes.use_intrabc||!p.visible_width||!p.visible_height||
       p.visible_width>p.width||p.visible_height>p.height||
       (t.plane&&(s.mono||!l.modes.has_chroma)))
        throw std::runtime_error("AV1 transform edge parameters");
    const unsigned sx=t.plane?s.sx:0,sy=t.plane?s.sy:0;
    const unsigned row0=p.row>>sy,col0=p.col>>sx;
    const unsigned vw=(p.visible_width+sx)>>sx,vh=(p.visible_height+sy)>>sy;
    const unsigned nx=16u>>sx,ny=16u>>sy;
    if(t.row<row0||t.col<col0||t.row-row0>=vh||t.col-col0>=vw)
        throw std::runtime_error("AV1 transform edge origin");
    const unsigned x=t.col-col0,y=t.row-row0;
    const unsigned cx=(x/nx)*nx,cy=(y/ny)*ny;
    const unsigned endx=std::min(vw,cx+nx),endy=std::min(vh,cy+ny);
    const auto g=av1_coeff_geometry(t.size);
    const unsigned tw=g.width/4,th=g.height/4;
    if((x-cx)%tw||(y-cy)%th||x+tw>cx+nx||y+th>cy+ny||
       t.visible_width!=std::min(tw,vw-x)||t.visible_height!=std::min(th,vh-y))
        throw std::runtime_error("AV1 transform edge geometry");
    // Layout bits: 444=0, 422=1, 420=2. Luma always uses 444.
    const unsigned bit=t.plane?sx+sy:0;
    const bool chunk_tr=cx+nx<vw||(cy==0&&(p.intra_edges&(1u<<bit)));
    const bool chunk_bl=cx==0&&(cy+ny<vh||(p.intra_edges&(8u<<bit)));
    return {x+tw<endx||(y==cy&&chunk_tr),
            x==cx&&(y+th<endy||chunk_bl)};
}
unsigned av1_residual_qindex(const Av1Quantization& q,const Av1FirstBlock& b,bool ignore){
    if(q.base_q>255||b.qindex>255||b.segment>7)throw std::runtime_error("AV1 residual Q index");
    const int alt=q.segmentation&&q.feature_enabled[b.segment*8]?q.feature_data[b.segment*8]:0;
    if(alt< -255||alt>255)throw std::runtime_error("AV1 residual ALT_Q");
    const unsigned base=!ignore&&q.delta_q_present?b.qindex:q.base_q;
    return static_cast<unsigned>(std::clamp(static_cast<int>(base)+alt,0,255));
}
Av1ResidualState::Av1ResidualState(const Av1Sequence& s,const Av1FramePrefix& f,const Av1Quantization& q,const Av1FilterHeader& h,unsigned r0,unsigned r1,unsigned c0,unsigned c1):
    s_(s),f_(f),q_(q),h_(h),r0_(r0),r1_(r1),c0_(c0),c1_(c1),sb_(s.sb128?32:16),next_r_(r0),next_c_(c0),bank_(q.base_q){
    if(s.sx>1||s.sy>1||s.mono>1||s.sb128>1||r0>=r1||c0>=c1||r1>f.mi_rows||c1>f.mi_cols||f.mi_rows>16384||f.mi_cols>16384||
       r0%sb_||c0%sb_||(r1%sb_&&r1!=f.mi_rows)||(c1%sb_&&c1!=f.mi_cols)||(r1&1)||(c1&1))
        throw std::runtime_error("AV1 residual tile bounds");
    for(unsigned p=0;p<(s.mono?1u:3u);++p){
        auto& a=planes_[p];const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        a.row0=r0>>sy;a.row1=r1>>sy;a.col0=c0>>sx;a.col1=c1>>sx;a.sb_height=sb_>>sy;
        a.above.resize(a.col1-a.col0);a.left.resize(a.sb_height);
    }
}
void Av1ResidualState::begin_sb(unsigned row,unsigned col){
    if(failed_||row!=next_r_||col!=next_c_||row>=r1_||col>=c1_)throw std::runtime_error("AV1 residual SB order");
    sr_=row;sc_=col;active_=true;
    if(col==c0_)for(unsigned p=0;p<(s_.mono?1u:3u);++p){
        auto& a=planes_[p];a.sb_row=row>>(p?s_.sy:0);std::fill(a.left.begin(),a.left.end(),Av1CoeffNeighbor{});
    }
    next_c_+=sb_;if(next_c_>=c1_){next_c_=c0_;next_r_+=sb_;}
}
void Av1ResidualState::read(Av1RangeDecoder& d,const Av1LeafPrefix& l,const Visitor& visit){
    if(failed_||!active_)throw std::runtime_error("AV1 residual state");
    try{
        const auto& p=l.geometry;
        if(p.row<sr_||p.col<sc_||p.row>=std::min(sr_+sb_,r1_)||p.col>=std::min(sc_+sb_,c1_))
            throw std::runtime_error("AV1 residual leaf outside SB");
        av1_residual_plan_into(plan_,s_,f_,l);
        const unsigned q=av1_residual_qindex(q_,l.block,true);
        const bool inter=l.reference||l.modes.use_intrabc!=0;
        // Transform types are local to this leaf; chroma references luma
        // already decoded in the current chunk (shared 4x4 chroma clamped).
        auto& types=types_;
        types.assign(inter?p.width*p.height:0,-1);
        for(const auto& t:plan_){
            auto& a=planes_[t.plane];
            if(t.row<a.sb_row||t.col<a.col0||t.row>=a.row1||t.col>=a.col1||t.row-a.sb_row+t.visible_height>a.left.size()||
               t.col-a.col0+t.visible_width>a.above.size())
                throw std::runtime_error("AV1 residual edge bounds");
            auto above=std::span<Av1CoeffNeighbor>(a.above).subspan(t.col-a.col0,t.visible_width);
            auto left=std::span<Av1CoeffNeighbor>(a.left).subspan(t.row-a.sb_row,t.visible_height);
            const Av1CoeffContext c{t.size,t.plane,t.block_width,t.block_height,above,left};
            Av1ResidualUnit u;u.geometry=t;u.skipped=l.block.skip!=0;
            if(u.skipped){
                u.coeff={t.size,0,0,std::vector<std::int32_t>(av1_coeff_geometry(t.size).count),{}};
            }else if(inter){
                unsigned inherited=0;
                if(t.plane){
                    const unsigned y=std::max(p.row,t.row<<s_.sy)-p.row,x=std::max(p.col,t.col<<s_.sx)-p.col;
                    if(y>=p.visible_height||x>=p.visible_width||types[y*p.width+x]<0)
                        throw std::runtime_error("AV1 residual missing luma type");
                    inherited=static_cast<unsigned>(types[y*p.width+x]);
                }
                u.coeff=bank_.read_inter(d,c,h_.reduced_tx_set!=0,l.block.lossless!=0,q,inherited);
            }else{
                u.coeff=bank_.read(d,c,h_.reduced_tx_set!=0,l.block.lossless!=0,q,
                    static_cast<unsigned>(l.modes.y_mode),l.tools.filter_mode,t.plane?static_cast<unsigned>(l.modes.uv_mode):0u);
            }
            if(inter&&!t.plane){
                for(unsigned y=t.row-p.row;y<t.row-p.row+t.visible_height;++y)
                    for(unsigned x=t.col-p.col;x<t.col-p.col+t.visible_width;++x)
                        types.at(y*p.width+x)=static_cast<int>(u.coeff.tx_type);
            }
            std::fill(above.begin(),above.end(),u.coeff.neighbor);
            std::fill(left.begin(),left.end(),u.coeff.neighbor);
            if(visit)visit(l,u);
        }
    }catch(...){failed_=true;throw;}
}
Av1TileResidualReader::Av1TileResidualReader(Av1RangeDecoder& d,const Av1Sequence& s,const Av1FramePrefix& f,const Av1Quantization& q,const Av1FilterHeader& h,unsigned r0,unsigned r1,unsigned c0,unsigned c1):
    prefix_(d,s,f,q,h,r0,r1,c0,c1),residual_(s,f,q,h,r0,r1,c0,c1){}
bool Av1TileResidualReader::next(const Av1ResidualState::Visitor& visit,const Av1TilePrefixReader::RestorationVisitor& observe){
    return prefix_.next([&](Av1RangeDecoder& d,const Av1LeafPrefix& l){residual_.read(d,l,visit);},
        [&](unsigned r,unsigned c,std::span<const Av1RestorationUnit> units){residual_.begin_sb(r,c);if(observe)observe(r,c,units);});
}
} // namespace cpv
