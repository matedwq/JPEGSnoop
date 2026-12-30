#include "avif_direct.hpp"
#include "av1_color.hpp"
#include "av1_grain_header.hpp"
#include "flat_raster.hpp"
#include <algorithm>
#include <set>
namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
[[noreturn]] void bad(const char* text){throw std::runtime_error(text);}
[[noreturn]] void unsupported(const char* text){throw AvifUnsupported(text);}
bool deferred_property(FourCC type){
    switch(type){
    case fourcc('a','u','x','C'):
    case fourcc('c','l','l','i'):case fourcc('m','d','c','v'):
    case fourcc('c','c','l','v'):case fourcc('a','m','v','e'):
    case fourcc('r','e','v','e'):case fourcc('n','d','w','t'):
        return true;
    default:return false;
    }
}
void validate_direct_scope(Bytes bytes,const AvifPrimary& primary){
    // The inspection/extraction parser intentionally retains a wider scope.
    // Revisit the bounded graph here, since it does not expose dependencies
    // and unrecognized nonessential properties through AvifPrimary.
    const auto file=parse_bmff(bytes);
    for(const auto& box:file.meta_children)
        if(box.type==fourcc('g','r','p','l'))unsupported("AVIF presentation groups deferred");
    const auto graph=parse_heif_properties(bytes);
    for(const auto& ref:graph.references){
        const bool target=std::find(ref.to.begin(),ref.to.end(),primary.id)!=ref.to.end();
        if(ref.from!=primary.id&&!target)continue;
        const auto* source=graph.items.find(ref.from);
        // Metadata describes the primary without replacing/compositing pixels.
        // Unknown references, including thumbnails in this stage, are deferred.
        if(ref.type==fourcc('c','d','s','c')&&ref.from!=primary.id&&target&&source&&
           (source->type==fourcc('E','x','i','f')||source->type==fourcc('m','i','m','e')))
            continue;
        unsupported("AVIF direct item dependency deferred");
    }
    for(const auto& association:graph.associations){
        if(association.item_id!=primary.id||!association.property_index)continue;
        const auto& box=graph.properties.at(association.property_index-1);
        if(deferred_property(box.type))
            unsupported("AVIF auxiliary/HDR presentation property deferred");
    }
    for(const auto& value:primary.transforms){
        if(const auto* aspect=std::get_if<HeifAspect>(&value)){
            if(!aspect->horizontal||aspect->horizontal!=aspect->vertical)
                unsupported("AVIF nonsquare pixel aspect deferred");
        }else unsupported("AVIF geometric transform deferred");
    }
}
void validate_item_scope(const AvifPrimary& primary){
    if(primary.config.delay_present)unsupported("AVIF config presentation delay deferred");
    for(const auto& obu:primary.config.obus){
        if(obu.temporal_id||obu.spatial_id||(obu.type!=1&&obu.type!=15))
            unsupported("AVIF config OBU semantics deferred");
    }
    for(const auto& obu:primary.obus){
        switch(obu.type){
        case 1:case 3:case 4:case 6:case 15:break;
        case 2:
            if(obu.payload_size)bad("AVIF temporal delimiter payload");
            break;
        default:unsupported("AVIF item metadata/reserved OBU deferred");
        }
    }
}
}
AvifDisplayColor resolve_avif_direct_color(const AvifPrimary& primary,const Av1Sequence& sequence){
    if(sequence.full_range>1||sequence.mono>1||sequence.sx>1||sequence.sy>sequence.sx)
        bad("AVIF display color context");
    AvifDisplayColor out{sequence.primaries,sequence.transfer,sequence.matrix,sequence.full_range};
    const HeifColor* nclx=nullptr;
    std::set<FourCC> seen;
    for(const auto& color:primary.colors){
        if(!seen.insert(color.type).second)bad("AVIF duplicate direct color declaration");
        if(color.type!=fourcc('n','c','l','x'))unsupported("AVIF ICC/unknown color management deferred");
        nclx=&color;
    }
    if(nclx){
        if(nclx->primaries>255||nclx->transfer>255||nclx->matrix>255)
            unsupported("AVIF extended color identifiers deferred");
        if(out.full_range!=unsigned(nclx->full_range))
            unsupported("AVIF conflicting nclx/sequence range");
        // Conservative decoder policy: complete unspecified values, preserve
        // an explicit value if the other side says unspecified, reject real
        // conflicts. Do not label every disagreement universally malformed.
        const auto merge=[](unsigned a,unsigned b){
            if(a!=2&&b!=2&&a!=b)unsupported("AVIF conflicting nclx/sequence color");
            return b==2?a:b;
        };
        out.primaries=merge(out.primaries,nclx->primaries);
        out.transfer=merge(out.transfer,nclx->transfer);
        out.matrix=merge(out.matrix,nclx->matrix);
    }
    if(out.primaries>255||out.transfer>255||out.matrix>255)
        unsupported("AVIF extended sequence color identifiers deferred");
    switch(out.transfer){
    case 1:case 2:case 4:case 5:case 6:case 7:case 13:case 14:case 15:break;
    default:unsupported("AVIF HDR/unsupported transfer deferred");
    }
    switch(out.matrix){
    case 0:case 1:case 2:case 4:case 5:case 6:case 7:case 9:break;
    default:unsupported("AVIF color matrix deferred");
    }
    if(out.matrix==0&&!sequence.mono&&(sequence.sx||sequence.sy))
        unsupported("AVIF identity color with subsampling deferred");
    return out;
}

// A still AV1 tile starts with the same independent entropy state as every
// other tile. With all cross-tile filters off, a local origin and the same
// clipped right/bottom geometry also preserve prediction availability.
namespace {
struct MonoTiles final:GrayRows {
    struct Tile{unsigned x,y,w,h;std::shared_ptr<std::vector<std::uint8_t>> samples;};
    unsigned width{};
    std::vector<Tile> tiles;
    void read(std::uint64_t pos,std::span<std::uint8_t> dst)const override{
        while(!dst.empty()){
            const unsigned x=unsigned(pos%width),y=unsigned(pos/width);
            const auto n=std::min<std::size_t>(dst.size(),width-x);
            std::size_t written=0;
            for(const auto& t:tiles){
                if(y<t.y||y-t.y>=t.h||x>=t.x+t.w||x+n<=t.x)continue;
                const auto a=std::max(x,t.x),end=std::min(x+unsigned(n),t.x+t.w);
                const auto at=std::size_t(y-t.y)*t.w+(a-t.x);
                std::copy_n(t.samples->data()+at,end-a,dst.data()+(a-x));
                written+=end-a;
            }
            if(written!=n)bad("AVIF tile coverage");
            dst=dst.subspan(n);pos+=n;
        }
    }
};
}
FlatRaster avif_tiled_mono(Bytes bytes,std::uint64_t& work,std::uint64_t limit,
                           std::uint64_t tileLimit,void (*poll)(const void*),const void* context){
    const auto a=parse_avif_large_primary(bytes);
    validate_direct_scope(bytes,a);
    validate_item_scope(a);
    auto [s,f]=inspect_avif_direct_headers(a);
    const auto color=resolve_avif_direct_color(a,s);
    if(!s.mono||s.depth!=8||!s.still_picture||f.intrabc||f.use_superres||
       !color.full_range||(color.transfer!=13&&color.transfer!=2)||
       !a.transforms.empty()||!s.reduced)
        unsupported("AVIF tiled monochrome scope");
    const auto data=Bytes(a.data);
    auto frame=std::find_if(a.obus.begin(),a.obus.end(),[](const auto& obu){return obu.type==3||obu.type==6;});
    if(frame==a.obus.end())bad("AVIF tiled frame");
    const auto payload=data.subspan(frame->payload_offset,frame->payload_size);
    const auto layout=parse_av1_tile_layout(payload,s,f);
    const auto q=parse_av1_quantization(payload,s,f,layout);
    const auto filter=parse_av1_filter_header(payload,s,f,q);
    const auto grain=parse_av1_grain_header(payload,s,f,filter,frame->type);
    if(grain.apply||filter.levels[0]||filter.levels[1]||filter.restoration_type[0]||
       q.delta_lf_present||q.segmentation||
       std::ranges::any_of(filter.cdef_y_primary,[](auto x){return x!=0;})||
       std::ranges::any_of(filter.cdef_y_secondary,[](auto x){return x!=0;}))
        unsupported("AVIF tiled frame needs global filtering");
    const auto groups=collect_av1_tile_groups(data,layout,grain.header_bytes);
    auto rows=std::make_shared<MonoTiles>();rows->width=f.width;
    std::vector<Bytes> packets;
    bool uniform=true;
    int value=-1;
    for(auto& group:groups)for(auto& v:group.tiles){
        if(poll)poll(context);
        if(rows->tiles.size()>=128)unsupported("AVIF tiled count");
        const unsigned x=v.mi_x0*4,y=v.mi_y0*4;
        if(x>=f.width||y>=f.height)bad("AVIF tile origin");
        auto local=f;
        local.mi_cols=v.mi_x1-v.mi_x0;local.mi_rows=v.mi_y1-v.mi_y0;
        const auto w=std::min(local.mi_cols*4,f.width-x),h=std::min(local.mi_rows*4,f.height-y);
        local.width=local.upscaled_width=local.render_width=w;
        local.height=local.render_height=h;
        const auto packet=data.subspan(v.offset,v.size);
        std::shared_ptr<std::vector<std::uint8_t>> pixels;
        for(std::size_t i=0;i<packets.size();++i){
            const auto& other=rows->tiles[i];
            if(other.w==w&&other.h==h&&std::ranges::equal(packet,packets[i])){
                pixels=other.samples;break;
            }
        }
        if(!pixels){
            const auto count=std::uint64_t(w)*h;
            if(!count||count>tileLimit||work>limit||count>limit-work)unsupported("AVIF tile work budget");
            work+=count;
            Av1RangeDecoder decoder(packet,!local.disable_cdf);
            Av1TileResidualReader reader(decoder,s,local,q,filter,0,local.mi_rows,0,local.mi_cols);
            Av1TileReconstruction tile(s,local,q,0,local.mi_rows,0,local.mi_cols);
            while(reader.next([&](const Av1LeafPrefix& leaf,const Av1ResidualUnit& unit){
                tile.write(leaf,unit);
            },{})){if(poll)poll(context);}
            tile.finish();decoder.finish();
            auto p=tile.plane(0);
            pixels=std::make_shared<std::vector<std::uint8_t>>(std::size_t(count));
            if(value<0)value=p.pixels[0];
            for(unsigned j=0;j<h;++j){
                const auto src=p.pixels.data()+j*p.stride;
                auto dst=pixels->data()+j*w;
                for(unsigned i=0;i<w;++i)dst[i]=std::uint8_t(src[i]);
                if(uniform&&!std::all_of(dst,dst+w,[&](auto c){return c==value;}))uniform=false;
            }
        }
        packets.push_back(packet);
        rows->tiles.push_back({x,y,w,h,std::move(pixels)});
    }
    if(rows->tiles.empty())bad("AVIF missing tiles");
    if(uniform){rows->solid=value;rows->tiles.clear();}
    FlatRaster out{};
    out.width=f.width;out.height=f.height;out.stride=f.width;out.step=1;
    out.gray=std::move(rows);
    return out;
}


Image decode_avif_direct_primary(Bytes bytes){
    const auto primary=parse_avif_primary(bytes);
    validate_direct_scope(bytes,primary);
    const auto headers=inspect_avif_item(primary);
    const auto color=resolve_avif_direct_color(primary,headers.sequence);
    auto raster=decode_avif_item_raster(primary);
    raster.sequence.primaries=color.primaries;
    raster.sequence.transfer=color.transfer;
    raster.sequence.matrix=color.matrix;
    raster.sequence.full_range=color.full_range;
    return av1_to_bgra(raster);
}
AvifDirectHeaders inspect_avif_item(const AvifPrimary& primary){
    validate_item_scope(primary);
    return inspect_avif_direct_headers(primary);
}
Av1NativeRaster decode_avif_item_raster(const AvifPrimary& primary,bool* incomplete){
    (void)inspect_avif_item(primary);
    try{
        // Reconstruction, all in-loop filters, superres and film grain use
        // bitstream semantics. Container display metadata must not affect
        // grain's identity-matrix path or any earlier AV1 operation.
        auto raster=decode_av1_native_raster(primary.data,Av1RasterMode::display,incomplete);
        validate_avif_direct_headers(primary,raster.sequence,raster.frame);
        if(raster.grain_pending||raster.planes[0].width!=primary.width||raster.planes[0].height!=primary.height)
            bad("AVIF native visible raster disagreement");
        return raster;
    }catch(const Av1SequenceUnsupported& error){throw AvifUnsupported(error.what());}
     catch(const Av1FrameUnsupported& error){throw AvifUnsupported(error.what());}
}
}
