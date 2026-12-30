#include "avif_container.hpp"
#include <algorithm>
#include <set>
namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
[[noreturn]] void bad(const char* s){throw std::runtime_error(s);}
[[noreturn]] void unsupported(const char* s){throw AvifUnsupported(s);}
constexpr std::size_t budget=256u*1024u*1024u;
constexpr FourCC config_type=fourcc('a','v','1','C');
}
Av1Config parse_av1_config(Bytes b){
    if(b.size()<4||b.size()>budget)bad("AVIF av1C record bounds");
    if(b[0]!=0x81)bad("AVIF av1C marker/version");
    Av1Config c;
    c.profile=b[1]>>5;c.level=b[1]&31;
    if(c.profile>2)unsupported("AVIF AV1 profile");
    c.tier=(b[2]&0x80)!=0;
    const bool high=(b[2]&0x40)!=0,twelve=(b[2]&0x20)!=0;
    if(twelve&&(!high||c.profile!=2))bad("AVIF invalid twelve_bit");
    c.depth=twelve?12:high?10:8;
    c.monochrome=(b[2]&0x10)!=0;c.subsampling_x=(b[2]&8)!=0;c.subsampling_y=(b[2]&4)!=0;
    c.chroma_position=b[2]&3;
    if(b[3]&0xe0)bad("AVIF av1C reserved bits");
    c.delay_present=(b[3]&0x10)!=0;c.delay_minus_one=b[3]&15;
    if(!c.delay_present&&c.delay_minus_one)bad("AVIF av1C reserved delay");
    c.obus=parse_av1_obus(b.subspan(4));
    for(std::size_t i=0;i<c.obus.size();++i){
        const auto& o=c.obus[i];
        if(o.type==1&&i!=0)bad("AVIF av1C sequence header order/count");
        if(o.type==1&&!o.payload_size)bad("AVIF empty config sequence header");
        if(o.type==1){
            if(o.payload_size>65536)bad("AVIF config sequence header budget");
            const auto payload=b.subspan(4+o.payload_offset,o.payload_size);
            c.sequence_payload.assign(payload.begin(),payload.end());
        }
    }
    return c;
}
static AvifPrimary parse_coded_item(Bytes b,const HeifProperties& graph,std::uint32_t id,
    bool graph_scope,bool opacity,bool preview=false,bool tiled=false){
    const auto file=parse_bmff(b);
    if(!file.av1_brand||(!graph_scope&&file.sequence_brand)||file.top.empty()||file.top.front().type!=fourcc('f','t','y','p'))
        unsupported("AVIF still brand/first ftyp required");
    const auto* item=graph.items.find(id);
    if(!item||!item->located||(!graph_scope&&item->hidden))bad("AVIF primary unavailable");
    if(item->type!=fourcc('a','v','0','1'))unsupported("AVIF direct av01 primary required");
    AvifPrimary out;out.id=item->id;
    bool config=false,spatial=false,pixi=false,hasPoint=false,hasSelector=false;
    unsigned selected=65535;
    Bytes index;
    std::set<std::uint16_t> seen;
    std::set<FourCC> color_types,transform_types;
    for(const auto& a:graph.associations){
        if(a.item_id!=out.id||!a.property_index)continue;
        if(!seen.insert(a.property_index).second)bad("AVIF duplicate primary property association");
        const auto& box=graph.properties.at(a.property_index-1);
        if(box.type==config_type){
            if(config)bad("AVIF duplicate av1C");
            config=true;
            auto payload=b.subspan(box.payload_offset,box.payload_size);
            // Older writers include a zero length temporal delimiter in configOBUs.
            if(graph_scope&&payload.size()>6&&payload[4]==0x12&&!payload[5]&&payload[6]==0x0a){
                if(payload.size()>65550)bad("AVIF legacy config size");
                std::vector<std::uint8_t> normalized(payload.begin(),payload.end());
                normalized.erase(normalized.begin()+4,normalized.begin()+6);
                out.config=parse_av1_config(normalized);
            }else out.config=parse_av1_config(payload);
            continue;
        }
        const auto type=box.type;
        if(preview&&type==fourcc('a','1','o','p')){
            if(hasPoint||box.payload_size!=1||b[box.payload_offset]>31)bad("AVIF operating point");
            out.operatingPoint=b[box.payload_offset];hasPoint=true;
            continue;
        }
        if(preview&&type==fourcc('l','s','e','l')){
            if(hasSelector||box.payload_size!=2)bad("AVIF layer selector");
            selected=unsigned(b[box.payload_offset])*256+b[box.payload_offset+1];
            if(selected>3&&selected!=65535)bad("AVIF layer identifier");
            hasSelector=true;
            continue;
        }
        if(preview&&type==fourcc('a','1','l','x')){
            if(!index.empty()||!((box.payload_size==7&&!b[box.payload_offset])||
               (box.payload_size==13&&b[box.payload_offset]==1)))bad("AVIF layer index");
            index=b.subspan(box.payload_offset,box.payload_size);
            continue;
        }
        if(type==fourcc('a','1','o','p')||type==fourcc('l','s','e','l')||type==fourcc('a','1','l','x'))
            unsupported("AVIF layer/operating point selection deferred");
        if(graph_scope&&type==fourcc('a','u','x','C')){
            // Syntax only. The image-graph decoder validates the auxiliary
            // type, selected role and all corresponding references.
            (void)parse_heif_property(b,box);continue;
        }
        if(type==fourcc('i','s','p','e')||type==fourcc('p','i','x','i')||type==fourcc('c','o','l','r')||
           type==fourcc('i','r','o','t')||type==fourcc('i','m','i','r')||type==fourcc('c','l','a','p')||
           type==fourcc('p','a','s','p')){
            auto value=parse_heif_property(b,box);
            if(const auto* s=std::get_if<HeifSpatial>(&value)){
                if(spatial)bad("AVIF duplicate ispe");
                spatial=true;out.width=s->width;out.height=s->height;
            }else if(const auto* p=std::get_if<HeifPixelInfo>(&value)){
                if(pixi)bad("AVIF duplicate pixi");
                pixi=true;out.pixel_depths=p->depths;
            }else if(const auto* color=std::get_if<HeifColor>(&value)){
                if(!color_types.insert(color->type).second)bad("AVIF duplicate color type");
                if(!opacity&&a.essential&&color->type!=fourcc('n','c','l','x')&&color->type!=fourcc('r','I','C','C')&&color->type!=fourcc('p','r','o','f'))
                    unsupported("AVIF unknown essential color type");
                out.colors.push_back(*color);
            }else{
                if(!transform_types.insert(type).second)bad("AVIF duplicate transform property");
                out.transforms.push_back(value);
            }
        }else if(a.essential)unsupported("AVIF unknown/unsupported essential property");
    }
    if(!config||!spatial)bad("AVIF missing av1C/ispe");
    if(pixi&&(out.pixel_depths.size()!=(out.config.monochrome?1u:3u)||
       !std::all_of(out.pixel_depths.begin(),out.pixel_depths.end(),[&](auto d){return d==out.config.depth;})))
        bad("AVIF pixi/config disagreement");
    if(std::uint64_t(out.width)*out.height>(tiled?1ull<<30:budget/4))unsupported("AVIF raster budget");
    // The graph provides checked local extents in their declared order.
    // For construction method 0 this subset only admits mdat payload ranges.
    out.extents=item->extents;
    if(!item->total_size||item->total_size>budget)bad("AVIF item data budget");
    out.data.reserve(item->total_size);
    for(const auto& e:item->extents){
        if(e.offset>b.size()||e.size>b.size()-e.offset||e.size>budget-out.data.size())bad("AVIF extent bounds");
        if(item->method==0){
            const bool in_mdat=std::any_of(file.top.begin(),file.top.end(),[&](const BmffBox& box){
                return box.type==fourcc('m','d','a','t')&&e.offset>=box.payload_offset&&
                    e.offset-box.payload_offset<=box.payload_size&&e.size<=box.payload_size-(e.offset-box.payload_offset);
            });
            if(!in_mdat)unsupported("AVIF extent outside mdat");
        }
        const auto part=b.subspan(e.offset,e.size);
        out.data.insert(out.data.end(),part.begin(),part.end());
    }
    if(out.data.size()!=item->total_size)bad("AVIF assembled size");
    out.obus=parse_av1_obus(out.data);
    if(graph_scope && !opacity && !preview && file.sequence_brand && id==graph.items.primary_id){
        // Some movie posters alias the whole first sample, including part
        // of the following picture. The first picture must still pass all
        // header, geometry, tile coverage and entropy checks by itself.
        if(auto end=avif_split_boundary(out.obus);end&&item->extents.size()==1&&
           item->extents.front().offset+item->total_size<b.size()&&
           (b[item->extents.front().offset+item->total_size]>>3)==4){
            out.data.resize(end);
            out.obus=parse_av1_obus(out.data);
        }
    }
    if(preview){
        // a1lx lengths are cumulative boundaries between complete OBUs.
        // Reject inconsistent indices before selecting or decoding a layer.
        if(!index.empty()){
            const unsigned field=index[0]?4:2;
            size_t end=0;
            bool last=false;
            for(unsigned pos=1;pos<index.size();pos+=field){
                unsigned bytes=0;
                for(unsigned k=0;k<field;++k)bytes=bytes*256+index[pos+k];
                if(!bytes){last=true;continue;}
                if(last||bytes>out.data.size()-end)bad("AVIF layer length");
                end+=bytes;
                if(end!=out.data.size()&&std::ranges::none_of(out.obus,[&](auto o){return o.offset==end;}))
                    bad("AVIF partial layer boundary");
            }
        }
        auto seq=std::ranges::find_if(out.obus,[](auto o){return o.type==1;});
        if(seq==out.obus.end())bad("AVIF missing sequence");
        const auto s=av1_layer_sequence(Bytes(out.data).subspan(seq->payload_offset,seq->payload_size),
                                        out.operatingPoint,0,0);
        unsigned layers=0;
        for(const auto& o:out.obus)if(o.type==6||o.type==3){
            if(o.spatial_id>3)bad("AVIF layer index");
            layers|=1u<<o.spatial_id;
        }
        if(s.operating_mask)layers&=s.operating_mask>>8;
        if(!(layers&1)||(selected!=65535&&!(layers&(1u<<selected))))bad("AVIF unavailable layer");
        if(selected==65535){
            selected=3;
            while(!(layers&(1u<<selected)))--selected;
        }
        auto enhancement=out.obus.end();
        size_t end=out.data.size();
        unsigned spatial=0;
        bool split=false;
        for(auto it=out.obus.begin();it!=out.obus.end();++it){
            if(it->type==15||it->type==5||it->type==2)continue;
            if(!it->spatial_id&&!spatial)continue;
            if(it->spatial_id>selected){end=it->offset;break;}
            if(it->temporal_id)unsupported("AVIF mixed temporal enhancement");
            if(it->type==4&&split&&it->spatial_id==spatial)continue;
            if((it->type!=6&&it->type!=3)||it->spatial_id!=spatial+1)
                unsupported("AVIF spatial layer layout");
            if(!spatial)enhancement=it;
            ++spatial;
            split=it->type==3;
        }
        if(spatial!=selected)bad("AVIF layer ordering");
        if(spatial){
            out.enhancement.assign(out.data.begin()+enhancement->offset,out.data.begin()+end);
            end=enhancement->offset;
            out.base_preview=true;
        }
        if(end!=out.data.size()){
            out.data.resize(end);
            out.obus=parse_av1_obus(out.data);
        }
    }
    unsigned sequence=0;bool frame=false;
    for(const auto& o:out.obus){
        if(o.type==1){if(!o.payload_size||frame)bad("AVIF sequence header empty/after frame");++sequence;}
        if(o.type==3||o.type==6){if(!o.payload_size)bad("AVIF empty frame/header");frame=true;}
        if(o.spatial_id||o.temporal_id)unsupported("AVIF layered/temporal OBU deferred");
    }
    if(sequence!=1||!frame)bad("AVIF requires one sequence header and frame framing");
    return out;
}

std::size_t avif_split_boundary(std::span<const Av1Obu> units){
    bool header=false,tiles=false,padded=false;
    for(std::size_t i=0;i<units.size();++i){
        const auto& u=units[i];
        if(u.temporal_id||u.spatial_id)return 0;
        if(u.type==3){
            if(header){
                if(!padded||!u.payload_size||i+1==units.size())return 0;
                for(const auto& tail:units.subspan(i+1))
                    if(tail.type!=4||tail.temporal_id||tail.spatial_id||!tail.payload_size)return 0;
                return u.offset;
            }
            header=true;
        }else if(u.type==4 && header && !padded)tiles=true;
        else if(u.type==15 && tiles)padded=true;
        else if(header || u.type==6)return 0;
    }
    return 0;
}
AvifPrimary parse_avif_item(Bytes b,const HeifProperties& graph,std::uint32_t id,bool opacity,bool preview){
    return parse_coded_item(b,graph,id,true,opacity,preview);
}
AvifPrimary parse_avif_large_primary(Bytes b){
    auto graph=parse_heif_properties(b);
    auto out=parse_coded_item(b,graph,graph.items.primary_id,false,false,false,true);
    if(std::uint64_t(out.width)*out.height<=budget/4)unsupported("AVIF normal raster scope");
    return out;
}
AvifPrimary parse_avif_primary(Bytes b){
    const auto file=parse_bmff(b);
    if(!file.av1_brand||file.sequence_brand||file.top.empty()||file.top.front().type!=fourcc('f','t','y','p'))
        unsupported("AVIF still brand/first ftyp required");
    const auto graph=parse_heif_properties(b);
    return parse_coded_item(b,graph,graph.items.primary_id,false,false);
}

void validate_avif_direct_headers(const AvifPrimary& p,const Av1Sequence& s,const Av1FramePrefix& f){
    const auto& c=p.config;
    // seq_level_idx 31 does not assert a level. Old still encoders
    // sometimes wrote a concrete decoder level into av1C in this case.
    const bool unspecified=s.still_picture&&s.level==31&&c.level<=23;
    // chroma_sample_position is not signalled in a 4:4:4
    // sequence. Some writers still set its av1C hint. It cannot move
    // samples on full-resolution colour planes.
    const bool fullChroma=!s.mono&&!s.sx&&!s.sy&&!s.chroma_position&&c.chroma_position<=2;
    if(c.profile!=s.profile||(c.level!=s.level&&!unspecified)||c.tier!=bool(s.tier)||c.depth!=s.depth||
       c.monochrome!=bool(s.mono)||c.subsampling_x!=bool(s.sx)||c.subsampling_y!=bool(s.sy)||
       (c.chroma_position!=s.chroma_position&&!fullChroma))
        bad("AVIF av1C/sequence format disagreement");
    // AV1 chroma location 3 is reserved; do not admit it for rendering.
    if(s.chroma_position>2)bad("AVIF reserved chroma position");
    if(!f.upscaled_width||!f.width||!f.height||f.width>f.upscaled_width||
       f.upscaled_width>s.max_width||f.height>s.max_height)
        bad("AVIF invalid frame geometry");
    if(p.width!=f.upscaled_width||p.height!=f.height)
        bad("AVIF ispe/visible frame geometry disagreement");
    if((f.render_width!=f.upscaled_width||f.render_height!=f.height)&&
       !(p.base_preview&&f.render_width%p.width==0&&f.render_width/p.width<=8&&
         f.render_width/p.width*p.height==f.render_height))
        unsupported("AVIF render-size scaling deferred");
    if(!p.pixel_depths.empty()&&(p.pixel_depths.size()!=(s.mono?1u:3u)||
       !std::all_of(p.pixel_depths.begin(),p.pixel_depths.end(),[&](auto d){return d==s.depth;})))
        bad("AVIF pixi/sequence format disagreement");
}
AvifDirectHeaders inspect_avif_direct_headers(const AvifPrimary& p){
    const Bytes data(p.data);
    // Reindex to make the API safe even when handed a caller-constructed primary.
    const auto obus=parse_av1_obus(data);
    const Av1Obu* seq=nullptr;const Av1Obu* frame=nullptr;
    for(const auto& o:obus){
        if(o.temporal_id||o.spatial_id)unsupported("AVIF layered direct header deferred");
        if(o.type==1){if(seq||frame)bad("AVIF direct sequence order/count");seq=&o;}
        if(o.type==3||o.type==6){if(!seq||frame)bad("AVIF direct frame order/count");frame=&o;}
    }
    if(!seq||!frame)bad("AVIF direct sequence/frame required");
    const auto payload=data.subspan(seq->payload_offset,seq->payload_size);
    if(!p.config.sequence_payload.empty()&&
       !std::equal(payload.begin(),payload.end(),p.config.sequence_payload.begin(),p.config.sequence_payload.end()))
        unsupported("AVIF nonidentical config sequence header deferred");
    try{
        AvifDirectHeaders h;
        h.sequence=parse_av1_sequence(payload);
        h.frame=parse_av1_frame_prefix(data.subspan(frame->payload_offset,frame->payload_size),h.sequence);
        validate_avif_direct_headers(p,h.sequence,h.frame);
        return h;
    }catch(const Av1SequenceUnsupported& e){throw AvifUnsupported(e.what());}
     catch(const Av1FrameUnsupported& e){throw AvifUnsupported(e.what());}
}
}
