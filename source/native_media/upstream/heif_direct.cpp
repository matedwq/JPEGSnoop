#include "heif_direct.hpp"
#include "heif_icc.hpp"
#include "hevc_substreams.hpp"
#include <algorithm>
#include <utility>
namespace cpv {
namespace {
[[noreturn]] void malformed(const char* s){throw std::runtime_error(s);}
[[noreturn]] void unsupported(const char* s){throw HeifUnsupported(s);}
template<class T>void once(const T*& p,const T* value){
    if(p)malformed("HEIF duplicate selected property");p=value;
}
}
HeifDirectProperties select_heif_image_properties(const HeifTyped& h,std::uint32_t id,bool grid){
    const auto* item=h.graph.items.find(id);
    if(!item||!item->located)malformed("HEIF selected item missing/location");
    if(!(grid&&item->type==fourcc('i','o','v','l'))&&item->type!=(grid?fourcc('g','r','i','d'):fourcc('h','v','c','1')))unsupported("HEIF selected item type");
    if(h.values.size()!=h.graph.properties.size())malformed("HEIF property table mismatch");
    HeifDirectProperties p;const HeifAspect* aspect=nullptr;
    bool rotation=false,mirror=false,crop=false;
    std::uint32_t owner=0;
    for(const auto& a:h.graph.associations)if(a.item_id==id){
        if(a.transform_owner!=owner){
            owner=a.transform_owner;rotation=mirror=crop=false;
        }
        if(!a.property_index){if(a.essential)malformed("HEIF essential zero index");continue;}
        if(a.property_index>h.values.size())malformed("HEIF selected property index");
        const auto& v=h.values[a.property_index-1];
        if(auto* q=std::get_if<HevcConfig>(&v))once(p.config,q);
        else if(auto* q=std::get_if<HeifSpatial>(&v))once(p.spatial,q);
        else if(auto* q=std::get_if<HeifPixelInfo>(&v))once(p.pixel_info,q);
        else if(auto* q=std::get_if<HeifColor>(&v)){
            if(q->type==fourcc('n','c','l','x'))once(p.nclx,q);
            else if(q->type==fourcc('p','r','o','f')||q->type==fourcc('r','I','C','C')){
                if(!q->profile.size&&!a.essential)continue;
                if(q->profile.size<132||q->profile.size>4*1024*1024)unsupported("HEIF ICC profile size");
                once(p.icc,q);
            }
            else unsupported("HEIF unknown colour declaration");
        }else if(auto* q=std::get_if<HeifAspect>(&v)){
            once(aspect,q);if(!q->horizontal||q->horizontal!=q->vertical)unsupported("HEIF nonsquare pixel aspect");
        }else if(std::holds_alternative<HeifRotation>(v)){
            if(rotation)malformed("HEIF duplicate rotation");rotation=true;p.transforms.push_back(&v);
        }else if(std::holds_alternative<HeifMirror>(v)){
            if(mirror)malformed("HEIF duplicate mirror");mirror=true;p.transforms.push_back(&v);
        }else if(std::holds_alternative<HeifAperture>(v)){
            if(crop)malformed("HEIF duplicate aperture");crop=true;p.transforms.push_back(&v);
        }else if(std::holds_alternative<HeifAux>(v))unsupported("HEIF auxiliary item pending");
        else if(a.essential)unsupported("HEIF unknown essential property");
    }
    if(!p.spatial||(!grid&&!p.config)||(grid&&p.config))malformed("HEIF missing/invalid hvcC/ispe");
    return p;
}
HeifDirectProperties select_heif_direct(const HeifTyped& h,std::uint32_t id){
    const auto* item=h.graph.items.find(id);
    if(!item||!item->located)malformed("HEIF selected item missing/location");
    if(item->type!=fourcc('h','v','c','1'))unsupported("HEIF selected item not direct hvc1");
    if(h.values.size()!=h.graph.properties.size())malformed("HEIF property table mismatch");
    for(const auto& r:h.graph.references){
        const bool target=std::find(r.to.begin(),r.to.end(),id)!=r.to.end();
        // A primary can also be an input to a separate derived image.
        if(target&&r.from!=id&&r.type==fourcc('d','i','m','g')){
            const auto* consumer=h.graph.items.find(r.from);
            if(consumer&&(consumer->type==fourcc('i','o','v','l')||consumer->type==fourcc('g','r','i','d')||
                          consumer->type==fourcc('i','d','e','n')))continue;
        }
        if((r.type==fourcc('a','u','x','l')&&target)||
           ((r.type==fourcc('d','i','m','g')||r.type==fourcc('p','r','e','m'))&&(r.from==id||target)))
            unsupported("HEIF dependency composition pending");
    }
    return select_heif_image_properties(h,id,false);
}
HevcColorConfig resolve_heif_color(const std::optional<HevcVui>& vui,const HeifColor* nclx){
    auto out=hevc_vui_color(vui);
    if(!nclx)return out;
    if(nclx->type!=fourcc('n','c','l','x')||nclx->matrix>255||nclx->primaries>255||nclx->transfer>255)
        unsupported("HEIF unsupported colour declaration");
    // The container declares the presentation range. Sony tiles can
    // repeat the CICP triplet in VUI with a different range bit.
    if(vui&&vui->signal_present&&out.full_range!=nclx->full_range&&
       (out.matrix!=nclx->matrix||out.primaries!=nclx->primaries||out.transfer!=nclx->transfer))
        unsupported("HEIF conflicting nclx/VUI range");
    auto merge=[](unsigned a,unsigned b){
        if(a!=2&&b!=2&&a!=b)unsupported("HEIF conflicting nclx/VUI colour");
        return b==2?a:b;
    };
    // BT.470BG and SMPTE 170M share Kr/Kb. BT.709 and SMPTE 170M
    // likewise define the same transfer curve.
    if((out.matrix==5||out.matrix==6)&&(nclx->matrix==5||nclx->matrix==6))out.matrix=nclx->matrix;
    if((out.transfer==1||out.transfer==6)&&(nclx->transfer==1||nclx->transfer==6))out.transfer=nclx->transfer;
    out.matrix=merge(out.matrix,nclx->matrix);
    out.primaries=merge(out.primaries,nclx->primaries);
    out.transfer=merge(out.transfer,nclx->transfer);
    out.full_range=nclx->full_range;
    return out;
}
void validate_heif_direct_geometry(const HeifDirectProperties& p,const HevcSpsPrefix& s){
    if(!p.config||!p.spatial)malformed("HEIF missing direct properties");
    if(p.config->chroma_format!=s.chroma||p.config->luma_depth!=s.luma_depth||
       (s.chroma&&p.config->chroma_depth!=s.chroma_depth))
        malformed("HEIF hvcC/SPS format mismatch");
    if(p.spatial->width!=s.display_width||p.spatial->height!=s.display_height)
        unsupported("HEIF ispe/visible SPS geometry mismatch");
    if(p.pixel_info){
        const auto& d=p.pixel_info->depths;
        // Some encoders write a single common channel depth in pixi.
        // hvcC and SPS must still agree on every coded component.
        if(d.size()==1&&d[0]==s.luma_depth&&s.chroma&&s.chroma_depth==s.luma_depth)return;
        if(d.size()!=(s.chroma?3u:1u)||d[0]!=s.luma_depth||
           (s.chroma&&(d[1]!=s.chroma_depth||d[2]!=s.chroma_depth)))
            malformed("HEIF pixi/SPS format mismatch");
    }
}
static const HeifColor* display_profile(HevcColorConfig& color,const HeifColor* profile){
    // Never apply an ICC transfer curve after HDR has already become sRGB.
    const bool hdr=color.transfer==16||color.transfer==18||color.transfer==8;
    // Older grid writers use reserved codes 0/3 alongside an RGB
    // ICC profile and the 601 transfer. Use the matching YCbCr matrix.
    if(profile&&color.primaries==0&&color.matrix==3&&color.transfer==6)color.matrix=6;
    color.display=hdr||!profile;
    return hdr?nullptr:profile;
}
void render_heif_srgb_strips(const HevcVisiblePicture& samples,HevcColorConfig color,
    std::span<const std::uint8_t> bytes,const HeifColor* profile,unsigned workers,const HevcStripSink& sink){
    profile=display_profile(color,profile);
    hevc_bgra_strips(samples,color,workers,[&](Image& strip){
        if(profile)heif_icc_to_srgb(strip,bytes,profile,workers);
        sink(strip);
    });
}
Image render_heif_srgb(const HevcVisiblePicture& samples,HevcColorConfig color,
    std::span<const std::uint8_t> bytes,const HeifColor* profile,unsigned workers){
    profile=display_profile(color,profile);
    auto im=hevc_to_bgra(samples,color,workers);
    if(profile)heif_icc_to_srgb(im,bytes,profile,workers);
    return im;
}
Image decode_heif_direct(std::span<const std::uint8_t> bytes,const HeifTyped& h,std::uint32_t id,unsigned workers){
    auto p=select_heif_direct(h,id);
    auto coded=parse_hevc_picture(bytes,*h.graph.items.find(id),*p.config);
    if(!hevc_intra_supported(coded))unsupported("HEIF HEVC scope deferred");
    auto& s=coded.sps.core.prefix;
    // A linked camera preview may include right/bottom CTU padding in
    // its coded SPS. Only crop to an independently declared ispe rectangle.
    const auto w=p.spatial->width,hgt=p.spatial->height;
    const bool linked=std::ranges::any_of(h.graph.references,[&](const auto& r){
        return r.type==fourcc('t','h','m','b')&&r.from==id&&r.to.size()==1&&r.to.front()==h.graph.items.primary_id;
    });
    if(linked&&id!=h.graph.items.primary_id&&s.width==s.display_width&&s.height==s.display_height&&
       w<=s.width&&hgt<=s.height&&s.width-w<64&&s.height-hgt<64&&
       !(w%2||hgt%2)&&s.ptl.general.idc==4&&s.chroma==2){
        s.right=(s.width-w)/2;s.bottom=s.height-hgt;s.display_width=w;s.display_height=hgt;
    }
    validate_heif_direct_geometry(p,s);
    auto color=resolve_heif_color(coded.sps.vui,p.nclx);
    auto im=render_heif_srgb(reconstruct_hevc_visible(coded),color,bytes,p.icc,workers);
    return apply_heif_transforms(std::move(im),p);
}
HeifWindow take_heif_window(unsigned w,unsigned h,HeifDirectProperties& p){
    // Walk forward once to validate each crop in the coordinate system
    // at its association. Then unwind the transforms on a half-open box.
    std::vector<HeifWindow> origins;
    for(const auto* op:p.transforms){
        if(auto* a=std::get_if<HeifAperture>(op)){
            auto r=heif_window(w,h,*a);
            origins.push_back({r.x,r.y,w,h});
            w=r.width;h=r.height;
        }else if(auto* r=std::get_if<HeifRotation>(op);r&&(r->quarter_turns_ccw&1))
            std::swap(w,h);
    }
    HeifWindow box{0,0,w,h};
    for(auto it=p.transforms.rbegin();it!=p.transforms.rend();++it){
        if(auto* r=std::get_if<HeifRotation>(*it)){
            for(unsigned i=0;i<r->quarter_turns_ccw;++i){
                unsigned x=h-box.y-box.height;
                box.y=box.x;box.x=x;
                std::swap(box.width,box.height);std::swap(w,h);
            }
        }else if(auto* m=std::get_if<HeifMirror>(*it)){
            if(m->axis)box.x=w-box.x-box.width;
            else box.y=h-box.y-box.height;
        }else if(std::holds_alternative<HeifAperture>(**it)){
            const auto parent=origins.back();origins.pop_back();
            box.x+=parent.x;box.y+=parent.y;
            w=parent.width;h=parent.height;
        }
    }
    std::erase_if(p.transforms,[](auto* op){return std::holds_alternative<HeifAperture>(*op);});
    return box;
}
Image apply_heif_transforms(Image im,const HeifDirectProperties& p){
    for(auto* v:p.transforms){
        if(auto* q=std::get_if<HeifAperture>(v))im=heif_crop(std::move(im),*q);
        else if(auto* q=std::get_if<HeifRotation>(v))im=heif_rotate(std::move(im),*q);
        else if(auto* q=std::get_if<HeifMirror>(v))im=heif_mirror(std::move(im),*q);
    }
    return im;
}
Image decode_heif_direct_primary(std::span<const std::uint8_t> bytes){
    const auto h=parse_heif_typed(bytes);
    return decode_heif_direct(bytes,h,h.graph.items.primary_id);
}
} // namespace cpv
