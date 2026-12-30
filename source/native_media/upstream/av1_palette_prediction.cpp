#include "av1_palette_prediction.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
bool dim(unsigned n){return n==4||n==8||n==16||n==32||n==64;}
}
void av1_predict_palette(unsigned depth,std::span<const unsigned> colors,
    const Av1PaletteMap& m,unsigned x,unsigned y,unsigned w,unsigned h,
    std::span<std::uint16_t> dst){
    if((depth!=8&&depth!=10&&depth!=12)||colors.size()<2||colors.size()>8||
       !dim(m.width)||!dim(m.height)||!m.visible_width||!m.visible_height||
       m.visible_width>m.width||m.visible_height>m.height||
       (m.visible_width|m.visible_height|x|y)%4||
       !dim(w)||!dim(h)||x>=m.width||y>=m.height||w>m.width-x||h>m.height-y||
       m.indices.size()!=m.width*m.height||dst.size()!=w*h)
        throw std::runtime_error("AV1 palette prediction geometry");
    const unsigned max=(1u<<depth)-1;
    if(std::any_of(colors.begin(),colors.end(),[=](unsigned v){return v>max;}))
        throw std::runtime_error("AV1 palette prediction color");
    for(unsigned r=0;r<h;++r)for(unsigned c=0;c<w;++c)
        if(m.indices[(y+r)*m.width+x+c]>=colors.size())
            throw std::runtime_error("AV1 palette prediction index");
    for(unsigned r=0;r<h;++r)for(unsigned c=0;c<w;++c)
        dst[r*w+c]=static_cast<std::uint16_t>(colors[m.indices[(y+r)*m.width+x+c]]);
}
void av1_predict_decoded_palette(const Av1Sequence& s,const Av1LeafPrefix& l,
    const Av1ResidualTx& t,std::span<std::uint16_t> dst){
    if(t.plane>2||l.modes.use_intrabc||(t.plane&&(s.mono||!l.modes.has_chroma||
       l.tools.u.size()!=l.tools.v.size()||l.modes.uv_mode!=0))||
       (!t.plane&&(l.modes.y_mode!=0||l.tools.filter_mode>=0)))
        throw std::runtime_error("AV1 decoded palette mode");
    (void)av1_transform_edges(s,l,t); // validate TX origin and visible extent
    const auto& p=l.geometry;
    const auto& m=t.plane?l.maps.uv:l.maps.y;
    const auto& colors=t.plane==0?l.tools.y:t.plane==1?l.tools.u:l.tools.v;
    const unsigned sx=t.plane?s.sx:0,sy=t.plane?s.sy:0;
    const unsigned x=4*(t.col-(p.col>>sx)),y=4*(t.row-(p.row>>sy));
    const auto g=av1_coeff_geometry(t.size);
    if(m.width!=4*((p.width+sx)>>sx)||m.height!=4*((p.height+sy)>>sy)||
       m.visible_width!=4*((p.visible_width+sx)>>sx)||m.visible_height!=4*((p.visible_height+sy)>>sy)||
       t.block_width!=m.width||t.block_height!=m.height)
        throw std::runtime_error("AV1 decoded palette map geometry");
    av1_predict_palette(s.depth,colors,m,x,y,g.width,g.height,dst);
}
}
