#include "heif_properties.hpp"
#include <algorithm>
#include <stdexcept>
#include <set>
#include <utility>
namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
constexpr std::size_t max_properties=32767,max_entries=65536,max_refs=65536,max_boxes=65536;
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
struct Cursor{
    Bytes b;std::size_t p{};
    std::size_t left()const{return b.size()-p;}
    std::uint64_t read(unsigned n){
        if(n>8||n>left())fail("HEIF property field bounds");
        std::uint64_t v=0;while(n--)v=(v<<8)|b[p++];return v;
    }
    void done()const{if(left())fail("HEIF property trailing data");}
};
Bytes payload(Bytes bytes,const BmffBox& b){return bytes.subspan(b.payload_offset,b.payload_size);}
struct Reader{
    Bytes bytes;std::size_t count{};
    BmffBox next(std::size_t& pos,std::size_t end){
        if(++count>max_boxes||end>bytes.size()||pos>end||end-pos<8)fail("HEIF nested box bounds/count");
        const auto start=pos;Cursor c{bytes.subspan(pos,end-pos)};
        auto size=c.read(4);BmffBox b;b.type=static_cast<FourCC>(c.read(4));b.offset=start;
        if(size==1)size=c.read(8);
        if(b.type==fourcc('u','u','i','d')){
            std::array<std::uint8_t,16> id{};for(auto& v:id)v=static_cast<std::uint8_t>(c.read(1));b.user_type=id;
        }
        if(size<c.p||size>end-start)fail("HEIF nested box size");
        b.size=static_cast<std::size_t>(size);b.payload_offset=start+c.p;b.payload_size=b.size-c.p;
        pos=start+b.size;return b;
    }
};
}
HeifProperties parse_heif_properties(Bytes bytes,std::size_t stream_size){
    HeifProperties out;out.items=parse_heif_items(bytes,stream_size);
    const auto bmff=parse_bmff(bytes);
    const BmffBox *iprp=nullptr,*iref=nullptr;
    for(const auto& b:bmff.meta_children){
        BmffBox const** slot=nullptr;
        if(b.type==fourcc('i','p','r','p'))slot=&iprp;
        if(b.type==fourcc('i','r','e','f'))slot=&iref;
        if(slot){if(*slot)fail("HEIF duplicate property/reference box");*slot=&b;}
    }
    Reader reader{bytes};
    // Group IDs can also own ipma entries. Keep group metadata separate
    // from the decoded item graph, while checking its references and size.
    std::set<std::uint32_t> album;
    for(const auto& box:bmff.meta_children)if(!bmff.av1_brand&&bmff.hevc_brand&&box.type==fourcc('g','r','p','l')){
        auto pos=box.payload_offset;const auto end=box.offset+box.size;
        while(pos<end){
            auto group=reader.next(pos,end);
            if(group.type!=fourcc('a','l','b','c'))continue;
            Cursor c{payload(bytes,group)};
            if(c.read(4)!=0)continue;
            auto id=static_cast<std::uint32_t>(c.read(4));
            auto n=c.read(4);
            if(!id||out.items.find(id)||!album.insert(id).second||n>max_entries)fail("HEIF album");
            while(n--)if(!out.items.find(static_cast<std::uint32_t>(c.read(4))))fail("HEIF album member");
            c.done();
        }
    }
    if(iprp){
        std::vector<BmffBox> tables;bool container=false;
        auto pos=iprp->payload_offset;const auto end=iprp->offset+iprp->size;
        while(pos<end){
            auto b=reader.next(pos,end);
            if(b.type==fourcc('i','p','c','o')){
                if(container||!tables.empty())fail("HEIF ipco order/count");
                container=true;auto p=b.payload_offset;const auto e=b.offset+b.size;
                while(p<e){
                    if(out.properties.size()>=max_properties)fail("HEIF property count");
                    out.properties.push_back(reader.next(p,e));
                }
            }else if(b.type==fourcc('i','p','m','a')){
                if(!container||tables.size()>=4)fail("HEIF ipma order/count");
                tables.push_back(b);
            }
        }
        if(!container||tables.empty())fail("HEIF incomplete iprp");
        // Some writers split ipma across boxes with identical flags.
        // Accept disjoint item lists only, retaining the global association cap.
        std::set<std::uint32_t> associated;
        for(const auto& b:tables){
            Cursor c{payload(bytes,b)};const auto full=c.read(4);
            const auto version=full>>24,flags=full&0xffffffu;
            if(version>1||flags>1)fail("HEIF ipma version/flags");
            const auto count=c.read(4);if(count>out.items.items.size()+album.size())fail("HEIF ipma count");
            std::uint32_t previous=0;
            for(std::uint64_t n=0;n<count;++n){
                const auto id=static_cast<std::uint32_t>(c.read(version?4:2));
                if(id<=previous||(!out.items.find(id)&&!album.contains(id))||!associated.insert(id).second)fail("HEIF ipma item ID/order");
                previous=id;
                const auto num=c.read(1);if(num>max_entries-out.associations.size())fail("HEIF association budget");
                const unsigned mask=flags?0x8000u:0x80u;
                for(std::uint64_t j=0;j<num;++j){
                    const auto v=static_cast<unsigned>(c.read(flags?2:1));const auto index=v&(mask-1);
                    const bool essential=(v&mask)!=0;
                    if(index>out.properties.size()||(!index&&essential))fail("HEIF property index");
                    if(album.contains(id))continue;
                    out.associations.push_back({id,static_cast<std::uint16_t>(index),essential});
                }
            }
            c.done();
        }
    }
    if(iref){
        Cursor h{payload(bytes,*iref)};auto full=h.read(4);if(full!=0&&full!=0x01000000)fail("HEIF iref version/flags");
        const unsigned idw=full?4:2;
        auto pos=iref->payload_offset+4;const auto end=iref->offset+iref->size;
        std::size_t targets=0;
        while(pos<end){
            auto b=reader.next(pos,end);Cursor c{payload(bytes,b)};HeifReference ref;
            ref.type=b.type;ref.from=static_cast<std::uint32_t>(c.read(idw));
            auto n=c.read(2);
            if(!out.items.find(ref.from)||!n||n>max_refs-targets||out.references.size()>=max_refs)fail("HEIF reference source/count");
            targets+=static_cast<std::size_t>(n);ref.to.reserve(static_cast<std::size_t>(n));
            while(n--){auto id=static_cast<std::uint32_t>(c.read(idw));if(!out.items.find(id))fail("HEIF reference target");ref.to.push_back(id);}
            c.done();out.references.push_back(std::move(ref));
        }
    }
    return out;
}
}
