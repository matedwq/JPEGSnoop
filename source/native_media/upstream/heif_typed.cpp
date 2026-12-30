#include "hevc_parameters.hpp"
#include <algorithm>
#include "heif_typed.hpp"
#include <bit>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
constexpr std::size_t budget=256u*1024u*1024u;
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
struct Cursor{
    Bytes b;std::size_t origin{},p{};
    std::size_t left()const{return b.size()-p;}
    std::uint64_t read(unsigned n){
        if(n>8||n>left())fail("HEIF typed field bounds");
        std::uint64_t v=0;while(n--)v=(v<<8)|b[p++];return v;
    }
    std::uint8_t u8(){return static_cast<std::uint8_t>(read(1));}
    std::uint16_t u16(){return static_cast<std::uint16_t>(read(2));}
    std::uint32_t u32(){return static_cast<std::uint32_t>(read(4));}
    void full(){if(u32()!=0)fail("HEIF typed fullbox version/flags");}
    HeifExtent range(std::size_t n){if(n>left())fail("HEIF typed range");HeifExtent r{origin+p,n};p+=n;return r;}
    void done(){if(left())fail("HEIF typed trailing bytes");}
};
HevcConfig config(Cursor& c){
    if(c.u8()!=1)fail("HEVC config version");
    HevcConfig h;auto p=c.u8();h.profile_space=p>>6;h.tier=(p&32)!=0;h.profile_idc=p&31;
    h.compatibility=c.u32();h.constraints=c.read(6);h.level_idc=c.u8();
    auto seg=c.u16();if((seg&0xf000)!=0xf000)fail("HEVC config segmentation reserved");h.min_spatial_segmentation=seg&0xfff;
    auto par=c.u8(),ch=c.u8(),l=c.u8(),d=c.u8();
    if((par&0xfc)!=0xfc||(ch&0xfc)!=0xfc||(l&0xf8)!=0xf8||(d&0xf8)!=0xf8)fail("HEVC config reserved bits");
    h.parallelism=par&3;h.chroma_format=ch&3;h.luma_depth=8+(l&7);h.chroma_depth=8+(d&7);
    h.average_frame_rate=c.u16();auto f=c.u8();h.constant_frame_rate=f>>6;h.temporal_layers=(f>>3)&7;
    h.temporal_nested=(f&4)!=0;h.length_bytes=1+(f&3);
    if(h.length_bytes==3)fail("HEVC NAL length width unsupported");
    const auto n=c.u8();std::array<bool,64> seen{};std::size_t count=0;
    // Some libheif writers set bit 6 uniformly on the incomplete VPS,
    // SPS and PPS arrays. Accept only that consistent three-array form.
    const bool legacy=n==3&&c.left()&&c.b[c.p]==0x60;
    for(unsigned j=0;j<n;++j){
        auto a=c.u8();HevcNalArray ar;ar.complete=(a&128)!=0;ar.type=a&63;
        if((legacy?a!=0x60+j:(a&64)!=0)||seen[ar.type])fail("HEVC config array reserved/duplicate");
        seen[ar.type]=true;
        auto num=c.u16();if(num>65536-count)fail("HEVC config NAL count");count+=num;
        ar.units.reserve(num);
        for(unsigned k=0;k<num;++k){
            auto size=c.u16();if(size<2||size>c.left())fail("HEVC config NAL size");
            auto x=c.b[c.p],y=c.b[c.p+1];
            if((x&128)||((x>>1)&63)!=ar.type||!(y&7))fail("HEVC config NAL header");
            ar.units.push_back(c.range(size));
        }
        h.arrays.push_back(std::move(ar));
    }
    c.done();return h;
}
}
static HeifValue property(Bytes bytes,const BmffBox& box,bool display){
    if(bytes.size()>budget||box.payload_offset>bytes.size()||box.payload_size>bytes.size()-box.payload_offset)fail("HEIF property payload bounds");
    Cursor c{bytes.subspan(box.payload_offset,box.payload_size),box.payload_offset};
    switch(box.type){
    case fourcc('i','s','p','e'):{
        c.full();HeifSpatial x{c.u32(),c.u32()};c.done();
        if(!x.width||!x.height)fail("HEIF ispe dimensions");return x;
    }
    case fourcc('p','i','x','i'):{
        const auto flags=c.u32();
        if(flags>1)fail("HEIF pixi version/flags");
        const auto n=c.u8();if(!n)fail("HEIF pixi channels");HeifPixelInfo x;
        for(unsigned i=0;i<n;++i){
            const auto d=c.u8();if(!d)fail("HEIF pixi depth");x.depths.push_back(d);
        }
        if(flags){
            // Extended pixi with unsigned integer components and no
            // channel labels. The coded sequence still defines sampling.
            for(unsigned i=0;i<n;++i){
                const auto type=c.u8();
                if(type!=0&&type!=2)fail("HEIF pixi component type");
                if(type==2)c.u8();
            }
        }
        c.done();return x;
    }
    case fourcc('i','r','o','t'):{auto a=c.u8();c.done();if(a>3)fail("HEIF irot reserved");return HeifRotation{a};}
    case fourcc('i','m','i','r'):{auto a=c.u8();c.done();if(a>1)fail("HEIF imir reserved");return HeifMirror{a};}
    case fourcc('c','l','a','p'):{
        HeifAperture x;
        x.width_n=c.u32();x.width_d=c.u32();x.height_n=c.u32();x.height_d=c.u32();
        x.horizontal_n=std::bit_cast<std::int32_t>(c.u32());x.horizontal_d=c.u32();
        x.vertical_n=std::bit_cast<std::int32_t>(c.u32());x.vertical_d=c.u32();c.done();
        if(!x.width_n||!x.height_n||!x.width_d||!x.height_d||!x.horizontal_d||!x.vertical_d)fail("HEIF clap rational");return x;
    }
    case fourcc('p','a','s','p'):{
        HeifAspect x{c.u32(),c.u32()};c.done();if(!x.horizontal||!x.vertical)fail("HEIF pasp ratio");return x;
    }
    case fourcc('c','o','l','r'):{
        HeifColor x;x.type=c.u32();
        if(x.type==fourcc('n','c','l','x')){
            x.primaries=c.u16();x.transfer=c.u16();x.matrix=c.u16();auto f=c.u8();
            if(f&127)fail("HEIF nclx reserved");x.full_range=(f&128)!=0;c.done();
        }else{
            // Empty optional ICC records carry no colour information. The
            // property selector still rejects essential empty profiles.
            if(!display&&(x.type==fourcc('r','I','C','C')||x.type==fourcc('p','r','o','f'))&&!c.left())fail("HEIF empty ICC");
            x.profile=c.range(c.left());
        }
        return x;
    }
    case fourcc('a','u','x','C'):{
        c.full();HeifAux x;
        while(c.left()&&c.b[c.p]){if(x.type.size()>=4096)fail("HEIF aux type budget");x.type.push_back(static_cast<char>(c.u8()));}
        if(x.type.empty()||c.u8()!=0)fail("HEIF aux type");
        x.subtype=c.range(c.left());return x;
    }
    case fourcc('h','v','c','C'):return config(c);
    default:return std::monostate{};
    }
}
HeifValue parse_heif_property(Bytes bytes,const BmffBox& box){
    return property(bytes,box,false);
}
static HeifTyped parse(Bytes bytes,std::size_t stream_size,bool display){
    HeifTyped t;t.graph=parse_heif_properties(bytes,stream_size);
    t.values.reserve(t.graph.properties.size());
    std::size_t nal_count=0;
    for(const auto& b:t.graph.properties){
        auto v=property(bytes,b,display);
        if(const auto* c=std::get_if<HevcConfig>(&v))
            for(const auto& a:c->arrays){if(a.units.size()>65536-nal_count)fail("HEIF aggregate NAL budget");nal_count+=a.units.size();}
        t.values.push_back(std::move(v));
    }
    return t;
}
HeifTyped parse_heif_typed(Bytes bytes,std::size_t stream_size){
    return parse(bytes,stream_size,false);
}
HeifTyped parse_heif_for_display(Bytes bytes,std::size_t stream_size){
    // mif3 compact HEIC, small dimensions, one 8-bit 4:2:0 image,
    // explicit hvcC, no metadata, auxiliary planes or transforms.
    if(bytes.size()>=16&&bytes[8]=='m'&&bytes[9]=='i'&&bytes[10]=='f'&&bytes[11]=='3'&&
       bytes[12]=='h'&&bytes[13]=='e'&&bytes[14]=='i'&&bytes[15]=='c'){
        const auto file=parse_bmff(bytes);
        if(file.top.size()==2&&file.top[1].type==fourcc('m','i','n','i')){
            const auto& box=file.top[1];
            const auto b=bytes.subspan(box.payload_offset,box.payload_size);
            if(b.size()<8||b[0]!=8||b[1]!=8||(b[2]&128)==0||(b[3]&1)||b[4]!=16||(b[7]&1))
                fail("HEIF mini layout");
            const std::size_t n=b[5],size=1u+128u*b[6]+(b[7]>>1);
            if(!n||8+n+size!=b.size())fail("HEIF mini lengths");
            const auto offset=box.payload_offset+8;
            BmffBox boxConfig{fourcc('h','v','c','C'),offset,n,offset,n,{}};
            HeifTyped compact;
            compact.graph.properties={boxConfig,BmffBox{}};
            compact.values={property(bytes,boxConfig,true),HeifSpatial{1u+(b[2]&127u),1u+(b[3]>>1)}};
            compact.graph.associations={{1,1,true},{1,2,false}};
            compact.graph.items.primary_id=1;
            auto& image=compact.graph.items.items.emplace_back();
            image.id=1;image.located=true;image.type=fourcc('h','v','c','1');
            image.total_size=size;image.extents.push_back({offset+n,size});
            return compact;
        }
    }
    auto t=parse(bytes,stream_size,true);
    auto& graph=t.graph;
    auto& id=graph.items.primary_id;
    // Some writers include the four zero bytes at the start of
    // the following Exif item in the HEVC sample's declared length.
    auto& items=graph.items.items;
    auto primary=std::find_if(items.begin(),items.end(),[&](const auto& item){return item.id==id;});
    if(primary->type==fourcc('h','v','c','1')&&primary->extents.size()==1&&primary->total_size>8){
        auto& e=primary->extents.front();
        const auto end=e.offset+e.size;
        if(end<=bytes.size()&&std::all_of(bytes.data()+end-4,bytes.data()+end,[](auto x){return !x;})){
            for(const auto& x:items)if(x.type==fourcc('E','x','i','f')&&x.extents.size()==1&&
                x.extents.front().offset==end-4&&x.total_size>4){
                primary->total_size-=4;e.size-=4;break;
            }
        }
    }
    // An identity item carries no samples. Resolve its single input and
    // append each item's local transforms in source-to-display order.
    std::vector<std::uint32_t> chain;
    while(graph.items.find(id)->type==fourcc('i','d','e','n')){
        if(chain.size()>=8||std::find(chain.begin(),chain.end(),id)!=chain.end())fail("HEIF identity chain");
        chain.push_back(id);
        std::uint32_t source=0;
        for(const auto& r:graph.references){
            if(r.type==fourcc('d','i','m','g')&&r.from==id){
                if(source||r.to.size()!=1)fail("HEIF identity dependency");
                source=r.to.front();
            }
            if((r.type==fourcc('a','u','x','l')||r.type==fourcc('p','r','e','m'))&&
               (r.from==id||std::find(r.to.begin(),r.to.end(),id)!=r.to.end()))fail("HEIF identity auxiliary");
        }
        if(!source)fail("HEIF missing identity input");
        id=source;
    }
    std::vector<HeifAssociation> transforms;
    for(auto it=chain.rbegin();it!=chain.rend();++it){
        for(auto a:graph.associations)if(a.item_id==*it&&a.property_index){
            const auto& v=t.values[a.property_index-1];
            if(std::holds_alternative<HeifRotation>(v)||std::holds_alternative<HeifMirror>(v)||
               std::holds_alternative<HeifAperture>(v)){
                a.transform_owner=*it;a.item_id=id;transforms.push_back(a);
            }else if(a.essential&&!std::holds_alternative<HeifSpatial>(v))fail("HEIF identity property");
        }
    }
    graph.associations.insert(graph.associations.end(),transforms.begin(),transforms.end());
    // An older encoder may omit ispe. Infer it only for a single
    // unambiguous direct SPS. Normal decode revalidates the geometry.
    if(graph.items.find(id)->type==fourcc('h','v','c','1')&&t.values.size()<65535){
        HevcConfig* config=nullptr;
        bool layered=false,spatial=false;
        for(const auto& a:graph.associations)if(a.item_id==id&&a.property_index){
            auto& v=t.values[a.property_index-1];
            if(graph.properties[a.property_index-1].type==fourcc('l','h','v','C'))layered=true;
            if(std::holds_alternative<HeifSpatial>(v))spatial=true;
            if(auto* q=std::get_if<HevcConfig>(&v))config=q;
        }
        // A layered representation can be a separate item sharing
        // exactly the same sample as the selected hvc1 base image.
        auto input=graph.items.find(id);
        if(input->extents.size()==1)for(const auto& other:items)
            if(other.type==fourcc('l','h','v','1')&&other.extents.size()==1&&
               other.extents.front().offset==input->extents.front().offset&&
               other.total_size==input->total_size)layered=true;
        if(config&&layered)config->separate_layers=true;
        if(spatial)return t;
        const HeifExtent* unit=nullptr;
        if(config)for(const auto& a:config->arrays)if(a.type==33){
            if(unit||a.units.size()!=1)return t;
            unit=&a.units.front();
        }
        if(unit){
            const auto s=parse_hevc_sps_prefix(decode_hevc_nal(bytes.subspan(unit->offset,unit->size)));
            t.values.emplace_back(HeifSpatial{s.display_width,s.display_height});
            graph.properties.emplace_back();
            graph.associations.push_back({id,static_cast<std::uint16_t>(t.values.size()),false});
        }
    }
    return t;
}
}
