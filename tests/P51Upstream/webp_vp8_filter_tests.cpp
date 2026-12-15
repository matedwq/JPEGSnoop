#include "webp_vp8.hpp"
#include <iostream>
#include <stdexcept>
void req(bool b,const char* s){if(!b)throw std::runtime_error(s);}
cpv::Vp8ResidualFrame fixture(bool simple,bool skip){
    cpv::Vp8ResidualFrame f;auto& m=f.modes;auto& h=m.header;
    h.width=32;h.height=16;h.filter_level=32;h.simple_filter=simple;
    m.mb_width=2;m.mb_height=1;m.macroblocks.resize(2);f.residuals.resize(2);
    for(auto& mb:m.macroblocks)mb.skip=skip;
    for(auto& r:f.residuals)r.has_y2=true;
    for(auto& q:f.quant)q=cpv::vp8_quant_matrix(h,0);
    return f;
}
int main(){try{
    cpv::Vp8Header h;h.filter_level=32;
    auto s=cpv::vp8_filter_strength(h,0,false);
    req(s.level==32&&s.interior==32&&s.limit==96&&s.hev==1,"base strength");
    h.sharpness=7;s=cpv::vp8_filter_strength(h,0,false);
    req(s.interior==2&&s.limit==66,"sharpness");
    h.segmented=true;h.absolute=true;h.segment_filter[1]=38;h.filter_deltas=true;h.ref_delta[0]=3;h.mode_delta[0]=-7;
    s=cpv::vp8_filter_strength(h,1,true);req(s.level==34&&s.hev==1,"segment intra4 delta");
    s=cpv::vp8_filter_strength(h,1,false);req(s.level==41&&s.hev==2,"segment ref delta");
    h.segment_filter[1]=-63;req(cpv::vp8_filter_strength(h,1,true).level==0,"negative clamp");
    for(bool simple:{false,true}){
        auto f=fixture(simple,true);auto p=cpv::reconstruct_vp8(f);
        for(auto* plane:{&p.y,&p.u,&p.v})for(unsigned y=0;y<plane->padded_height;++y)
            for(unsigned x=0;x<plane->stride;++x)plane->pixels[y*plane->stride+x]=x<plane->stride/2?100:108;
        cpv::vp8_loop_filter(p,f);
        auto& y=p.y.pixels;
        if(simple){req(y[14]==100&&y[15]==102&&y[16]==106&&y[17]==108,"simple outer");
            req(p.u.pixels[7]==100&&p.u.pixels[8]==108,"simple no chroma");}
        else{
            req(y[13]==101&&y[14]==102&&y[15]==103&&y[16]==105&&y[17]==106&&y[18]==107,"normal outer");
            req(p.u.pixels[7]==103&&p.u.pixels[8]==105&&p.v.pixels[7]==103,"normal chroma");
        }
    }
    auto f=fixture(false,true);f.modes.header.filter_level=0;
    auto p=cpv::reconstruct_vp8(f);p.y.pixels[15]=0;auto before=p.y.pixels;
    cpv::vp8_loop_filter(p,f);req(p.y.pixels==before,"zero frame level bypass");
    std::cout<<"Native VP8 filter: strength/segment/sharpness/HEV, simple and normal boundaries, chroma and bypass PASS\n";
    return 0;
}catch(const std::exception& ex){std::cerr<<ex.what()<<'\n';return 1;}}
