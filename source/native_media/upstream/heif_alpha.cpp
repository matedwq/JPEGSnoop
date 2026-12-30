#include "heif_alpha.hpp"
#include "heif_icc.hpp"
#include "hevc_substreams.hpp"
#include <algorithm>
#include <array>
#include <string_view>
#include <utility>
#include <set>
namespace cpv {
namespace {
constexpr auto auxl=fourcc('a','u','x','l'),prem=fourcc('p','r','e','m'),dimg=fourcc('d','i','m','g');
constexpr auto hvc1=fourcc('h','v','c','1'),grid=fourcc('g','r','i','d');
[[noreturn]] void bad(const char* s){throw std::runtime_error(s);}
[[noreturn]] void defer(const char* s){throw HeifUnsupported(s);}
bool has(const HeifReference& r,std::uint32_t id){return std::find(r.to.begin(),r.to.end(),id)!=r.to.end();}
const HeifAux* auxiliary(const HeifTyped& h,std::uint32_t id){
    if(h.values.size()!=h.graph.properties.size())bad("HEIF alpha property table mismatch");
    const HeifAux* out=nullptr;
    for(const auto& a:h.graph.associations)if(a.item_id==id){
        if(a.property_index>h.values.size()||(!a.property_index&&a.essential))bad("HEIF alpha property index");
        if(a.property_index)if(auto* q=std::get_if<HeifAux>(&h.values[a.property_index-1])){
            if(out)bad("HEIF duplicate auxC");out=q;
        }
    }
    return out;
}
bool alpha_type(const HeifAux& a){
    return a.type=="urn:mpeg:hevc:2015:auxid:1"||
           a.type=="urn:mpeg:mpegB:cicp:systems:auxiliary:alpha";
}
HevcVisiblePicture direct_samples(std::span<const std::uint8_t> bytes,const HeifTyped& h,
    std::uint32_t id,const HeifDirectProperties& props,bool opacity,HevcColorConfig& color){
    auto coded=parse_hevc_picture(bytes,*h.graph.items.find(id),*props.config);
    if(!hevc_intra_supported(coded))defer("HEIF alpha/direct HEVC scope");
    validate_heif_direct_geometry(props,coded.sps.core.prefix);
    if(!opacity)color=resolve_heif_color(coded.sps.vui,props.nclx);
    return reconstruct_hevc_visible(coded);
}
struct Layer {HevcVisiblePicture samples;HevcColorConfig color;HeifDirectProperties props;};
Layer layer(std::span<const std::uint8_t> bytes,const HeifTyped& h,std::uint32_t id,bool opacity,unsigned workers,bool local=false){
    const auto* item=h.graph.items.find(id);
    if(!item)bad("HEIF alpha layer missing");
    Layer l;
    if(item->type==hvc1){
        l.props=select_heif_direct(h,id);
        if(opacity&&!local&&!l.props.transforms.empty())defer("HEIF opacity-local transforms pending");
        l.samples=direct_samples(bytes,h,id,l.props,opacity,l.color);
    }else if(item->type==grid){
        auto p=select_heif_grid(bytes,h,id);
        if(opacity&&!local&&!p.properties.transforms.empty())defer("HEIF opacity-local transforms pending");
        l.props=p.properties;
        auto v=decode_heif_grid_samples(bytes,h,p,opacity,workers);
        l.samples=std::move(v.picture);l.color=v.color;
    }else defer("HEIF alpha/master item type");
    return l;
}
}
namespace {
// Auxiliary images used for camera editing are neither opacity nor gain.
// Keep exact roles, one source per role. Never treat unknown URNs as masks.
constexpr std::array<std::string_view,7> camera_roles{
    "urn:mpeg:hevc:2015:auxid:2",
    "urn:com:apple:photo:2018:aux:portraiteffectsmatte",
    "urn:com:apple:photo:2019:aux:semanticskinmatte",
    "urn:com:apple:photo:2019:aux:semantichairmatte",
    "urn:com:apple:photo:2019:aux:semanticteethmatte",
    "urn:com:apple:photo:2020:aux:semanticglassesmatte",
    "urn:com:apple:photo:2020:aux:semanticskymatte"
};
struct Layers {
    std::uint32_t alpha{},gain{},tone{};
    std::array<std::uint32_t,camera_roles.size()> camera{};
    bool any_camera()const{
        return std::ranges::any_of(camera,[](auto id){return id!=0;});
    }
    bool has_camera(std::uint32_t id)const{
        return id&&std::ranges::find(camera,id)!=camera.end();
    }
};
void validate_camera_aux(const HeifTyped& h,const HeifItem& item){
    if(item.type!=hvc1)defer("HEIF camera auxiliary layout");
    const HevcConfig* config=nullptr;
    const HeifSpatial* size=nullptr;
    for(const auto& a:h.graph.associations)if(a.item_id==item.id&&a.property_index){
        const auto& value=h.values[a.property_index-1]; // checked by auxiliary()
        if(auto* c=std::get_if<HevcConfig>(&value)){
            if(config)bad("HEIF duplicate camera auxiliary codec");
            config=c;
        }else if(auto* s=std::get_if<HeifSpatial>(&value)){
            if(size)bad("HEIF duplicate camera auxiliary geometry");
            size=s;
        }
    }
    if(!config||config->chroma_format||!size||!size->width||!size->height)
        defer("HEIF camera auxiliary format");
}
// Some HEICs describe the same gain map twice: Apple auxl and an
// optional ISO tmap derived from [base, gain]. Neither edge is needed
// to display SDR. Project only the edges validated by select_layers.
void strip_enhancement(HeifTyped& h,const Layers& layers){
    if(!layers.gain&&!layers.any_camera())return;
    std::erase_if(h.graph.references,[&](const auto& r){
        return (r.type==auxl&&(r.from==layers.gain||layers.has_camera(r.from)))||
               (layers.tone&&r.type==dimg&&r.from==layers.tone);
    });
}
bool metadata_edge(const HeifTyped& h,const HeifReference& r,std::uint32_t target){
    if(r.type!=fourcc('c','d','s','c')||r.from==target||!has(r,target))return false;
    auto source=h.graph.items.find(r.from);
    return source&&(source->type==fourcc('m','i','m','e')||source->type==fourcc('E','x','i','f'));
}
void validate_gain_grid(std::span<const std::uint8_t> bytes,const HeifTyped& h,
                        std::uint32_t master,const Layers& layers){
    const auto gain=layers.gain;
    // Isolate the known auxiliary role for the ordinary flat-grid validator.
    // Keep all grid tile dependencies and other properties visible to it.
    auto view=h;
    strip_enhancement(view,layers);
    std::erase_if(view.graph.associations,[&](const auto& a){
        return a.item_id==gain&&a.property_index&&
            std::holds_alternative<HeifAux>(view.values[a.property_index-1]);
    });
    const auto plan=select_heif_grid(bytes,view,gain);
    const auto* aux=auxiliary(h,gain);
    const bool samsung=aux&&aux->type=="urn:com:samsung:photo:2024:aux:hdrgainmap";
    unsigned depth=0,channels=0;
    auto check_depth=[&](const HeifPixelInfo* pix){
        if(pix&&(pix->depths.size()!=channels||!std::ranges::all_of(pix->depths,[&](auto v){return v==depth;})))bad("HEIF gain map pixi mismatch");
    };
    // SDR presentation needs no gain pixels or second decoded canvas.
    std::set<std::uint32_t> seen;
    for(auto tile:plan.tiles){
        if(!seen.insert(tile).second)continue;
        if(tile==master||!view.graph.items.find(tile)->total_size)bad("HEIF invalid gain map tile");
        const auto p=select_heif_image_properties(view,tile,false);
        const auto& c=*p.config;
        if((c.chroma_format!=0&&!(samsung&&c.chroma_format==1))||(c.luma_depth!=8&&c.luma_depth!=10))defer("HEIF gain map tile format");
        if(depth&&depth!=c.luma_depth)bad("HEIF mixed gain map depths");
        if(channels&&channels!=(c.chroma_format?3u:1u))bad("HEIF mixed gain map formats");
        channels=c.chroma_format?3u:1u;
        depth=c.luma_depth;
        check_depth(p.pixel_info);
    }
    check_depth(plan.properties.pixel_info);
}
Layers select_layers(const HeifTyped& h,std::uint32_t id,std::span<const std::uint8_t> bytes){
    const auto* master=h.graph.items.find(id);
    if(!master||!master->located)bad("HEIF alpha master missing");
    if(auxiliary(h,id))defer("HEIF auxiliary image selected as master");
    Layers layers;
    auto& alpha=layers.alpha;
    auto& gain=layers.gain;
    bool gain_grid=false;
    for(const auto& r:h.graph.references){
        if(r.type==prem&&(r.from==id||has(r,id)))defer("HEIF premultiplied alpha pending");
        if(r.type!=auxl)continue;
        if(r.from==id)bad("HEIF master has outgoing auxl");
        if(!has(r,id))continue;
        const auto* item=h.graph.items.find(r.from);
        if(!item)bad("HEIF alpha source missing");
        const auto* aux=auxiliary(h,r.from);
        if(!aux)bad("HEIF auxiliary missing auxC");
        auto role=std::ranges::find(camera_roles,aux->type);
        if(role!=camera_roles.end()){
            auto& slot=layers.camera[role-camera_roles.begin()];
            if(slot||(role!=camera_roles.begin()&&aux->subtype.size))
                defer("HEIF duplicate or unsupported camera auxiliary");
            // An editor may strip the depth/matte payload but retain its
            // descriptor. Never read that item. Validate its role, geometry
            // and all links, including dependencies on the master, as usual.
            if(item->located&&!item->total_size)bad("HEIF empty camera payload");
            validate_camera_aux(h,*item);
            slot=item->id;
            continue; // Validate destinations after resolving the ISO tone map.
        }
        if(!item->located)bad("HEIF alpha source missing");
        if(r.to.size()!=1)defer("HEIF shared/duplicate auxiliary targets pending");
        if((aux->type=="urn:com:apple:photo:2020:aux:hdrgainmap"||
            aux->type=="urn:com:samsung:photo:2024:aux:hdrgainmap")&&!aux->subtype.size){
            if(gain||!item->total_size)defer("HEIF unsupported gain map layout");
            if(item->type==grid){gain=r.from;gain_grid=true;continue;}
            if(item->type!=hvc1)defer("HEIF unsupported gain map type");
            const HevcConfig* config=nullptr;const HeifSpatial* size=nullptr;
            for(const auto& assoc:h.graph.associations)if(assoc.item_id==r.from&&assoc.property_index){
                const auto& prop=h.values[assoc.property_index-1];
                if(auto c=std::get_if<HevcConfig>(&prop)){
                    if(config)bad("Duplicate gain map codec");
                    config=c;
                }else if(auto s=std::get_if<HeifSpatial>(&prop)){
                    if(size)bad("Duplicate gain map size");
                    size=s;
                }else if(assoc.essential&&!std::holds_alternative<HeifAux>(prop)&&
                         !std::holds_alternative<HeifRotation>(prop)&&!std::holds_alternative<HeifPixelInfo>(prop))
                    defer("HEIF gain map essential property");
            }
            if(!size||!size->width||!size->height||!config||config->chroma_format!=0||
               (config->luma_depth!=8&&config->luma_depth!=10))defer("HEIF gain map format");
            gain=r.from;
            continue;
        }
        // HEVC alpha_channel_info SEI for straight, non-inverted 8-bit opacity.
        static constexpr std::uint8_t straight[]={0,0,0,12,0,0,0,8,78,1,165,4,0,1,254,64};
        const auto sub=aux->subtype;
        const bool known=sub.size==sizeof straight&&sub.offset<=bytes.size()&&sub.size<=bytes.size()-sub.offset&&
            std::ranges::equal(bytes.subspan(sub.offset,sub.size),straight);
        if(!alpha_type(*aux)||(sub.size&&!known))defer("HEIF unsupported auxiliary type/subtype");
        if(alpha)bad("HEIF multiple alpha references");
        if(item->type!=hvc1&&item->type!=grid)defer("HEIF opacity item type");
        alpha=r.from;
    }
    if(alpha)for(const auto& r:h.graph.references){
        if(r.type==prem&&(r.from==alpha||has(r,alpha)))defer("HEIF premultiplied alpha pending");
        if(r.type==auxl&&(has(r,alpha)||(r.from==alpha&&r.to!=std::vector<std::uint32_t>{id})))
            bad("HEIF alpha chain/cycle");
        if(r.type==dimg&&has(r,alpha))defer("HEIF alpha used as derived tile");
    }
    auto& tone=layers.tone;
    if(gain)for(const auto& r:h.graph.references){
        if(gain_grid&&r.type==dimg&&r.from==gain)continue;
        if(r.type==auxl&&r.from==gain&&r.to.size()==1&&r.to.front()==id)continue;
        if(metadata_edge(h,r,gain))continue;
        if(!tone&&r.type==dimg&&r.to.size()==2&&r.to[0]==id&&r.to[1]==gain&&
           r.from!=id&&r.from!=gain&&r.from!=alpha){
            const auto* item=h.graph.items.find(r.from);
            if(item&&item->type==fourcc('t','m','a','p')&&item->located&&item->total_size&&!auxiliary(h,r.from)){
                tone=r.from;
                continue;
            }
        }
        if(r.from==gain||has(r,gain))defer("HEIF shared gain map dependency");
    }
    if(tone||layers.any_camera())for(const auto& r:h.graph.references){
        // The only permitted second destination is the tone map derived
        // from this exact primary/gain pair. Never hide tile dependencies.
        if(layers.has_camera(r.from)){
            if(r.type==auxl&&has(r,id)&&(r.to.size()==1||
               (r.to.size()==2&&tone&&has(r,tone))))continue;
            defer("HEIF unexpected camera auxiliary target");
        }
        for(auto target:r.to)if(layers.has_camera(target)&&!metadata_edge(h,r,target))
            defer("HEIF camera auxiliary dependency");
        if(!tone)continue;
        // Reject additional inputs, cycles or other consumers of the tmap.
        if(r.from==tone&&r.type==dimg&&has(r,gain))continue;
        if(metadata_edge(h,r,tone))continue;
        if(r.from==tone||has(r,tone))defer("HEIF shared tone map dependency");
    }
    if(gain_grid)validate_gain_grid(bytes,h,id,layers);
    return layers;
}
}
std::uint32_t select_heif_alpha(const HeifTyped& h,std::uint32_t id,std::span<const std::uint8_t> bytes){
    return select_layers(h,id,bytes).alpha;
}
void project_heif_sdr(HeifTyped& h,std::uint32_t id,std::span<const std::uint8_t> bytes){
    strip_enhancement(h,select_layers(h,id,bytes));
}
// Flat ImageOverlay. Bound the number of layers and their cumulative
// work before allocating the canvas. Never retain all decoded layers.
static Image overlay(std::span<const std::uint8_t> bytes,const HeifTyped& h,
                     const HeifItem& root,unsigned workers){
    const auto props=select_heif_image_properties(h,root.id,true);
    if(props.icc||props.nclx)defer("HEIF overlay canvas colour");
    const HeifReference* inputs=nullptr;
    for(const auto& r:h.graph.references)if(r.from==root.id&&r.type==dimg){
        if(inputs)bad("HEIF duplicate overlay inputs");
        inputs=&r;
    }
    if(!inputs||inputs->to.empty()||inputs->to.size()>64||root.total_size>530)bad("HEIF overlay budget");
    std::vector<std::uint8_t> payload;
    for(const auto& e:root.extents){
        if(e.offset>bytes.size()||e.size>bytes.size()-e.offset||e.size>530-payload.size())bad("HEIF overlay extent");
        payload.insert(payload.end(),bytes.data()+e.offset,bytes.data()+e.offset+e.size);
    }
    if(payload.size()<10||payload[0]||payload[1]>1)bad("HEIF overlay header");
    const unsigned n=payload[1]?4:2;
    if(payload.size()!=10+2*n*(1+inputs->to.size()))bad("HEIF overlay size");
    unsigned cursor=2;
    auto read=[&](unsigned count){
        unsigned value=0;
        while(count--)value=(value<<8)|payload[cursor++];
        return value;
    };
    auto byte=[&]{return std::uint8_t((read(2)+128)/257);};
    const auto red=byte(),green=byte(),blue=byte(),alpha=byte();
    const unsigned w=read(n),height=read(n);
    if(w!=props.spatial->width||height!=props.spatial->height||w>30000||height>30000||
       std::uint64_t(w)*height>64u*1024*1024)bad("HEIF overlay dimensions");
    std::uint64_t work=0;
    for(auto id:inputs->to){
        auto* item=h.graph.items.find(id);
        if(!item||item->type!=hvc1)defer("HEIF nested overlay");
        const auto p=select_heif_image_properties(h,id,false);
        auto pixels=std::uint64_t(p.spatial->width)*p.spatial->height;
        if(pixels>64u*1024*1024-work)bad("HEIF overlay layer budget");
        work+=pixels;
    }
    Image out{w,height,std::vector<std::uint8_t>(std::size_t(w)*height*4)};
    for(std::size_t i=0;i<out.pixels.size();i+=4){
        out.pixels[i]=blue;out.pixels[i+1]=green;out.pixels[i+2]=red;out.pixels[i+3]=alpha;
    }
    auto offset=[&]()->std::int64_t{
        const auto v=read(n);
        return n==2?std::int16_t(v):std::int32_t(v);
    };
    for(auto id:inputs->to){
        auto im=decode_heif_image(bytes,h,id,workers);
        const auto left=offset(),top=offset();
        for(unsigned y=0;y<im.height;++y){
            if(top+y<0||top+y>=height)continue;
            for(unsigned x=0;x<im.width;++x){
                if(left+x<0||left+x>=w)continue;
                auto* dst=out.pixels.data()+4*(std::size_t(top+y)*w+std::size_t(left+x));
                const auto* src=im.pixels.data()+4*(std::size_t(y)*im.width+x);
                const unsigned a=src[3]*255u,b=dst[3]*(255u-src[3]),sum=a+b;
                if(!sum)continue;
                for(unsigned c=0;c<3;++c)dst[c]=std::uint8_t((a*src[c]+b*dst[c]+sum/2)/sum);
                dst[3]=std::uint8_t((sum+127)/255);
            }
        }
    }
    return apply_heif_transforms(std::move(out),props);
}
Image decode_heif_image(std::span<const std::uint8_t> bytes,const HeifTyped& h,std::uint32_t id,unsigned workers){
    const auto layers=select_layers(h,id,bytes);
    const auto alpha=layers.alpha;
    if(!alpha&&!layers.gain&&!layers.any_camera()){
        const auto* item=h.graph.items.find(id);
        if(item->type==fourcc('i','o','v','l'))return overlay(bytes,h,*item,workers);
        if(item->type==hvc1)return decode_heif_direct(bytes,h,id,workers);
        if(item->type==grid)return decode_heif_grid(bytes,h,id,workers);
        defer("HEIF primary item type");
    }
    // Project only the validated opacity and optional Apple enhancement edges.
    // Existing direct/grid validators still inspect all tile dependencies.
    // No input bytes are modified, and no unknown aux or prem edge is dropped.
    auto projected=h;
    strip_enhancement(projected,layers);
    if(alpha)std::erase_if(projected.graph.references,[&](const auto& r){
        return r.type==auxl&&r.from==alpha&&r.to.size()==1&&r.to.front()==id;
    });
    if(!alpha){
        const auto* item=projected.graph.items.find(id);
        if(item->type==hvc1)return decode_heif_direct(bytes,projected,id,workers);
        if(item->type==grid)return decode_heif_grid(bytes,projected,id,workers);
        defer("HEIF primary item type");
    }
    std::erase_if(projected.graph.associations,[&](const auto& a){
        return a.item_id==alpha&&a.property_index&&
            std::holds_alternative<HeifAux>(projected.values[a.property_index-1]);
    });
    // Check metadata geometry before allocating decoded layers.
    const auto* m=projected.graph.items.find(id);const auto* a=projected.graph.items.find(alpha);
    auto mp=select_heif_image_properties(projected,id,m->type==grid);
    auto ap=select_heif_image_properties(projected,alpha,a->type==grid);
    if(ap.icc)defer("HEIF alpha ICC");
    if(!ap.transforms.empty())defer("HEIF opacity-local transforms pending");
    if(mp.spatial->width!=ap.spatial->width||mp.spatial->height!=ap.spatial->height)
        defer("HEIF alpha geometry mismatch");
    auto main=layer(bytes,projected,id,false,workers);
    auto im=render_heif_srgb(main.samples,main.color,bytes,main.props.icc,workers);
    // Release color YUV before decoding auxiliary pixels.
    main.samples={};
    auto opacity=layer(bytes,projected,alpha,true,workers);
    const auto& p=opacity.samples.planes[0];
    if(opacity.samples.chroma){
        const unsigned neutral=1u<<(opacity.samples.bit_depth-1);
        for(unsigned c:{1u,2u})for(auto value:opacity.samples.planes[c].samples)
            if(value+1u<neutral||value>neutral+1)defer("HEIF non-neutral opacity chroma");
    }
    heif_apply_alpha(im,p.samples,p.width,p.height,opacity.samples.bit_depth);
    opacity.samples={};
    return apply_heif_transforms(std::move(im),main.props);
}
// The gain plane is decoded only on explicit HDR/exposure requests.
// Keep the original 8 or 10 bit code in the low two bytes during rotation.
bool heif_gain(std::span<const std::uint8_t> bytes,Image* result,unsigned* maximum,
               std::span<const std::uint8_t>& iso,std::span<const std::uint8_t>& xmp){
    auto h=parse_heif_for_display(bytes);
    auto id=h.graph.items.primary_id;
    auto layers=select_layers(h,id,bytes);
    if(!layers.gain||layers.alpha)return false;
    auto aux=auxiliary(h,layers.gain);
    if(!aux)return false;
    bool samsung=aux->type=="urn:com:samsung:photo:2024:aux:hdrgainmap";
    for(const auto& item:h.graph.items.items){
        if(item.extents.size()!=1||item.total_size>65536)continue;
        auto span=bytes.subspan(item.extents[0].offset,item.total_size);
        if(item.id==layers.tone&&layers.tone&&span.size()>1&&!span.front())iso=span.subspan(1);
        if(item.type==fourcc('m','i','m','e')&&item.content_type=="application/rdf+xml"){
            std::string_view text(reinterpret_cast<const char*>(span.data()),span.size());
            if(text.find("hdrgm:GainMapMax")!=text.npos)xmp=span;
        }
    }
    if(samsung&&iso.empty()&&xmp.empty())return false;
    strip_enhancement(h,layers);
    std::erase_if(h.graph.associations,[&](const auto& a){
        return a.item_id==layers.gain&&a.property_index&&
            std::holds_alternative<HeifAux>(h.values[a.property_index-1]);
    });
    auto primary=select_heif_image_properties(h,id,h.graph.items.find(id)->type==grid);
    auto props=select_heif_image_properties(h,layers.gain,h.graph.items.find(layers.gain)->type==grid);
    if(props.transforms.empty())props.transforms=primary.transforms;
    for(auto t:props.transforms)
        if(!std::holds_alternative<HeifRotation>(*t)&&!std::holds_alternative<HeifMirror>(*t))return false;
    if(!result)return true;
    auto gain=layer(bytes,h,layers.gain,!samsung,4,true);
    auto& pic=gain.samples;
    if(pic.chroma&&samsung){
        gain.color.display=false;
        auto im=hevc_to_bgra(pic,gain.color,4);
        *result=apply_heif_transforms(std::move(im),props);
        *maximum=0; // RGB map
        return true;
    }
    if(pic.chroma||(pic.bit_depth!=8&&pic.bit_depth!=10))return false;
    *maximum=(1u<<pic.bit_depth)-1;
    auto& p=pic.planes[0];
    Image image{p.width,p.height,{}};
    image.pixels.resize(p.samples.size()*4);
    for(std::size_t i=0;i<p.samples.size();++i){
        image.pixels[4*i]=std::uint8_t(p.samples[i]);
        image.pixels[4*i+1]=std::uint8_t(p.samples[i]>>8);
        image.pixels[4*i+3]=255;
    }
    *result=apply_heif_transforms(std::move(image),props);
    return true;
}
bool select_heif_prediction_poster(HeifTyped& h,std::span<const std::uint8_t> bytes){
    auto& g=h.graph;const auto id=g.items.primary_id;
    const auto master=g.items.find(id);
    if(!master||master->type!=hvc1)return false;
    constexpr auto pred=fourcc('p','r','e','d');
    unsigned target=0;
    for(const auto& r:g.references)if(r.from==id&&r.type==pred){
        if(target||r.to.size()!=1||!r.to[0]||r.to[0]==id)bad("HEIF prediction relation");
        target=r.to[0];
    }
    if(!target)return false;
    const auto ref=g.items.find(target);
    if(!ref||ref->type!=hvc1||!ref->located||!master->located)bad("HEIF missing prediction source");
    for(const auto& r:g.references){
        if(r.type==pred&&r.from==id)continue;
        if(r.from==target||r.from==id||has(r,target)||has(r,id))
            defer("HEIF chained prediction or composition");
    }
    // RequiredReferenceTypesProperty, version 0, one required type 'pred'.
    constexpr std::array<std::uint8_t,12> required{0,0,0,0,0,0,0,1,'p','r','e','d'};
    auto removed=std::erase_if(g.associations,[&](const auto& a){
        if(a.item_id!=id||!a.essential||!a.property_index)return false;
        const auto& box=g.properties.at(a.property_index-1);
        return box.type==fourcc('r','r','e','f')&&box.payload_size==required.size()&&
               box.payload_offset<=bytes.size()&&box.payload_size<=bytes.size()-box.payload_offset&&
               std::ranges::equal(bytes.subspan(box.payload_offset,box.payload_size),required);
    });
    if(removed!=1)defer("HEIF required prediction type");
    const auto m=select_heif_direct(h,id),p=select_heif_direct(h,target);
    if(m.config!=p.config||m.spatial->width!=p.spatial->width||m.spatial->height!=p.spatial->height||
       m.transforms.size()||p.transforms.size()||m.icc!=p.icc||m.nclx!=p.nclx)
        defer("HEIF prediction presentation mismatch");
    g.items.primary_id=target;
    return true;
}
Image decode_heif_image_primary(std::span<const std::uint8_t> bytes,bool* base){
    auto h=parse_heif_for_display(bytes);
    const auto original=h.graph.items.primary_id;
    const bool predicted=select_heif_prediction_poster(h,bytes);
    if(predicted){
        try{
            auto image=decode_heif_prediction(bytes,h,original,6);
            if(base)*base=false;
            return image;
        }catch(const std::runtime_error&){
            if(!base)throw; // Only a display caller may request a fallback.
        }
    }
    if(base){
        *base=predicted;
        for(const auto& v:h.values)if(auto* c=std::get_if<HevcConfig>(&v);c&&c->separate_layers)*base=true;
    }
    auto id=h.graph.items.primary_id;
    auto item=h.graph.items.find(id);
    if(base&&item&&item->type==grid){
        auto p=select_heif_image_properties(h,id,true);
        if(std::uint64_t(p.spatial->width)*p.spatial->height>64ull*1024*1024){
            auto layers=select_layers(h,id,bytes);
            if(layers.alpha)defer("HEIF overview alpha");
            strip_enhancement(h,layers);
            *base=true;
            return decode_heif_grid(bytes,h,id,6,true);
        }
    }
    return decode_heif_image(bytes,h,id,6);
}
}
