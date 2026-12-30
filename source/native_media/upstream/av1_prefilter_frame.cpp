#include "av1_prefilter_frame.hpp"
#include "av1_inter.hpp"
#include "av1_range.hpp"
#include "heif_parallel.hpp"
#include "plane_range.hpp"
#include "av1_wiener.hpp"
#include "av1_sgr.hpp"
#include "av1_superres.hpp"
#include "av1_grain_header.hpp"
#include "av1_grain.hpp"
#include <algorithm>
#include <utility>
#include <memory>
#include <tuple>
namespace cpv {
namespace {
void validate_axis(const std::vector<unsigned>& starts,unsigned end,unsigned sb){
    if(starts.size()<2||starts.size()>65||starts.front()!=0||starts.back()!=end)
        throw std::runtime_error("AV1 prefilter tile axis");
    for(std::size_t i=1;i<starts.size();++i)
        if(starts[i]<=starts[i-1]||(i+1<starts.size()&&starts[i]%sb))
            throw std::runtime_error("AV1 prefilter tile boundary");
}
}
Av1PrefilterAssembler::Av1PrefilterAssembler(const Av1Sequence& s,const Av1FramePrefix& f,
    const Av1TileLayout& layout):layout_(layout){
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||s.sb128>1||
       !f.width||!f.height||f.width>65536||f.height>65536||
       f.mi_cols!=2*((f.width+7)/8)||f.mi_rows!=2*((f.height+7)/8))
        throw std::runtime_error("AV1 prefilter frame geometry");
    const unsigned sb=s.sb128?32:16;
    validate_axis(layout.col_starts,f.mi_cols,sb);
    validate_axis(layout.row_starts,f.mi_rows,sb);
    count_=static_cast<unsigned>((layout.col_starts.size()-1)*(layout.row_starts.size()-1));
    result_.sequence=s;result_.frame=f;result_.plane_count=s.mono?1u:3u;
    std::uint64_t total=0;
    for(unsigned p=0;p<result_.plane_count;++p){
        auto& a=result_.planes[p];const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        a.width=(f.width+((1u<<sx)-1))>>sx;a.height=(f.height+((1u<<sy)-1))>>sy;
        a.stride=(4*f.mi_cols)>>sx;a.padded_height=(4*f.mi_rows)>>sy;
        total+=std::uint64_t(a.stride)*a.padded_height;
    }
    if(total>128ull*1024*1024)throw std::runtime_error("AV1 prefilter frame budget");
    for(unsigned p=0;p<result_.plane_count;++p){
        auto& a=result_.planes[p];a.pixels.resize(std::size_t(a.stride)*a.padded_height,65535);
    }
}
void Av1PrefilterAssembler::add(const Av1TileExtent& t,const Av1TileReconstruction& tile){
    const unsigned cols=static_cast<unsigned>(layout_.col_starts.size()-1);
    if(finished_||!tile.finished()||next_>=count_||t.id!=next_||t.row!=next_/cols||t.col!=next_%cols||
       t.mi_x0!=layout_.col_starts[t.col]||t.mi_x1!=layout_.col_starts[t.col+1]||
       t.mi_y0!=layout_.row_starts[t.row]||t.mi_y1!=layout_.row_starts[t.row+1])
        throw std::runtime_error("AV1 prefilter tile sequence");
    // Preflight all planes before committing any tile pixels.
    std::array<Av1PredictionPlane,3> views{};
    for(unsigned p=0;p<result_.plane_count;++p){
        const unsigned sx=p?result_.sequence.sx:0,sy=p?result_.sequence.sy:0;
        const auto v=tile.plane(p);const auto& dst=result_.planes[p];
        if(v.tile_x0!=(4*t.mi_x0>>sx)||v.tile_x1!=(4*t.mi_x1>>sx)||
           v.tile_y0!=(4*t.mi_y0>>sy)||v.tile_y1!=(4*t.mi_y1>>sy)||
           v.tile_x1>dst.stride||v.tile_y1>dst.padded_height||
           v.tile_x1>v.width||v.tile_y1>v.height||v.stride<v.width||
           v.height>v.pixels.size()/v.stride)
            throw std::runtime_error("AV1 prefilter tile plane geometry");
        views[p]=v;
    }
    for(unsigned p=0;p<result_.plane_count;++p){
        const auto& v=views[p];auto& dst=result_.planes[p];
        for(unsigned y=v.tile_y0;y<v.tile_y1;++y)
            std::copy_n(v.pixels.begin()+std::size_t(y)*v.stride+v.tile_x0,v.tile_x1-v.tile_x0,
                        dst.pixels.begin()+std::size_t(y)*dst.stride+v.tile_x0);
    }
    ++next_;
}
Av1PrefilterFrame Av1PrefilterAssembler::finish(){
    if(finished_||next_!=count_)throw std::runtime_error("AV1 prefilter incomplete frame");
    finished_=true;return std::move(result_);
}
void av1_deblock_frame(Av1PrefilterFrame& frame,std::vector<Av1DeblockBoundary> edges,unsigned sharpness){
    const auto& s=frame.sequence;const auto& f=frame.frame;
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||s.sb128>1||
       frame.plane_count!=(s.mono?1u:3u)||sharpness>7||!f.width||!f.height||
       f.width>65536||f.height>65536||f.mi_cols!=2*((f.width+7)/8)||f.mi_rows!=2*((f.height+7)/8))
        throw std::runtime_error("AV1 deblock frame geometry");
    for(unsigned p=0;p<frame.plane_count;++p){
        const auto& a=frame.planes[p];const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        if(a.width!=((f.width+(1u<<sx)-1)>>sx)||a.height!=((f.height+(1u<<sy)-1)>>sy)||
           a.stride!=(4*f.mi_cols>>sx)||a.padded_height!=(4*f.mi_rows>>sy)||
           a.pixels.size()!=std::size_t(a.stride)*a.padded_height||
           plane_exceeds(a.pixels,(1u<<s.depth)-1))
            throw std::runtime_error("AV1 deblock frame plane");
    }
    // Preflight before mutating; MI padding supplies the filter support.
    for(const auto& e:edges){
        if(e.plane>=frame.plane_count||!e.level||e.level>63||
           (e.edge!=Av1DeblockEdge::vertical&&e.edge!=Av1DeblockEdge::horizontal)||
           (e.width!=4&&(e.plane?e.width!=6:(e.width!=8&&e.width!=16)))||(e.x|e.y)%4)
            throw std::runtime_error("AV1 deblock frame edge");
        const auto& a=frame.planes[e.plane];const unsigned radius=e.width==16?7:e.width/2;
        if(e.x>=a.width||e.y>=a.height||
           (e.edge==Av1DeblockEdge::vertical?
            (e.x<radius||a.stride-e.x<radius||a.padded_height-e.y<4):
            (e.y<radius||a.padded_height-e.y<radius||a.stride-e.x<4)))
            throw std::runtime_error("AV1 deblock frame edge extent");
    }
    auto key=[&](const Av1DeblockBoundary& e){
        const unsigned sbheight=(64u<<s.sb128)>>(e.plane?s.sy:0);
        const bool hor=e.edge==Av1DeblockEdge::horizontal;
        return std::tuple(e.plane,e.y/sbheight,hor,hor?e.y:e.x,hor?e.x:e.y);
    };
    std::sort(edges.begin(),edges.end(),[&](const auto& a,const auto& b){return key(a)<key(b);});
    for(std::size_t i=1;i<edges.size();++i)
        if(key(edges[i-1])==key(edges[i]))throw std::runtime_error("AV1 deblock frame duplicate edge");
    for(const auto& e:edges){
        auto& a=frame.planes[e.plane];
        av1_deblock_edge(a.pixels,a.stride,a.padded_height,a.stride,e.x,e.y,e.edge,
                         s.depth,e.width,e.level,sharpness);
    }
}
namespace {
Av1PrefilterFrame decode_frame(std::span<const std::uint8_t> data,bool deblock,std::vector<Av1CdefBlock>* cdef_blocks=nullptr,
    Av1RestorationStripes* stripes=nullptr,bool* grain_pending=nullptr,
    Av1GrainHeader* grain=nullptr,bool allow_superres=false,Av1VideoFrame* video=nullptr,bool* incomplete=nullptr){
    const auto obus=parse_av1_obus(data);
    const Av1Obu* seq=nullptr;const Av1Obu* frame=nullptr;
    for(const auto& o:obus){
        if(o.type==1){if(seq||frame)throw std::runtime_error("AV1 prefilter sequence ordering");seq=&o;}
        if(o.type==3||o.type==6){if(!seq||frame)throw std::runtime_error("AV1 prefilter frame ordering");frame=&o;}
    }
    if(!seq||!frame)throw std::runtime_error("AV1 prefilter missing sequence/frame");
    if(frame->temporal_id||frame->spatial_id)throw Av1FrameUnsupported("AV1 prefilter layer selection deferred");
    const auto s=parse_av1_sequence(data.subspan(seq->payload_offset,seq->payload_size));
    const auto payload=data.subspan(frame->payload_offset,frame->payload_size);
    const auto f=video?video->geometry:parse_av1_frame_prefix(payload,s);
    if(grain_pending&&f.use_superres&&!allow_superres)throw Av1FrameUnsupported("AV1 native raster super-resolution deferred");
    const auto t=parse_av1_tile_layout(payload,s,f);
    const auto* previous=video&&video->primary!=7?video->refs[video->primary]:nullptr;
    const auto q=parse_av1_quantization(payload,s,f,t,previous?&previous->quant:nullptr);
    auto fh=parse_av1_filter_header(payload,s,f,q,video&&video->inter,video&&video->skip_pair[1],previous?&previous->filter:nullptr,video&&video->high_precision);
    if(previous){
        for(unsigned i=0;i<8;++i)if(!fh.ref_update[i])fh.ref_delta[i]=previous->filter.ref_delta[i];
        for(unsigned i=0;i<2;++i)if(!fh.mode_update[i])fh.mode_delta[i]=previous->filter.mode_delta[i];
    }
    if(video)video->prepare(t,q,fh);
    // Entropy and reconstruction stay tile-local; the assembled coded
    // frame is deblocked and CDEF-filtered before any horizontal resize.
    auto grainSequence=s;
    if(video&&!video->show&&!video->showable)grainSequence.film_grain=0;
    auto g=parse_av1_grain_header(payload,grainSequence,f,fh,frame->type,video&&video->inter);
    if(g.reference>=0){
        unsigned i=0;
        while(i<7&&video->ref_slot[i]!=unsigned(g.reference))++i;
        if(i==7||!video->refs[i]->grain.apply)throw std::runtime_error("AV1 missing grain parameters");
        auto inherited=video->refs[i]->grain;
        inherited.seed=g.seed;
        inherited.header_bytes=g.header_bytes;
        inherited.syntax_end_bit=g.syntax_end_bit;
        g=std::move(inherited);
    }
    if(grain_pending)*grain_pending=g.apply!=0;
    if(grain)*grain=g;
    const auto groups=collect_av1_tile_groups(data,t,g.header_bytes);
    Av1PrefilterAssembler result(s,f,t);
    std::unique_ptr<Av1DeblockMap> map;
    // Zero deblocking levels disable both directions, even with segment
    // deltas. The tile decoder still consumes all partition and filter syntax.
    if(deblock&&(fh.levels[0]||fh.levels[1]))map=std::make_unique<Av1DeblockMap>(s,f,q,fh);
    std::unique_ptr<Av1CdefMap> cdef;
    if(cdef_blocks){
        if(!deblock)throw std::runtime_error("AV1 CDEF requires Deblock");
        if(s.cdef&&!q.coded_lossless&&!f.intrabc)cdef=std::make_unique<Av1CdefMap>(s,f,q,fh);
    }
    if(stripes&&(!deblock||!cdef_blocks))throw std::runtime_error("AV1 restoration requires CDEF input");
    std::vector<Av1RestorationUnit> units;
    Av1TilePrefixReader::RestorationVisitor restoration;
    if(stripes&&std::ranges::any_of(fh.restoration_type,[](auto v){return v!=0;}))restoration=[&](unsigned,unsigned,std::span<const Av1RestorationUnit> u){
        if(u.size()>8ull*1024*1024-units.size())throw std::runtime_error("AV1 restoration unit budget");
        units.insert(units.end(),u.begin(),u.end());
    };
    const bool recover=incomplete&&!video&&s.still_picture&&!f.use_superres&&
                       groups.size()==1&&groups.front().tiles.size()==1;
    bool prefix=false;
    auto decodeTile=[&](const Av1TileExtent& v){
        Av1RangeDecoder decoder(data.subspan(v.offset,v.size),!f.disable_cdf);
        Av1TileResidualReader reader(decoder,s,f,q,fh,v.mi_y0,v.mi_y1,v.mi_x0,v.mi_x1);
        if(video){
            video->begin(reader,v);
            reader.segment_maps(video->segments,previous&&previous->raster.frame.mi_cols==f.mi_cols&&previous->raster.frame.mi_rows==f.mi_rows?std::span<const unsigned char>(previous->segments):std::span<const unsigned char>{});
        }
        auto tile=std::make_unique<Av1TileReconstruction>(s,f,q,v.mi_y0,v.mi_y1,v.mi_x0,v.mi_x1);
        unsigned last_row=~0u,last_col=~0u;
        try{
            while(reader.next([&](const Av1LeafPrefix& l,const Av1ResidualUnit& u){
                tile->write(l,u);if(map)map->add(l,u.geometry);
                if(cdef&&(last_row!=l.geometry.row||last_col!=l.geometry.col)){
                    cdef->add(l);last_row=l.geometry.row;last_col=l.geometry.col;
                }
            },restoration)){}
            tile->finish();decoder.finish();
        }catch(const Av1BadTermination&){
            if(!recover||!tile->finished())throw;
            *incomplete=true;
        }catch(const Av1Exhausted&){
            if(!recover||!tile->finish_prefix())throw;
            prefix=true;
            *incomplete=true;
        }
        if(video)video->finish(reader);
        return tile;
    };
    // A still without filter maps or restoration stripes has no cross-tile
    // mutable state. Limit scratch to two reconstructions and commit in
    // bitstream order only after both entropy decoders have terminated.
    const auto area=std::uint64_t(f.width)*f.height;
    const bool pairs=!video&&!map&&!cdef&&!restoration&&!decode_policy.serial&&
        area>=524288&&area<=(s.mono||s.sx?16u:8u)*1024*1024;
    for(const auto& group:groups){
        for(size_t i=0;i<group.tiles.size();){
            if(pairs&&i+1<group.tiles.size()){
                std::array<std::unique_ptr<Av1TileReconstruction>,2> tiles;
                heif_parallel_for(0,2,2,[&](size_t k){tiles[k]=decodeTile(group.tiles[i+k]);});
                for(auto& tile:tiles)result.add(group.tiles[i++],*tile);
            }else{
                const auto& v=group.tiles[i++];
                result.add(v,*decodeTile(v));
            }
        }
    }
    auto frame_result=result.finish();
    // Filter maps and stripe descriptors are incomplete after exhaustion.
    if(prefix)return frame_result;
    if(map)av1_deblock_frame(frame_result,map->finish(),fh.sharpness);
    if(cdef)*cdef_blocks=cdef->finish();
    if(stripes){
        if(f.use_superres&&!allow_superres)throw Av1FrameUnsupported("AV1 restoration super-resolution deferred");
        *stripes=av1_restoration_stripes(s,f,fh,units);
    }
    return frame_result;
}
}
Av1PrefilterFrame decode_av1_prefilter_frame(std::span<const std::uint8_t> data){return decode_frame(data,false);}
Av1PrefilterFrame decode_av1_deblocked_frame(std::span<const std::uint8_t> data){return decode_frame(data,true);}
Av1CdefInput decode_av1_cdef_input(std::span<const std::uint8_t> data){
    Av1CdefInput out;out.raster=decode_frame(data,true,&out.blocks);return out;
}
Av1PrefilterFrame av1_cdef_frame(const Av1CdefInput& input){
    const auto& src=input.raster;const auto& s=src.sequence;const auto& f=src.frame;
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||
       s.cdef>1||f.intrabc>1||!f.width||!f.height||f.width>65536||f.height>65536||
       f.mi_cols!=2*((f.width+7)/8)||f.mi_rows!=2*((f.height+7)/8)||
       src.plane_count!=(s.mono?1u:3u)||((!s.cdef||f.intrabc)&&!input.blocks.empty()))
        throw std::runtime_error("AV1 CDEF frame geometry");
    std::uint64_t total=0;
    for(unsigned p=0;p<src.plane_count;++p){
        const auto& a=src.planes[p];const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        if(a.width!=((f.width+(1u<<sx)-1)>>sx)||a.height!=((f.height+(1u<<sy)-1)>>sy)||
           a.stride!=(4*f.mi_cols>>sx)||a.padded_height!=(4*f.mi_rows>>sy)||
           a.pixels.size()!=std::size_t(a.stride)*a.padded_height||
           plane_exceeds(a.pixels,(1u<<s.depth)-1))
            throw std::runtime_error("AV1 CDEF frame plane");
        total+=a.pixels.size();
    }
    if(total>128ull*1024*1024)throw std::runtime_error("AV1 CDEF frame budget");
    const unsigned scale=1u<<(s.depth-8),cols=f.mi_cols/2,rows=f.mi_rows/2;
    const auto valid_secondary=[&](unsigned v){return v==0||v==scale||v==2*scale||v==4*scale;};
    std::vector<std::uint8_t> seen(std::size_t(cols)*rows);
    for(const auto& b:input.blocks){
        if((b.x|b.y)%8||b.x>=f.width||b.y>=f.height||b.index>7||
           b.y_primary>15*scale||b.uv_primary>15*scale||
           !valid_secondary(b.y_secondary)||!valid_secondary(b.uv_secondary)||
           b.damping<3+s.depth-8||b.damping>6+s.depth-8||
           (s.mono&&(b.uv_primary||b.uv_secondary))||
           (!b.y_primary&&!b.y_secondary&&!b.uv_primary&&!b.uv_secondary))
            throw std::runtime_error("AV1 CDEF frame block");
        auto& flag=seen[std::size_t(b.y/8)*cols+b.x/8];
        if(flag)throw std::runtime_error("AV1 CDEF duplicate frame block");
        flag=1;
    }
    // Separate destination is deliberate: every direction and halo reads
    // the original deblocked raster, even across tile and SB boundaries.
    auto dst=src;
    const auto& luma=src.planes[0];
    for(const auto& b:input.blocks){
        const auto params=av1_cdef_parameters(b,s,luma.pixels,luma.stride,luma.padded_height);
        for(unsigned p=0;p<src.plane_count;++p){
            const unsigned primary=p?b.uv_primary:params.y_primary,secondary=p?b.uv_secondary:b.y_secondary;
            if(!primary&&!secondary)continue;
            const unsigned sx=p?s.sx:0,sy=p?s.sy:0,w=8u>>sx,h=8u>>sy;
            const unsigned x=b.x>>sx,y=b.y>>sy;
            const auto& a=src.planes[p];
            std::array<std::uint16_t,144> halo{};
            for(unsigned j=0;j<h+4;++j)for(unsigned i=0;i<w+4;++i){
                const int xx=int(x)+int(i)-2,yy=int(y)+int(j)-2;
                halo[j*(w+4)+i]=(xx<0||yy<0||xx>=int(a.stride)||yy>=int(a.padded_height))?
                    65535:a.pixels[std::size_t(yy)*a.stride+unsigned(xx)];
            }
            const auto pixels=av1_cdef_filter(std::span<const std::uint16_t>(halo).first((w+4)*(h+4)),
                w,h,s.depth,p?params.uv_direction:params.y_direction,primary,secondary,b.damping-(p?1u:0u));
            auto& d=dst.planes[p];
            for(unsigned j=0;j<h;++j)
                std::copy_n(pixels.begin()+j*w,w,d.pixels.begin()+std::size_t(y+j)*d.stride+x);
        }
    }
    return dst;
}
Av1PrefilterFrame decode_av1_cdef_frame(std::span<const std::uint8_t> data){
    return av1_cdef_frame(decode_av1_cdef_input(data));
}
namespace {
Av1RestorationInput restoration_input(std::span<const std::uint8_t> data,bool* grain_pending=nullptr,Av1GrainHeader* grain=nullptr,bool allow_superres=false,Av1VideoFrame* video=nullptr,bool finalRaster=false,bool* incomplete=nullptr){
    Av1RestorationInput out;Av1CdefInput input;
    Av1RestorationStripes stripes;
    input.raster=decode_frame(data,true,&input.blocks,&stripes,grain_pending,grain,allow_superres,video,incomplete);
    out.wiener=std::move(stripes.wiener);out.sgr=std::move(stripes.sgr);
    // Public inspection keeps both stages. For final output an empty CDEF
    // pass and no restoration can transfer ownership of the validated tile
    // assembly directly. Compacting still checks every visible sample.
    if(finalRaster&&input.blocks.empty()&&out.wiener.empty()&&out.sgr.empty())
        out.cdef=std::move(input.raster);
    else{
        out.cdef=av1_cdef_frame(input);
        out.deblocked=std::move(input.raster);
    }
    if(out.cdef.frame.use_superres){
        out.cdef=av1_upscale_cdef_frame(out.cdef);
        // The saved restoration boundary rows are from pre-CDEF Deblock,
        // independently resized to display coordinates.
        if(!out.wiener.empty()||!out.sgr.empty())
            out.deblocked=av1_upscale_cdef_frame(out.deblocked);
    }
    return out;
}
}
Av1RestorationInput decode_av1_restoration_input(std::span<const std::uint8_t> data){
    return restoration_input(data,nullptr,nullptr,true);
}
namespace {
template<class Stripe>
std::vector<std::uint16_t> restoration_halo(const Av1RestorationInput& input,const Stripe& b){
    const auto& pre=input.deblocked;const auto& post=input.cdef;
    const auto& s=pre.sequence;const auto& f=pre.frame;
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||
       pre.plane_count!=(s.mono?1u:3u)||post.plane_count!=pre.plane_count||b.plane>=pre.plane_count||
       post.sequence.depth!=s.depth||post.sequence.mono!=s.mono||post.sequence.sx!=s.sx||post.sequence.sy!=s.sy||
       f.width!=post.frame.width||f.height!=post.frame.height||!f.width||!f.height||
       f.width>65536||f.height>65536||f.upscaled_width>65536||
       post.frame.use_superres!=f.use_superres||post.frame.upscaled_width!=f.upscaled_width||
       pre.upscaled!=post.upscaled||pre.upscaled!=bool(f.use_superres)||
       (f.use_superres?f.upscaled_width<=f.width:f.upscaled_width!=f.width))
        throw std::runtime_error("AV1 restoration halo frame context");
    const auto& a=pre.planes[b.plane];const auto& z=post.planes[b.plane];
    const unsigned sx=b.plane?s.sx:0,sy=b.plane?s.sy:0;
    if(a.width!=((f.upscaled_width+sx)>>sx)||a.height!=((f.height+sy)>>sy)||z.width!=a.width||z.height!=a.height||
       a.stride<a.width||a.padded_height<a.height||z.stride<z.width||z.padded_height<z.height||
       a.pixels.size()!=std::uint64_t(a.stride)*a.padded_height||
       z.pixels.size()!=std::uint64_t(z.stride)*z.padded_height||
       !b.width||b.width>384||!b.height||b.height>64||b.x>=a.width||b.y>=a.height||
       b.width>a.width-b.x||b.height>a.height-b.y)
        throw std::runtime_error("AV1 restoration halo plane context");
    const unsigned edges=(b.x?1u:0u)|(b.x+b.width<a.width?2u:0u)|(b.y?4u:0u)|(b.y+b.height<a.height?8u:0u);
    const unsigned step=64u>>sy,offset=8u>>sy;
    if(edges!=b.edges||(b.y&&(b.y+offset)%step)||
       b.height!=std::min(a.height-b.y,b.y?step:step-offset))
        throw std::runtime_error("AV1 restoration halo stripe context");
    // Visible picture boundaries replicate the last visible sample, never
    // MI padding. At internal vertical boundaries the outer row repeats
    // the second saved Deblock row; at a one-row tail, clamp that row too.
    std::vector<std::uint16_t> halo(std::size_t(b.width+6)*(b.height+6));
    for(int j=-3;j<int(b.height)+3;++j){
        const bool top=j<0&&(edges&4),bottom=j>=int(b.height)&&(edges&8);
        const auto& source=top||bottom?a:z;
        const int rel=top?std::max(-2,j):bottom?std::min(int(b.height)+1,j):
            std::clamp(j,0,int(b.height)-1);
        const unsigned yy=static_cast<unsigned>(std::clamp(int(b.y)+rel,0,int(a.height)-1));
        for(int i=-3;i<int(b.width)+3;++i){
            const unsigned xx=static_cast<unsigned>(std::clamp(int(b.x)+i,0,int(a.width)-1));
            const auto v=source.pixels[std::size_t(yy)*source.stride+xx];
            if(v>=(1u<<s.depth))throw std::runtime_error("AV1 restoration halo sample");
            halo[std::size_t(j+3)*(b.width+6)+i+3]=v;
        }
    }
    return halo;
}
}
std::vector<std::uint16_t> av1_wiener_halo(const Av1RestorationInput& input,const Av1WienerStripe& b){
    return restoration_halo(input,b);
}
std::vector<std::uint16_t> av1_sgr_halo(const Av1RestorationInput& input,const Av1SgrStripe& b){
    if(b.set>=16||b.weights[0]<-96||b.weights[0]>31||b.weights[1]<-32||b.weights[1]>95||
       (b.set>=10&&b.set<14&&b.weights[0]!=0)||(b.set>=14&&b.weights[1]!=95))
        throw std::runtime_error("AV1 SGR halo parameters");
    return restoration_halo(input,b);
}
namespace {
struct RestorationJob {
    unsigned plane,x,y,width,height;
    const Av1WienerStripe* wiener{};
    const Av1SgrStripe* sgr{};
};
Av1PrefilterFrame apply_restoration_frame(const Av1RestorationInput& input,bool wiener,bool sgr){
    const auto& src=input.cdef;const auto& s=src.sequence;const auto& f=src.frame;
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||
       src.plane_count!=(s.mono?1u:3u)||!f.width||!f.height||f.width>65536||f.height>65536||
       f.upscaled_width>65536||src.upscaled!=bool(f.use_superres)||
       (f.use_superres?f.upscaled_width<=f.width:f.upscaled_width!=f.width))
        throw std::runtime_error("AV1 restoration frame context");
    std::uint64_t total=0;
    for(unsigned p=0;p<src.plane_count;++p){
        const auto& a=src.planes[p];const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        if(a.width!=((f.upscaled_width+sx)>>sx)||a.height!=((f.height+sy)>>sy)||
           a.stride<a.width||a.padded_height<a.height||
           a.pixels.size()!=std::uint64_t(a.stride)*a.padded_height)
            throw std::runtime_error("AV1 restoration frame plane");
        total+=a.pixels.size();
    }
    constexpr std::size_t budget=8ull*1024*1024;
    const auto nw=wiener?input.wiener.size():0;
    const auto ns=sgr?input.sgr.size():0;
    if(total>128ull*1024*1024||nw>budget||ns>budget-nw)
        throw std::runtime_error("AV1 restoration frame budget");
    std::vector<RestorationJob> order;
    order.reserve(nw+ns);
    auto add=[&](RestorationJob b){
        if(b.plane>=src.plane_count||!b.width||!b.height||
           b.x>=src.planes[b.plane].width||b.y>=src.planes[b.plane].height||
           b.width>src.planes[b.plane].width-b.x||b.height>src.planes[b.plane].height-b.y)
            throw std::runtime_error("AV1 restoration frame stripe extent");
        order.push_back(b);
    };
    if(wiener)for(const auto& b:input.wiener)add({b.plane,b.x,b.y,b.width,b.height,&b,nullptr});
    if(sgr)for(const auto& b:input.sgr)add({b.plane,b.x,b.y,b.width,b.height,nullptr,&b});
    std::sort(order.begin(),order.end(),[](const auto& a,const auto& b){
        return std::tuple(a.plane,a.y,a.x)<std::tuple(b.plane,b.y,b.x);
    });
    // Validate legal vertical stripe geometry before checking overlaps.
    // All legal stripes in a given plane use the same vertical partition.
    const RestorationJob* prev=nullptr;
    for(const auto& b:order){
        const auto& a=src.planes[b.plane];
        const unsigned sy=b.plane?s.sy:0,step=64u>>sy,offset=8u>>sy;
        if(b.width>384||(b.y&&(b.y+offset)%step)||
           b.height!=std::min(a.height-b.y,b.y?step:step-offset))
            throw std::runtime_error("AV1 restoration frame stripe geometry");
        if(prev&&prev->plane==b.plane&&prev->y==b.y&&prev->x+prev->width>b.x)
            throw std::runtime_error("AV1 restoration frame overlapping stripes");
        prev=&b;
    }
    auto dst=src;
    for(const auto& b:order){
        // Never feed previously filtered output into either filter.
        const auto filtered=b.wiener?
            av1_wiener_filter(av1_wiener_halo(input,*b.wiener),b.width,b.height,s.depth,b.plane!=0,b.wiener->coefficients):
            av1_sgr_filter(av1_sgr_halo(input,*b.sgr),b.width,b.height,s.depth,b.sgr->set,b.sgr->weights);
        if(filtered.size()!=std::size_t(b.width)*b.height)
            throw std::runtime_error("AV1 restoration output extent");
        auto& a=dst.planes[b.plane];
        for(unsigned j=0;j<b.height;++j)
            std::copy_n(filtered.begin()+std::size_t(j)*b.width,b.width,
                a.pixels.begin()+std::size_t(b.y+j)*a.stride+b.x);
    }
    return dst;
}
}
Av1PrefilterFrame av1_wiener_frame(const Av1RestorationInput& input){
    return apply_restoration_frame(input,true,false);
}
Av1PrefilterFrame av1_sgr_frame(const Av1RestorationInput& input){
    return apply_restoration_frame(input,false,true);
}
Av1PrefilterFrame av1_restored_frame(const Av1RestorationInput& input){
    return apply_restoration_frame(input,true,true);
}
Av1PrefilterFrame decode_av1_restored_frame(std::span<const std::uint8_t> data){
    return av1_restored_frame(decode_av1_restoration_input(data));
}
Av1PrefilterFrame decode_av1_sgr_frame(std::span<const std::uint8_t> data){
    return av1_sgr_frame(decode_av1_restoration_input(data));
}
Av1PrefilterFrame decode_av1_wiener_frame(std::span<const std::uint8_t> data){
    return av1_wiener_frame(decode_av1_restoration_input(data));
}
Av1PrefilterFrame av1_upscale_cdef_frame(const Av1PrefilterFrame& frame){
    const auto& s=frame.sequence;const auto& f=frame.frame;
    if(frame.upscaled||!f.use_superres||!s.superres||f.superres_denom<9||f.superres_denom>16||
       !f.width||!f.height||f.width>65536||f.height>65536||f.upscaled_width>65536||
       f.upscaled_width<=f.width||f.width!=(f.upscaled_width*8+f.superres_denom/2)/f.superres_denom||
       (s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||
       frame.plane_count!=(s.mono?1u:3u))
        throw std::runtime_error("AV1 superres frame context");
    Av1PrefilterFrame dst;dst.sequence=s;dst.frame=f;dst.plane_count=frame.plane_count;dst.upscaled=true;
    std::uint64_t total=0;
    for(unsigned p=0;p<frame.plane_count;++p){
        const auto& a=frame.planes[p];auto& b=dst.planes[p];
        const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        if(a.width!=((f.width+sx)>>sx)||a.height!=((f.height+sy)>>sy)||
           a.stride<((8*((f.width+7)/8))>>sx)||a.padded_height<a.height||
           a.pixels.size()!=std::uint64_t(a.stride)*a.padded_height)
            throw std::runtime_error("AV1 superres frame plane");
        b.width=b.stride=(f.upscaled_width+sx)>>sx;b.height=b.padded_height=a.height;
        total+=std::uint64_t(b.width)*b.height;
    }
    if(total>128ull*1024*1024)throw std::runtime_error("AV1 superres frame budget");
    for(unsigned p=0;p<frame.plane_count;++p){
        const auto& a=frame.planes[p];auto& b=dst.planes[p];
        b.pixels.resize(std::size_t(b.width)*b.height);
        for(unsigned y=0;y<a.height;++y){
            // Phase geometry uses visible coded width, but edge taps
            // consume reconstructed MI samples, not stride allocation slack.
            const unsigned sx=p?s.sx:0,mi_width=(8*((f.width+7)/8))>>sx;
            const auto row=std::span<const std::uint16_t>(a.pixels).subspan(std::size_t(y)*a.stride,mi_width);
            auto out=b.pixels.begin()+std::size_t(y)*b.width;
            const auto scaled=av1_superres_padded_row(row,a.width,b.width,s.depth);
            std::copy(scaled.begin(),scaled.end(),out);
        }
    }
    return dst;
}
Av1NativeRaster av1_compact_raster(Av1PrefilterFrame frame,bool grain_pending){
    const auto& s=frame.sequence;const auto& f=frame.frame;
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||
       frame.plane_count!=(s.mono?1u:3u)||!f.width||!f.height||f.width>65536||f.height>65536||
       (frame.upscaled?(!f.use_superres||!s.superres||f.upscaled_width<=f.width||f.upscaled_width>65536):
           (f.use_superres||f.upscaled_width!=f.width))||f.frame_type||!f.show_frame||f.show_existing||
       (grain_pending&&!s.film_grain))
        throw std::runtime_error("AV1 native raster context");
    const unsigned visible_width=frame.upscaled?f.upscaled_width:f.width;
    std::uint64_t total=0;
    for(unsigned p=0;p<frame.plane_count;++p){
        const auto& a=frame.planes[p];const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        if(a.width!=((visible_width+sx)>>sx)||a.height!=((f.height+sy)>>sy)||
           a.stride<a.width||a.padded_height<a.height||
           a.pixels.size()!=std::uint64_t(a.stride)*a.padded_height)
            throw std::runtime_error("AV1 native raster plane");
        total+=a.pixels.size();
    }
    if(total>128ull*1024*1024)throw std::runtime_error("AV1 native raster budget");
    Av1NativeRaster dst;dst.sequence=s;dst.frame=f;dst.grain_pending=grain_pending;
    dst.plane_count=frame.plane_count;
    for(unsigned p=0;p<dst.plane_count;++p){
        auto& a=frame.planes[p];auto& z=dst.planes[p];
        z.width=a.width;z.height=a.height;
        for(unsigned y=0;y<a.height;++y){
            const auto first=a.pixels.begin()+std::size_t(y)*a.stride;
            if(plane_exceeds({&*first,a.width},(1u<<s.depth)-1))
                throw std::runtime_error("AV1 native raster sample");
            // Forward copy to an earlier location is safe, including
            // overlapping rows; skip self-copy when the stride is tight.
            if(a.stride!=a.width&&y)
                std::copy_n(first,a.width,a.pixels.begin()+std::size_t(y)*a.width);
        }
        a.pixels.resize(std::size_t(a.width)*a.height);
        z.samples=std::move(a.pixels);
    }
    return dst;
}
Av1NativeRaster decode_av1_video_frame(std::span<const std::uint8_t> data,Av1VideoFrame& frame){
    auto input=restoration_input(data,nullptr,&frame.grain,true,&frame,true);
    if(input.wiener.empty()&&input.sgr.empty())
        return av1_compact_raster(std::move(input.cdef),frame.grain.apply!=0);
    return av1_compact_raster(av1_restored_frame(input),frame.grain.apply!=0);
}
static Av1NativeRaster display_grain(Av1NativeRaster raster,const Av1GrainHeader& grain);
Av1NativeRaster present_av1_picture(const Av1Picture& picture){
    // Never alter the planar slot used by inter prediction or show_existing.
    if(!picture.grain.apply)return picture.raster;
    return display_grain(picture.raster,picture.grain);
}
Av1NativeRaster decode_av1_native_raster(std::span<const std::uint8_t> data,Av1RasterMode mode,bool* incomplete){
    if(mode!=Av1RasterMode::display&&mode!=Av1RasterMode::ungrained_reference)
        throw std::runtime_error("AV1 native raster mode");
    bool grain_pending=false;
    Av1GrainHeader grain;
    auto raster=[&]{
        auto input=restoration_input(data,&grain_pending,&grain,true,nullptr,true,incomplete);
        if(input.wiener.empty()&&input.sgr.empty())
            return av1_compact_raster(std::move(input.cdef),grain_pending);
        return av1_compact_raster(av1_restored_frame(input),grain_pending);
    }();
    if(!grain_pending||mode==Av1RasterMode::ungrained_reference)return raster;
    return display_grain(std::move(raster),grain);
}
static Av1NativeRaster display_grain(Av1NativeRaster raster,const Av1GrainHeader& grain){
    const auto& s=raster.sequence;
    const auto& g=grain;
    const unsigned width=raster.planes[0].width,height=raster.planes[0].height;
    Av1GrainTemplate ygrain;
    if(!g.y_values.empty())
        ygrain=av1_grain_template(s.depth,g.seed,g.scale_shift,g.lag,g.coeff_shift_minus6+6,0,0,0,g.ar_y);
    const auto yscale=av1_grain_scaling(s.depth,g.y_values,g.y_scaling);
    Av1GrainApply a;
    a.depth=s.depth;a.seed=g.seed;a.width=width;a.height=height;
    a.scaling_shift=g.scaling_minus8+8;a.overlap=g.overlap!=0;a.restricted=g.clip!=0;a.identity=s.matrix==0;
    // Chroma must read the immutable ungrained Y plane, never the display Y.
    for(unsigned p=1;p<raster.plane_count;++p){
        const auto& values=p==1?g.cb_values:g.cr_values;
        const auto& scales=p==1?g.cb_scaling:g.cr_scaling;
        if(values.empty()&&!g.chroma_from_luma)continue;
        a.plane=p;a.sx=s.sx;a.sy=s.sy;a.from_luma=g.chroma_from_luma!=0;
        a.chroma_mult=int(p==1?g.cb_mult:g.cr_mult)-128;
        a.luma_mult=int(p==1?g.cb_luma_mult:g.cr_luma_mult)-128;
        a.offset=int(p==1?g.cb_offset:g.cr_offset)-256;
        const auto t=av1_grain_template(s.depth,g.seed,g.scale_shift,g.lag,g.coeff_shift_minus6+6,
            p,s.sx,s.sy,p==1?g.ar_cb:g.ar_cr,g.y_values.empty()?nullptr:&ygrain);
        const auto scale=a.from_luma?yscale:av1_grain_scaling(s.depth,values,scales);
        auto& plane=raster.planes[p];
        plane.samples=av1_apply_grain_plane(a,plane.samples,raster.planes[0].samples,t,scale);
    }
    if(!g.y_values.empty()){
        a.plane=0;a.sx=0;a.sy=0;a.from_luma=false;a.chroma_mult=0;a.luma_mult=0;a.offset=0;
        auto& plane=raster.planes[0];
        plane.samples=av1_apply_grain_plane(a,plane.samples,{},ygrain,yscale);
    }
    raster.grain_pending=false;
    return raster;
}
}
