#include "avif_raster.hpp"
#include "flat_raster.hpp"
#include "av1_inter.hpp"
#include "avif_transform.hpp"
#include "av1_color.hpp"
#include "heif_icc.hpp"
#include "heif_parallel.hpp"
#include <algorithm>
#include <map>
#include <set>
#include <string_view>
#include <utility>

namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
constexpr std::uint64_t byte_budget=256ULL*1024*1024;
constexpr std::uint64_t metadata_budget=16ULL*1024*1024;
constexpr auto av01=fourcc('a','v','0','1'),grid_type=fourcc('g','r','i','d');
constexpr auto dimg=fourcc('d','i','m','g'),auxl=fourcc('a','u','x','l'),prem=fourcc('p','r','e','m');
constexpr std::string_view alpha_type="urn:mpeg:mpegB:cicp:systems:auxiliary:alpha";
[[noreturn]] void bad(const char* s){throw std::runtime_error(s);}
[[noreturn]] void unsupported(const char* s){throw AvifUnsupported(s);}
void charge(std::uint64_t& used,std::uint64_t amount,std::uint64_t limit,const char* message){
    if(used>limit||amount>limit-used)unsupported(message);
    used+=amount;
}
struct LargeRaster final:AvifUnsupported{using AvifUnsupported::AvifUnsupported;};
std::uint64_t rgba_bytes(unsigned width,unsigned height){
    if(!width||!height)bad("AVIF empty image geometry");
    if(width>65536||height>65536||std::uint64_t(width)*height>byte_budget/4)
        throw LargeRaster("AVIF image raster budget");
    return std::uint64_t(width)*height*4;
}
void format_context(const Av1Sequence& s){
    if((s.depth!=8&&s.depth!=10&&s.depth!=12)||s.mono>1||s.sx>1||s.sy>s.sx||
       s.chroma_position>2||s.full_range>1)bad("AVIF plane format context");
}
std::uint64_t plane_bytes(unsigned width,unsigned height,const Av1Sequence& s){
    format_context(s);(void)rgba_bytes(width,height);
    const auto luma=std::uint64_t(width)*height;
    const auto chroma=std::uint64_t((width+s.sx)>>s.sx)*((height+s.sy)>>s.sy);
    return 2*(luma+(s.mono?0:2*chroma));
}
void set_color(Av1Sequence& s,const AvifDisplayColor& color){
    s.primaries=color.primaries;s.transfer=color.transfer;s.matrix=color.matrix;s.full_range=color.full_range;
}
bool same_format(const Av1Sequence& a,const Av1Sequence& b){
    return a.depth==b.depth&&a.mono==b.mono&&a.sx==b.sx&&a.sy==b.sy&&
           a.chroma_position==b.chroma_position&&a.primaries==b.primaries&&
           a.transfer==b.transfer&&a.matrix==b.matrix&&a.full_range==b.full_range;
}
void plane_context(const Av1NativeRaster& raster,unsigned width,unsigned height){
    const auto& s=raster.sequence;format_context(s);
    if(raster.grain_pending||raster.plane_count!=(s.mono?1u:3u))bad("AVIF incomplete native planes");
    const unsigned maximum=(1u<<s.depth)-1;
    for(unsigned channel=0;channel<3;++channel){
        const auto& p=raster.planes[channel];
        if(channel>=raster.plane_count){
            if(p.width||p.height||!p.samples.empty())bad("AVIF excess native plane");
            continue;
        }
        const auto sx=channel?s.sx:0,sy=channel?s.sy:0;
        if(p.width!=((width+sx)>>sx)||p.height!=((height+sy)>>sy)||
           p.samples.size()!=std::size_t(p.width)*p.height||
           std::any_of(p.samples.begin(),p.samples.end(),[&](auto sample){return sample>maximum;}))
            bad("AVIF native plane geometry/range");
    }
}
void grid_geometry(const HeifGrid& g,unsigned tile_width,unsigned tile_height,const Av1Sequence& s){
    (void)rgba_bytes(g.width,g.height);
    if(!g.rows||!g.columns||g.rows>256||g.columns>256||!tile_width||!tile_height)
        bad("AVIF grid geometry");
    const auto count=std::uint64_t(g.rows)*g.columns;
    if(count>4096)unsupported("AVIF grid tile count budget");
    if(g.width>30000||g.height>30000)unsupported("AVIF grid axis budget");
    if(std::uint64_t(tile_width)*(g.columns-1)>=g.width||std::uint64_t(tile_width)*g.columns<g.width||
       std::uint64_t(tile_height)*(g.rows-1)>=g.height||std::uint64_t(tile_height)*g.rows<g.height)
        bad("AVIF grid edge coverage");
    const auto tile_bytes=plane_bytes(tile_width,tile_height,s);
    if(tile_bytes>byte_budget/count||plane_bytes(g.width,g.height,s)>byte_budget)
        unsupported("AVIF grid plane work budget");
    if(!s.mono&&((g.columns>1&&s.sx&&(tile_width&1))||(g.rows>1&&s.sy&&(tile_height&1))))
        unsupported("AVIF grid interior chroma alignment");
}
bool targets(const HeifReference& ref,std::uint32_t id){
    return std::find(ref.to.begin(),ref.to.end(),id)!=ref.to.end();
}
bool deferred_property(FourCC type){
    switch(type){
    case fourcc('a','1','o','p'):case fourcc('l','s','e','l'):case fourcc('a','1','l','x'):
    case fourcc('c','l','l','i'):case fourcc('m','d','c','v'):case fourcc('c','c','l','v'):
    case fourcc('a','m','v','e'):case fourcc('r','e','v','e'):case fourcc('n','d','w','t'):
    case fourcc('r','l','o','c'):case fourcc('h','v','c','C'):case fourcc('u','n','c','C'):
        return true;
    default:return false;
    }
}
struct Properties {
    std::uint32_t width{},height{};
    std::vector<std::uint8_t> depths;
    std::vector<HeifColor> colors;
    std::vector<HeifValue> transforms;
    std::optional<HeifAux> auxiliary;
    bool preview{};
};
struct Context {
    Bytes bytes;
    BmffFile file;
    HeifProperties graph;
    std::uint64_t metadata_work{},coded_work{},plane_work{};
    bool display{};
    void metadata(){
        charge(metadata_work,std::uint64_t(graph.associations.size())+file.top.size()+file.meta_children.size()+1,
               metadata_budget,"AVIF graph metadata work budget");
    }
};
Properties select_properties(Context& c,std::uint32_t id,bool opacity,bool grid){
    c.metadata();Properties out;
    const auto* item=c.graph.items.find(id);
    if(!item||!item->located)bad("AVIF selected item missing/location");
    if(item->type!=(grid?grid_type:av01))unsupported("AVIF selected image item type");
    bool spatial=false,pixi=false,config=false;
    std::set<std::uint16_t> seen;
    std::set<FourCC> colors,transforms;
    for(const auto& association:c.graph.associations){
        if(association.item_id!=id)continue;
        if(!association.property_index){if(association.essential)bad("AVIF essential zero property");continue;}
        if(association.property_index>c.graph.properties.size()||!seen.insert(association.property_index).second)
            bad("AVIF selected property index/duplicate");
        const auto& box=c.graph.properties[association.property_index-1];
        if(box.type==fourcc('a','v','1','C')){
            if(config||grid)bad("AVIF invalid selected av1C");
            config=true;continue;
        }
        if(c.display&&box.type==fourcc('c','l','l','i')&&box.payload_size==4)continue;
        // Mastering-display metadata does not alter sample layout. The SDR
        // path uses the encoded color description, including PQ or HLG.
        if(c.display&&box.type==fourcc('m','d','c','v')&&box.payload_size==24)continue;
        if(c.display&&!grid&&box.type==fourcc('a','1','o','p')&&box.payload_size==1&&
           c.bytes[box.payload_offset]<=31){out.preview=true;continue;}
        if(c.display&&!grid&&(box.type==fourcc('l','s','e','l')||box.type==fourcc('a','1','l','x'))){
            auto payload=c.bytes.subspan(box.payload_offset,box.payload_size);
            if(box.type==fourcc('l','s','e','l')){
                // 0xffff selects all spatial layers.
                if(payload.size()!=2||((payload[0]||payload[1]>3)&&!(payload[0]==255&&payload[1]==255)))unsupported("AVIF layer selector");
            }else if(!((payload.size()==7&&!payload[0])||(payload.size()==13&&payload[0]==1)))unsupported("AVIF layer index");
            out.preview=true;continue;
        }
        if(deferred_property(box.type))unsupported("AVIF selected presentation/layer property deferred");
        if(box.type==fourcc('i','s','p','e')||box.type==fourcc('p','i','x','i')||box.type==fourcc('c','o','l','r')||
           box.type==fourcc('a','u','x','C')||box.type==fourcc('p','a','s','p')||box.type==fourcc('c','l','a','p')||
           box.type==fourcc('i','r','o','t')||box.type==fourcc('i','m','i','r')){
            auto value=parse_heif_property(c.bytes,box);
            if(const auto* p=std::get_if<HeifSpatial>(&value)){
                if(spatial)bad("AVIF duplicate selected ispe");
                spatial=true;out.width=p->width;out.height=p->height;
            }else if(const auto* p=std::get_if<HeifPixelInfo>(&value)){
                if(pixi)bad("AVIF duplicate selected pixi");
                pixi=true;out.depths=p->depths;
            }else if(const auto* p=std::get_if<HeifColor>(&value)){
                if(!colors.insert(p->type).second)bad("AVIF duplicate selected color type");
                out.colors.push_back(*p);
            }else if(const auto* p=std::get_if<HeifAux>(&value)){
                if(out.auxiliary)bad("AVIF duplicate selected auxC");
                if(!opacity)unsupported("AVIF auxiliary selected as color image");
                if(p->type!=alpha_type||p->subtype.size)unsupported("AVIF auxiliary type/subtype deferred");
                out.auxiliary=*p;
            }else{
                if(!transforms.insert(box.type).second)bad("AVIF duplicate selected transform");
                out.transforms.push_back(std::move(value));
            }
        }else if(association.essential)unsupported("AVIF unknown selected essential property");
    }
    if(!spatial||(!grid&&!config))bad("AVIF selected ispe/av1C required");
    (void)rgba_bytes(out.width,out.height);
    return out;
}
bool geometric(const Properties& props){
    return std::any_of(props.transforms.begin(),props.transforms.end(),[](const auto& value){
        return !std::holds_alternative<HeifAspect>(value);
    });
}
void check_pixi(const Properties& props,const Av1Sequence& sequence){
    if(!props.depths.empty()&&(props.depths.size()!=(sequence.mono?1u:3u)||
       !std::all_of(props.depths.begin(),props.depths.end(),[&](auto depth){return depth==sequence.depth;})))
        bad("AVIF derived pixi format disagreement");
}
HeifSpatial primary_transform_geometry(const Properties& props,bool display){
    unsigned previous=0;
    for(const auto& value:props.transforms){
        const unsigned order=std::holds_alternative<HeifAperture>(value)?1u:
                             std::holds_alternative<HeifRotation>(value)?2u:
                             std::holds_alternative<HeifMirror>(value)?3u:0u;
        if(order&&order<previous)unsupported("AVIF noncanonical transform order");
        if(order)previous=order;
    }
    const auto output=validate_avif_transforms(props.width,props.height,props.transforms);
    for(const auto& value:props.transforms)if(const auto* aperture=std::get_if<HeifAperture>(&value)){
        // AVIF 1.2 requires a top-left crop unless an uncropped non-hidden
        // secondary image is available. The secondary exception is deferred.
        // Pure transform validation above proved nonzero integral denominators
        // and in-bounds extents before this arithmetic.
        const auto width=aperture->width_n/aperture->width_d;
        const auto height=aperture->height_n/aperture->height_d;
        const auto x=std::int64_t(props.width-width)*aperture->horizontal_d+2*std::int64_t(aperture->horizontal_n);
        const auto y=std::int64_t(props.height-height)*aperture->vertical_d+2*std::int64_t(aperture->vertical_n);
        if(!display&&(x||y))unsupported("AVIF nonzero clap origin secondary exception deferred");
    }
    return output;
}
HeifGrid read_grid(Context& c,const HeifItem& item){
    if(item.total_size!=8&&item.total_size!=12)bad("AVIF grid payload size");
    std::vector<std::uint8_t> payload;payload.reserve(item.total_size);
    for(const auto& extent:item.extents){
        if(extent.offset>c.bytes.size()||extent.size>c.bytes.size()-extent.offset||
           extent.size>item.total_size-payload.size())bad("AVIF grid extent bounds");
        if(item.method==0){
            const bool inside=std::any_of(c.file.top.begin(),c.file.top.end(),[&](const auto& box){
                return box.type==fourcc('m','d','a','t')&&extent.offset>=box.payload_offset&&
                       extent.offset-box.payload_offset<=box.payload_size&&
                       extent.size<=box.payload_size-(extent.offset-box.payload_offset);
            });
            if(!inside)unsupported("AVIF grid extent outside mdat");
        }else if(item.method!=1)unsupported("AVIF grid extent construction deferred");
        const auto part=c.bytes.subspan(extent.offset,extent.size);payload.insert(payload.end(),part.begin(),part.end());
    }
    if(payload.size()!=item.total_size)bad("AVIF grid extent total");
    if(payload.size()>=4&&std::uint64_t(unsigned(payload[2])+1)*(unsigned(payload[3])+1)>4096)
        unsupported("AVIF grid tile count budget");
    return parse_heif_grid(payload);
}
struct CodedItem {
    AvifPrimary item;
    AvifDirectHeaders headers;
    AvifDisplayColor color;
};
struct Layer {
    std::uint32_t id{};
    bool opacity{},grid{},lumaAlpha{};
    unsigned scale{1};
    Properties props;
    HeifGrid layout;
    std::vector<std::uint32_t> tiles;
    std::map<std::uint32_t,CodedItem> coded;
    Av1Sequence format;
    AvifDisplayColor color;
};
// Some legacy AVIF muxers declare a maximum level and omit the
// horizontal subsampling flag on profile 2 4:2:2. Check the actual header
// before accepting either case. All frame and pixel size checks still apply.
void reconcile(AvifPrimary& p,Layer& layer){
    for(const auto& o:p.obus)if(o.type==1){
        auto s=parse_av1_sequence(Bytes(p.data).subspan(o.payload_offset,o.payload_size));
        auto& c=p.config;
        if(c.level>s.level&&c.level<=23)c.level=std::uint8_t(s.level);
        // Some still encoders declare a monochrome alpha auxiliary but
        // actually code it in a complete 4:2:0 frame. Decode all planes
        // with their true syntax and budgets. Only Y describes opacity.
        if(layer.opacity&&!layer.grid&&!p.base_preview&&s.still_picture&&
           c.monochrome&&!s.mono&&s.profile==0&&s.sx&&s.sy&&
           (p.pixel_depths.empty()||p.pixel_depths.size()==1)){
            layer.lumaAlpha=true;
            c.monochrome=false;
            if(!p.pixel_depths.empty())p.pixel_depths.resize(3,c.depth);
        }
        if(s.profile==2&&s.sx&&!s.sy&&!c.subsampling_y)c.subsampling_x=true;
        break;
    }
}
AvifDisplayColor resolve(const AvifPrimary& p,const Av1Sequence& s,bool display){
    if(!display)return resolve_avif_direct_color(p,s);
    AvifDisplayColor out{s.primaries,s.transfer,s.matrix,s.full_range};
    for(const auto& color:p.colors){
        if(color.type==fourcc('p','r','o','f')||color.type==fourcc('r','I','C','C'))continue;
        if(color.type!=fourcc('n','c','l','x'))unsupported("AVIF unknown color type");
        if(color.primaries!=2)out.primaries=color.primaries;
        if(color.transfer!=2)out.transfer=color.transfer;
        if(color.matrix!=2)out.matrix=color.matrix;
        out.full_range=color.full_range;
    }
    if(out.primaries>255||out.transfer>255||out.matrix>255)unsupported("AVIF color identifiers");
    return out;
}
Layer select_layer(Context& c,std::uint32_t id,bool opacity){
    const auto* item=c.graph.items.find(id);
    if(!item||!item->located)bad("AVIF layer missing/location");
    if(item->type!=av01&&item->type!=grid_type)unsupported("AVIF derived item type deferred");
    Layer layer;layer.id=id;layer.opacity=opacity;layer.grid=item->type==grid_type;
    layer.props=select_properties(c,id,opacity,layer.grid);
    if(opacity&&!layer.props.auxiliary)bad("AVIF alpha layer missing auxC");
    if(opacity&&!c.display&&geometric(layer.props))unsupported("AVIF alpha-local transforms deferred");
    if(opacity)(void)validate_avif_transforms(layer.props.width,layer.props.height,layer.props.transforms);
    if(layer.grid){
        layer.layout=read_grid(c,*item);
        if(layer.props.width!=layer.layout.width||layer.props.height!=layer.layout.height)
            bad("AVIF grid ispe disagreement");
        const HeifReference* relation=nullptr;
        for(const auto& ref:c.graph.references)if(ref.type==dimg&&ref.from==id){
            if(relation)bad("AVIF duplicate grid dimg");
            relation=&ref;
        }
        if(!relation||relation->to.size()!=std::size_t(layer.layout.rows)*layer.layout.columns)
            bad("AVIF grid dimg count");
        layer.tiles=relation->to;
    }else layer.tiles={id};
    unsigned width=0,height=0,divisor=0;
    for(const auto tile:layer.tiles){
        if(layer.grid&&tile==id)bad("AVIF grid self cycle");
        const auto* coded_item=c.graph.items.find(tile);
        if(!coded_item||!coded_item->located)bad("AVIF grid tile missing/location");
        if(coded_item->type!=av01)unsupported("AVIF nested/non-av01 grid tile deferred");
        if(!layer.coded.contains(tile)){
            auto props=layer.grid?select_properties(c,tile,opacity,false):layer.props;
            if(layer.grid&&geometric(props))unsupported("AVIF grid tile-local transforms deferred");
            if(layer.grid)(void)validate_avif_transforms(props.width,props.height,props.transforms);
            c.metadata();
            CodedItem coded;coded.item=parse_avif_item(c.bytes,c.graph,tile,opacity,props.preview);
            if(c.display)reconcile(coded.item,layer);
            if(props.preview&&!coded.item.base_preview){
                if(!layer.grid)layer.props.preview=false;
            }else if(props.preview){
                const auto& stream=coded.item;
                const auto body=Bytes(stream.data);
                std::optional<Av1Sequence> sequence;
                for(auto& o:stream.obus){
                    auto payload=body.subspan(o.payload_offset,o.payload_size);
                    if(o.type==1)sequence=parse_av1_sequence(payload);
                    if((o.type!=6&&o.type!=3)||!sequence)continue;
                    const auto frame=parse_av1_frame_prefix(payload,*sequence);
                    const unsigned factor=props.width/frame.upscaled_width;
                    if(frame.upscaled_width*factor!=props.width||frame.height*factor!=props.height||
                       !factor||factor>8||(divisor&&divisor!=factor))unsupported("AVIF base scale");
                    divisor=factor;
                    coded.item.width=frame.upscaled_width;coded.item.height=frame.height;
                }
                if(!divisor)unsupported("AVIF missing base frame");
                layer.props.preview=true;
            }
            coded.headers=inspect_avif_item(coded.item);
            auto format=coded.headers.sequence;
            if(opacity){
                if((!format.mono&&!layer.lumaAlpha)||(!format.full_range&&!c.display))bad("AVIF alpha requires monochrome full-range AV1");
                // AVIF 4.1: alpha colr is ignored, regardless of its CICP or
                // ICC type. Decode/grain still use the original AV1 context.
                coded.color={2,2,2,format.full_range};
            }else{
                coded.color=resolve(coded.item,format,c.display);
                if(layer.grid&&!layer.props.colors.empty()){
                    set_color(format,coded.color);
                    AvifPrimary parent;parent.colors=layer.props.colors;
                    coded.color=resolve(parent,format,c.display);
                }
            }
            set_color(format,coded.color);
            if(layer.coded.empty()){
                width=coded.item.width;height=coded.item.height;
                layer.format=format;layer.color=coded.color;
            }else{
                if(width!=coded.item.width||height!=coded.item.height)bad("AVIF unequal grid tile geometry");
                if(!same_format(format,layer.format)||format.profile!=layer.format.profile)
                    unsupported("AVIF mixed grid tile format/color");
            }
            layer.coded.emplace(tile,std::move(coded));
        }
        const auto& coded=layer.coded.at(tile);
        charge(c.coded_work,coded.item.data.size()+coded.item.enhancement.size(),byte_budget,"AVIF aggregate coded decode work budget");
        charge(c.plane_work,plane_bytes(coded.item.width,coded.item.height,coded.headers.sequence),byte_budget,
               "AVIF aggregate native plane work budget");
    }
    auto pixelFormat=layer.format;
    if(layer.lumaAlpha)pixelFormat.mono=1;
    check_pixi(layer.props,pixelFormat);
    // A quarter turn or a reflection has identical semantics at all
    // spatial resolutions. Aperture coordinates require rescaling.
    const bool aperture=std::ranges::any_of(layer.props.transforms,[](const auto& t){
        return std::holds_alternative<HeifAperture>(t);
    });
    if(!layer.grid&&divisor>1){
        if(aperture)unsupported("AVIF layered aperture");
        layer.scale=divisor;
        layer.props.width/=divisor;layer.props.height/=divisor;
    }
    if(layer.grid){
        if(divisor>1){
            if(layer.layout.width%divisor||layer.layout.height%divisor||aperture)
                unsupported("AVIF fractional layered grid");
            layer.scale=divisor;
            layer.layout.width=layer.props.width/=divisor;
            layer.layout.height=layer.props.height/=divisor;
        }
        grid_geometry(layer.layout,width,height,layer.format);
        // MIAF grid inputs are at least 64x64. The supported subsampled
        // container subset also requires complete chroma sample geometry on
        // both tile and output edges (420: both axes; 422: horizontal).
        if(width<64||height<64)unsupported("AVIF grid tile minimum dimensions");
        if(!layer.format.mono&&((layer.format.sx&&((width|layer.layout.width)&1))||
           (layer.format.sy&&((height|layer.layout.height)&1))))
            unsupported("AVIF grid chroma-aligned output/tile dimensions");
    }
    return layer;
}
std::uint32_t alpha_id(const HeifProperties& graph,std::uint32_t master){
    std::uint32_t alpha=0;
    for(const auto& ref:graph.references)if(ref.type==auxl){
        if(ref.from==master)bad("AVIF primary outgoing auxiliary relation");
        if(!targets(ref,master))continue;
        if(ref.to.size()!=1){
            std::set<std::uint32_t> distinct;
            for(auto target:ref.to)if(!distinct.insert(target).second||target==ref.from||!graph.items.find(target))
                unsupported("AVIF invalid shared auxiliary target");
        }
        if(alpha)bad("AVIF duplicate alpha relation");
        if(ref.from==master)bad("AVIF alpha self cycle");
        alpha=ref.from;
    }
    return alpha;
}
bool validate_relations(const Context& c,const Layer& color,const std::optional<Layer>& alpha,
                        std::uint32_t thumbnail_master=0){
    bool associated=false;
    std::set<std::uint32_t> selected{color.id};
    for(const auto& [id,item]:color.coded){(void)item;selected.insert(id);}
    if(alpha){
        if(selected.contains(alpha->id))bad("AVIF alpha/color graph cycle");
        selected.insert(alpha->id);
        for(const auto& [id,item]:alpha->coded){
            (void)item;
            if(id!=alpha->id&&!selected.insert(id).second)bad("AVIF alpha/color shared coded dependency");
            if(color.coded.contains(id)||id==color.id)bad("AVIF alpha/color shared coded dependency");
        }
    }
    for(const auto& ref:c.graph.references){
        bool touches=selected.contains(ref.from);
        if(!touches)for(const auto target:ref.to)if(selected.contains(target)){touches=true;break;}
        if(!touches)continue;
        if(ref.type==prem){
            if(!c.display||!alpha||!alpha->id||associated||ref.from!=color.id||
               ref.to.size()!=1||ref.to.front()!=alpha->id)unsupported("AVIF associated alpha graph");
            associated=true;continue;
        }
        if(ref.type==auxl){
            if(alpha&&!alpha->id&&alpha->coded.contains(ref.from)&&ref.to.size()==1&&color.coded.contains(ref.to[0]))continue;
            if(alpha&&ref.from==alpha->id&&targets(ref,color.id)&&
               (ref.to.size()==1||(c.display&&std::none_of(ref.to.begin(),ref.to.end(),
                  [&](auto id){return id!=color.id&&selected.contains(id);}))))continue;
            bad("AVIF auxiliary chain/cycle");
        }
        if(ref.type==dimg){
            const auto* derived=c.graph.items.find(ref.from);
            if(c.display&&derived&&!selected.contains(ref.from)&&
               (derived->type==fourcc('t','m','a','p')||derived->type==grid_type||
                derived->type==fourcc('s','a','t','o')))continue;
            if(color.grid&&ref.from==color.id&&ref.to==color.tiles)continue;
            if(alpha&&alpha->grid&&ref.from==alpha->id&&ref.to==alpha->tiles)continue;
            if(color.coded.contains(ref.from)||(alpha&&alpha->coded.contains(ref.from)))
                bad("AVIF coded item derived relation/cycle");
            unsupported("AVIF selected tile shared with another derived graph");
        }
        const auto* source=c.graph.items.find(ref.from);
        if(c.display&&ref.type==fourcc('b','a','s','e')&&source&&ref.to.size()==1&&
           ref.to.front()!=ref.from&&(ref.to.front()==color.id||ref.from==color.id)&&
           c.graph.items.find(ref.to.front()))continue;
        if(ref.type==fourcc('c','d','s','c')&&!selected.contains(ref.from)&&source&&
           (source->type==fourcc('E','x','i','f')||source->type==fourcc('m','i','m','e')))continue;
        if(thumbnail_master&&ref.type==fourcc('t','h','m','b')&&ref.from==color.id&&
           ref.to==std::vector<std::uint32_t>{thumbnail_master})continue;
        // Thumbnails describe another view but never change primary pixels.
        // Only an incoming, external single-target thumbnail edge is ignored.
        if(!thumbnail_master&&ref.type==fourcc('t','h','m','b')&&!selected.contains(ref.from)&&source&&
           (source->type==av01||source->type==grid_type)&&ref.to==std::vector<std::uint32_t>{color.id})continue;
        unsupported("AVIF selected item reference deferred");
    }
    return associated;
}
struct Plan {
    bool associated=false;
    Layer color;
    std::optional<Layer> alpha;
    AvifImageInfo info;
};
// Compact mif3 + avif minor brand. This subset has long dimensions, ICC,
// two 4-byte av1C records, straight auxiliary alpha and no transforms.
// Read the packed fields first and require their lengths to consume the
// entire mini box. Never scan compressed payloads for magic markers.
Plan compact_plan(Bytes bytes,const BmffFile& file){
    if(file.top.size()!=2||file.top[1].type!=fourcc('m','i','n','i'))
        unsupported("AVIF compact presentation layout");
    const auto& box=file.top[1];
    auto b=bytes.subspan(box.payload_offset,box.payload_size);
    if(b.size()<21)bad("AVIF short compact header");
    auto bits=[&](unsigned pos,unsigned count){
        unsigned v=0;
        for(unsigned i=pos;i<pos+count;++i)v=2*v+((b[i/8]>>(7-i%8))&1);
        return v;
    };
    if(bits(0,17)!=0x1931||bits(47,3)||bits(62,2)!=2||bits(95,1)!=1||bits(96,8))
        unsupported("AVIF compact flags");
    auto w=bits(17,15)+1,h=bits(32,15)+1;
    auto icc=bits(50,12)+1,main_size=bits(64,16)+1,alpha_size=bits(80,15);
    if(!alpha_size||!icc||21+icc+alpha_size+main_size!=b.size())bad("AVIF compact lengths");
    (void)rgba_bytes(w,h);
    auto layer=[&](bool alpha,Bytes data){
        Layer l;l.id=alpha?2:1;l.opacity=alpha;l.props.width=w;l.props.height=h;
        l.tiles.push_back(l.id);
        auto& coded=l.coded[l.id];auto& item=coded.item;
        item.id=l.id;item.width=w;item.height=h;
        item.config=parse_av1_config(b.subspan(alpha?17:13,4));
        item.data.assign(data.begin(),data.end());
        item.obus=parse_av1_obus(item.data);
        coded.headers=inspect_avif_item(item);
        l.format=coded.headers.sequence;
        if(l.format.mono!=unsigned(alpha)||l.format.depth!=8||!l.format.full_range)
            unsupported("AVIF compact sample format");
        l.color=coded.color=resolve(item,l.format,true);
        return l;
    };
    Plan p;
    p.color=layer(false,b.last(main_size));
    p.alpha=layer(true,b.subspan(21+icc,alpha_size));
    HeifColor profile{};profile.type=fourcc('p','r','o','f');
    profile.profile={box.payload_offset+21,icc};
    p.color.props.colors.push_back(profile);
    auto& info=p.info;
    info.primary_id=1;info.alpha_id=2;info.alpha=true;info.depth=8;
    info.color_tiles=info.alpha_tiles=1;info.width=info.output_width=w;info.height=info.output_height=h;
    info.profile=p.color.format.profile;info.color=p.color.color;info.sx=p.color.format.sx;info.sy=p.color.format.sy;
    info.max_decoded_item_pixels=std::uint64_t(w)*h;info.decode_work_pixels=2*info.max_decoded_item_pixels;
    return p;
}
Plan plan(Bytes bytes,std::uint32_t selected=0,bool display=false){
    auto file=parse_bmff(bytes);
    if(display&&!selected&&file.major_brand==fourcc('m','i','f','3')&&file.av1_brand&&!file.meta)
        return compact_plan(bytes,file);
    Context c{bytes,std::move(file),parse_heif_properties(bytes)};
    c.display=display;
    if(!c.file.av1_brand||(!display&&c.file.sequence_brand)||c.file.top.empty()||
       c.file.top.front().type!=fourcc('f','t','y','p'))unsupported("AVIF still brand/first ftyp required");
    if(!display)for(const auto& box:c.file.top)
        if(box.type==fourcc('m','o','o','v')||box.type==fourcc('m','o','o','f'))
            unsupported("AVIF image sequence presentation deferred");
    if(!display)for(const auto& box:c.file.meta_children)
        if(box.type==fourcc('g','r','p','l'))unsupported("AVIF alternate presentation groups deferred");
    const auto primary=c.graph.items.primary_id;
    // The shared item parser also enforces this. Keep the presentation
    // boundary explicit because coded-item parsing deliberately admits hidden
    // grid tiles and auxiliary images.
    const auto* primary_item=c.graph.items.find(primary);
    if(!primary_item||!primary_item->located||primary_item->hidden)bad("AVIF primary image unavailable");
    if(!selected)selected=primary;
    if(selected!=primary){
        if(primary_item->type!=av01&&primary_item->type!=grid_type)
            unsupported("AVIF thumbnail primary image type deferred");
        const auto* item=c.graph.items.find(selected);
        if(!item||!item->located||item->type!=av01)unsupported("AVIF selected thumbnail must be a direct av01 item");
        unsigned links=0;
        for(const auto& ref:c.graph.references)if(ref.type==fourcc('t','h','m','b')&&ref.from==selected){
            if(ref.to!=std::vector<std::uint32_t>{primary})bad("AVIF thumbnail must reference the real primary only");
            ++links;
        }
        if(links!=1)bad("AVIF thumbnail requires one primary relation");
    }
    if(display)remove_avif_depth_references(bytes,c.graph);
    const auto alpha=alpha_id(c.graph,selected);
    Plan p;p.color=select_layer(c,selected,false);
    if(display)for(auto& t:p.color.props.transforms)if(auto* a=std::get_if<HeifAperture>(&t)){
        // Centered crops on unlike parities can land halfway between pixels.
        // Snap a half-sample tie toward the top/left after checking bounds.
        auto snap=[](unsigned size,unsigned n,unsigned d,int32_t& offset,uint32_t& divisor){
            if(!divisor||!d||n%d||n/d>size)return;
            auto distance=std::int64_t(size-n/d);auto num=distance*divisor+2LL*offset;
            if(num>=0&&num<=2*distance*divisor&&num%(2LL*divisor)==divisor){
                offset=std::int32_t(num/divisor-1-distance);divisor=2;
            }
        };
        snap(p.color.props.width,a->width_n,a->width_d,a->horizontal_n,a->horizontal_d);
        snap(p.color.props.height,a->height_n,a->height_d,a->vertical_n,a->vertical_d);
    }
    const auto output=primary_transform_geometry(p.color.props,display);
    if(display&&!alpha&&p.color.grid){
        Layer mask;mask.grid=mask.opacity=true;mask.layout=p.color.layout;
        mask.props.width=p.color.props.width;mask.props.height=p.color.props.height;
        for(auto id:p.color.tiles){
            const auto aid=alpha_id(c.graph,id);
            if(!aid)continue;
            auto tile=select_layer(c,aid,true);
            const auto& master=p.color.coded.at(id).item;
            if(tile.grid||tile.props.width!=master.width||tile.props.height!=master.height||
               (!mask.tiles.empty()&&!same_format(tile.format,mask.format)))bad("AVIF tile alpha disagreement");
            mask.format=tile.format;mask.tiles.push_back(aid);mask.coded.merge(tile.coded);
        }
        if(!mask.tiles.empty()){
            if(mask.tiles.size()!=p.color.tiles.size())bad("AVIF incomplete tile alpha");
            p.alpha=std::move(mask);
        }
    }
    if(alpha){
        if(display){
            // Some parallel alpha items omit ispe. Borrow only the geometry
            // of their own master. The AV1 frame header must agree with it.
            HeifAssociation spatial{};
            bool hasSize=false;
            for(auto a:c.graph.associations)if(a.property_index&&
               c.graph.properties.at(a.property_index-1).type==fourcc('i','s','p','e')){
                if(a.item_id==selected)spatial=a;
                if(a.item_id==alpha)hasSize=true;
            }
            if(!hasSize&&spatial.property_index){
                spatial.item_id=alpha;
                c.graph.associations.push_back(spatial);
            }
        }
        p.alpha=select_layer(c,alpha,true);
        // The master transform is applied once to the combined BGRA image.
        if(geometric(p.alpha->props)){
            auto transforms=[](const Properties& props){
                std::vector<unsigned> result;
                for(const auto& t:props.transforms){
                    if(auto r=std::get_if<HeifRotation>(&t))result.push_back(r->quarter_turns_ccw);
                    else if(auto m=std::get_if<HeifMirror>(&t))result.push_back(4u+m->axis);
                    else if(std::holds_alternative<HeifAperture>(t))unsupported("AVIF alpha aperture");
                }
                return result;
            };
            if(transforms(p.alpha->props)!=transforms(p.color.props))unsupported("AVIF different alpha transform");
        }
        if(p.alpha->props.width!=p.color.props.width||p.alpha->props.height!=p.color.props.height)
            bad("AVIF alpha image geometry disagreement");
        if(p.alpha->format.depth!=p.color.format.depth)bad("AVIF alpha/master bit depth disagreement");
    }
    p.associated=validate_relations(c,p.color,p.alpha,selected==primary?0:primary);
    if(p.associated&&(!p.color.props.colors.empty()&&std::ranges::any_of(p.color.props.colors,
        [](const auto& c){return c.type!=fourcc('n','c','l','x');})))unsupported("AVIF associated ICC colour");
    if(p.associated&&(p.color.color.transfer==16||p.color.color.transfer==18))
        unsupported("AVIF associated HDR");
    const auto& s=p.color.format;
    p.info.primary_id=primary;p.info.width=p.color.props.width;p.info.height=p.color.props.height;
    p.info.output_width=output.width;p.info.output_height=output.height;p.info.alpha_id=alpha;
    p.info.depth=s.depth;p.info.mono=s.mono;p.info.sx=s.sx;p.info.sy=s.sy;
    p.info.chroma_position=s.chroma_position;p.info.profile=s.profile;p.info.color=p.color.color;
    p.info.base_preview=p.color.props.preview||(p.alpha&&p.alpha->props.preview);
    p.info.associated=p.associated;p.info.alpha=p.alpha.has_value();p.info.transforms=p.color.props.transforms;
    p.info.color_tiles=static_cast<unsigned>(p.color.tiles.size());
    if(p.color.grid){p.info.grid_rows=p.color.layout.rows;p.info.grid_columns=p.color.layout.columns;}
    if(p.alpha)p.info.alpha_tiles=static_cast<unsigned>(p.alpha->tiles.size());
    auto account=[&](const Layer& layer){
        const auto pixels=std::uint64_t(layer.props.width)*layer.props.height;
        p.info.decode_work_pixels+=pixels;
        p.info.max_decoded_item_pixels=std::max(p.info.max_decoded_item_pixels,pixels);
        if(layer.grid)for(const auto id:layer.tiles){
            const auto& item=layer.coded.at(id).item;
            const auto tile=std::uint64_t(item.width)*item.height;
            p.info.decode_work_pixels+=tile;
            p.info.max_decoded_item_pixels=std::max(p.info.max_decoded_item_pixels,tile);
        }
    };
    account(p.color);if(p.alpha)account(*p.alpha);
    return p;
}
Av1NativeRaster enhanced(const AvifPrimary& item,unsigned width,unsigned height){
    auto data=item.data;
    data.insert(data.end(),item.enhancement.begin(),item.enhancement.end());
    Av1Video decoder;
    auto picture=decoder.decode(data,true,item.operatingPoint);
    const auto& r=picture->raster;
    if(r.planes[0].width!=width||r.planes[0].height!=height||r.sequence.depth!=item.config.depth||
       r.sequence.mono!=item.config.monochrome)unsupported("AVIF spatial layer format");
    return present_av1_picture(*picture);
}
Av1NativeRaster decode_layer(const Layer& layer,unsigned workers=1,bool upgrade=false,bool* incomplete=nullptr){
    if(!layer.grid){
        const auto& coded=layer.coded.at(layer.id);
        auto raster=upgrade&&!coded.item.enhancement.empty()
            ?enhanced(coded.item,coded.item.width*layer.scale,coded.item.height*layer.scale):decode_avif_item_raster(coded.item,incomplete);
        set_color(raster.sequence,coded.color);return raster;
    }
    const auto& first=layer.coded.at(layer.tiles.front());
    const unsigned factor=upgrade?layer.scale:1;
    auto layout=layer.layout;
    layout.width*=factor;layout.height*=factor;
    const unsigned tile_width=first.item.width*factor,tile_height=first.item.height*factor;
    AvifGridAssembler assembler(layout,tile_width,tile_height,layer.format);
    // Decode small independent tiles in bounded batches. Only the
    // calling thread updates the row-major canvas.
    if(std::uint64_t(tile_width)*tile_height>1024*1024||
       std::uint64_t(layer.layout.width)*layer.layout.height<524288)workers=1;
    workers=std::clamp(workers,1u,3u);
    for(std::size_t i=0;i<layer.tiles.size();i+=workers){
        std::array<Av1NativeRaster,3> batch;
        const auto count=std::min<std::size_t>(workers,layer.tiles.size()-i);
        heif_parallel_for(0,count,workers,[&](std::size_t j){
            const auto& coded=layer.coded.at(layer.tiles[i+j]);
            batch[j]=upgrade&&!coded.item.enhancement.empty()
                ?enhanced(coded.item,tile_width,tile_height):decode_avif_item_raster(coded.item);
            set_color(batch[j].sequence,coded.color);
        });
        for(std::size_t j=0;j<count;++j)assembler.add(batch[j]);
    }
    return assembler.finish();
}
Image render(const Plan& p,Bytes bytes={},unsigned workers=1,bool upgrade=false,bool* incomplete=nullptr){
    // Do not retain native color planes while decoding the independent alpha
    // layer. Grid tile work is bounded independently.
    // Never recover alpha, a grid, or a multilayer or timed sequence.
    if(p.alpha||p.color.grid||p.info.base_preview||upgrade)incomplete=nullptr;
    auto image=av1_to_bgra(decode_layer(p.color,workers,upgrade,incomplete),!bytes.empty(),0,workers);
    if(!bytes.empty())for(const auto& color:p.color.props.colors)
        if(color.type==fourcc('p','r','o','f')||color.type==fourcc('r','I','C','C')){
            heif_icc_to_srgb(image,bytes,&color,workers,true);break;
        }
    if(p.alpha){
        auto alpha=decode_layer(*p.alpha,workers,upgrade);
        if(p.alpha->lumaAlpha?(alpha.sequence.mono||alpha.plane_count!=3):(!alpha.sequence.mono||alpha.plane_count!=1))
            bad("AVIF invalid decoded alpha format");
        auto& plane=alpha.planes[0];
        if(!alpha.sequence.full_range){
            const int step=1<<(alpha.sequence.depth-8),range=219*step,max=256*step-1;
            for(auto& v:plane.samples)v=std::uint16_t((std::clamp(int(v)-16*step,0,range)*max+range/2)/range);
        }
        apply_avif_alpha(image,plane.samples,plane.width,plane.height,alpha.sequence.depth,p.associated);
    }
    return apply_avif_transforms(std::move(image),p.color.props.transforms);
}
} // namespace

AvifGridAssembler::AvifGridAssembler(const HeifGrid& grid,unsigned tile_width,unsigned tile_height,
                                   const Av1Sequence& sequence)
    :grid_(grid),tile_width_(tile_width),tile_height_(tile_height){
    grid_geometry(grid,tile_width,tile_height,sequence);
    raster_.sequence=sequence;raster_.plane_count=sequence.mono?1u:3u;
    raster_.frame.width=raster_.frame.upscaled_width=raster_.frame.render_width=grid.width;
    raster_.frame.height=raster_.frame.render_height=grid.height;
    for(unsigned channel=0;channel<raster_.plane_count;++channel){
        auto& p=raster_.planes[channel];const auto sx=channel?sequence.sx:0,sy=channel?sequence.sy:0;
        p.width=(grid.width+sx)>>sx;p.height=(grid.height+sy)>>sy;
        p.samples.resize(std::size_t(p.width)*p.height);
    }
}
void AvifGridAssembler::add(const Av1NativeRaster& tile){
    if(finished_||next_>=std::size_t(grid_.rows)*grid_.columns)bad("AVIF grid excess/finished tile");
    if(!same_format(tile.sequence,raster_.sequence))unsupported("AVIF grid tile format disagreement");
    plane_context(tile,tile_width_,tile_height_);
    for(unsigned channel=0;channel<raster_.plane_count;++channel){
        auto& dst=raster_.planes[channel];const auto& src=tile.planes[channel];
        const auto sx=channel?raster_.sequence.sx:0,sy=channel?raster_.sequence.sy:0;
        const auto x=(unsigned(next_%grid_.columns)*tile_width_)>>sx;
        const auto y=(unsigned(next_/grid_.columns)*tile_height_)>>sy;
        if(x>=dst.width||y>=dst.height)bad("AVIF grid plane placement");
        const auto width=std::min(src.width,dst.width-x),height=std::min(src.height,dst.height-y);
        for(unsigned row=0;row<height;++row)
            std::copy_n(src.samples.data()+std::size_t(row)*src.width,width,
                        dst.samples.data()+std::size_t(y+row)*dst.width+x);
    }
    ++next_;
}
Av1NativeRaster AvifGridAssembler::finish(){
    if(finished_||next_!=std::size_t(grid_.rows)*grid_.columns)bad("AVIF grid incomplete/finished assembly");
    finished_=true;return std::move(raster_);
}
void apply_avif_alpha(Image& image,std::span<const std::uint16_t> samples,unsigned width,unsigned height,unsigned depth,bool associated){
    if(width!=image.width||height!=image.height||image.pixels.size()!=rgba_bytes(width,height)||
       samples.size()!=std::size_t(width)*height||(depth!=8&&depth!=10&&depth!=12))
        bad("AVIF alpha raster geometry/depth");
    const unsigned maximum=(1u<<depth)-1;
    if(std::any_of(samples.begin(),samples.end(),[&](auto value){return value>maximum;}))bad("AVIF alpha sample range");
    for(std::size_t i=0;i<samples.size();++i)
        image.pixels[4*i+3]=static_cast<std::uint8_t>((unsigned(samples[i])*255+maximum/2)/maximum);
    if(associated)for(std::size_t i=0;i<samples.size();++i){
        const unsigned a=samples[i];
        auto dst=image.pixels.data()+4*i;
        for(unsigned k=0;k<3;++k)dst[k]=a?std::uint8_t(std::min(255u,(dst[k]*maximum+a/2)/a)):0;
    }
}
void remove_avif_depth_references(Bytes bytes,HeifProperties& graph){
    std::set<std::uint32_t> depth,other;
    for(auto& a:graph.associations)if(a.property_index){
        auto& box=graph.properties.at(a.property_index-1);
        if(box.type!=fourcc('a','u','x','C'))continue;
        auto aux=std::get<HeifAux>(parse_heif_property(bytes,box));
        // Depth and HDR gain maps are separate from the SDR image. Never
        // discard an alpha reference or an ambiguous auxiliary image.
        if(aux.type=="urn:mpeg:mpegB:cicp:systems:auxiliary:depth" ||
           (aux.type=="urn:mpeg:hevc:2015:auxid:2" && !aux.subtype.size) ||
           (!aux.subtype.size && (aux.type=="urn:com:photo:aux:hdrgainmap" ||
             aux.type=="urn:com:apple:photo:2020:aux:hdrgainmap" ||
             aux.type=="urn:com:samsung:photo:2024:aux:hdrgainmap")))depth.insert(a.item_id);
        else other.insert(a.item_id);
    }
    std::erase_if(graph.references,[&](auto& r){
        return r.type==auxl&&depth.contains(r.from)&&!other.contains(r.from);
    });
}
AvifImageInfo inspect_avif_for_display(Bytes b){return plan(b,0,true).info;}
Image decode_avif_grid_reduced(Bytes b,unsigned edge,unsigned workers){
    auto p=plan(b,0,true);
    if(!edge||!p.color.grid||p.alpha||geometric(p.color.props))unsupported("AVIF reduced grid scope");
    for(auto& color:p.color.props.colors)if(color.type!=fourcc('n','c','l','x'))unsupported("AVIF reduced grid ICC");
    return av1_to_bgra(decode_layer(p.color,workers),true,edge,workers);
}
Image decode_avif_base(Bytes b,unsigned workers,bool* incomplete){
    return render(plan(b,0,true),b,workers,false,incomplete);
}
Image decode_avif_for_display(Bytes b,bool* base_preview,unsigned workers,FlatRaster* backing,bool* incomplete)try{
    b=first_avif_file(b);
    if(incomplete)*incomplete=false;
    auto p=plan(b,0,true);
    if(p.info.base_preview&&(!p.alpha||p.alpha->scale==p.color.scale)){
        try{
            auto image=render(p,b,workers,true);
            if(base_preview)*base_preview=false;
            return image;
        }catch(const std::runtime_error&){ /* Retry both layers at the same base quality. */ }
    }
    if(base_preview)*base_preview=p.info.base_preview;
    return render(p,b,workers,false,incomplete);
}catch(const LargeRaster&){
    std::uint64_t work=0;
    auto flat=avif_tiled_mono(b,work,64ull<<20,16ull<<20);
    auto image=flat_region(TiffInput{b},flat,flat.initial());
    if(backing)*backing=std::move(flat);
    if(base_preview)*base_preview=true;
    return image;
}
AvifImageInfo inspect_avif_image(Bytes bytes){return plan(bytes).info;}
Image decode_avif_image_primary(Bytes bytes){
    return render(plan(bytes));
}
AvifImageInfo inspect_avif_image_item(Bytes bytes,std::uint32_t item_id){
    if(!item_id)bad("AVIF selected item ID is zero");
    return plan(bytes,item_id).info;
}
Image decode_avif_image_item(Bytes bytes,std::uint32_t item_id){
    if(!item_id)bad("AVIF selected item ID is zero");
    return render(plan(bytes,item_id));
}
} // namespace cpv
