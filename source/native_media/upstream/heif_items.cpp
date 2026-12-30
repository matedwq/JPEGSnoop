#include "heif_items.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
constexpr std::size_t max_items=4096,max_extents=65536,max_string=4096,budget=256u*1024u*1024u;
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
struct Cursor {
    Bytes b;std::size_t p{};
    std::size_t left() const{return b.size()-p;}
    std::uint64_t read(unsigned n){
        if(n>8||n>left())fail("HEIF field bounds");
        std::uint64_t v=0;while(n--)v=(v<<8)|b[p++];return v;
    }
    Bytes take(std::size_t n){if(n>left())fail("HEIF range bounds");auto v=b.subspan(p,n);p+=n;return v;}
    std::string str(){
        auto start=p;
        while(p<b.size()&&b[p]!=0){if(p-start>=max_string)fail("HEIF string budget");++p;}
        if(p==b.size())fail("HEIF unterminated string");
        std::string s(reinterpret_cast<const char*>(b.data()+start),p-start);++p;return s;
    }
    unsigned full(unsigned allowed=0){auto v=read(4);if((v&0xffffffu)&~allowed)fail("HEIF fullbox flags");return unsigned(v>>24);}
    void done(){if(left())fail("HEIF trailing data");}
};
std::uint64_t add(std::uint64_t a,std::uint64_t b){
    if(b>std::numeric_limits<std::uint64_t>::max()-a)fail("HEIF offset overflow");return a+b;
}
Bytes payload(Bytes bytes,const BmffBox& b){return bytes.subspan(b.payload_offset,b.payload_size);}
Bytes infe(Cursor& c){
    const auto start=c.p;auto n=c.read(4);
    if(c.read(4)!=fourcc('i','n','f','e'))fail("HEIF iinf child type");
    if(n==1)n=c.read(8);
    const auto header=c.p-start;
    if(n<header||n>c.b.size()-start)fail("HEIF infe size");
    return c.take(static_cast<std::size_t>(n-header));
}
bool width(unsigned w){return w==0||w==4||w==8;}
}
const HeifItem* HeifItems::find(std::uint32_t id) const noexcept{
    auto i=std::lower_bound(items.begin(),items.end(),id,[](const HeifItem& x,std::uint32_t k){return x.id<k;});
    return i!=items.end()&&i->id==id?&*i:nullptr;
}
HeifItems parse_heif_items(Bytes bytes,std::size_t stream_size){
    // A prefix index may describe external file offsets up to the stream
    // length. Box payloads and idat must still be resident in the prefix.
    if(!stream_size)stream_size=bytes.size();
    if(stream_size<bytes.size()||stream_size>budget)fail("HEIF stream length");
    const auto bmff=parse_bmff(bytes);
    if(!bmff.heif_brand||!bmff.meta)fail("HEIF item container required");
    const BmffBox *pitm=nullptr,*iinf=nullptr,*iloc=nullptr,*idat=nullptr;
    for(const auto& b:bmff.meta_children){
        const BmffBox** slot=nullptr;
        switch(b.type){
        case fourcc('p','i','t','m'):slot=&pitm;break;
        case fourcc('i','i','n','f'):slot=&iinf;break;
        case fourcc('i','l','o','c'):slot=&iloc;break;
        case fourcc('i','d','a','t'):slot=&idat;break;
        default:break;
        }
        if(slot){if(*slot)fail("HEIF duplicate item box");*slot=&b;}
    }
    if(!iinf||!iloc)fail("HEIF missing item box");
    HeifItems out;
    if(pitm){
        Cursor p{payload(bytes,*pitm)};auto pv=p.full();if(pv>1)fail("HEIF pitm version");
        out.primary_id=static_cast<std::uint32_t>(p.read(pv?4:2));p.done();
        if(!out.primary_id)fail("HEIF zero primary ID");
    }
    Cursor info{payload(bytes,*iinf)};auto iv=info.full();if(iv>2)fail("HEIF iinf version");
    auto count=info.read(iv?4:2);if(!count||count>max_items)fail("HEIF item count");
    out.items.reserve(static_cast<std::size_t>(count));
    for(std::uint64_t n=0;n<count;++n){
        Cursor c{infe(info)};HeifItem item;
        auto version=c.full(1);if(version!=2&&version!=3)fail("HEIF infe version unsupported");
        item.hidden=(c.b[3]&1)!=0;
        item.id=static_cast<std::uint32_t>(c.read(version==2?2:4));
        if(!item.id||c.read(2)!=0)fail("HEIF zero ID or protected item");
        item.type=static_cast<FourCC>(c.read(4));item.name=c.str();
        if(item.type==fourcc('m','i','m','e')){item.content_type=c.str();if(c.left())item.content_encoding=c.str();}
        else if(item.type==fourcc('u','r','i',' '))item.uri=c.str();
        c.done();out.items.push_back(std::move(item));
    }
    info.done();
    if(!pitm){
        // Some GPAC AVIS sequences store the first sample as their only
        // picture item without declaring a primary. Never guess among
        // multiple items or use an auxiliary/hidden image as the poster.
        if(!bmff.av1_brand||!bmff.sequence_brand||count!=1||out.items[0].hidden||
           out.items[0].type!=fourcc('a','v','0','1')||
           std::none_of(bmff.top.begin(),bmff.top.end(),[](const auto& box){
               return box.type==fourcc('m','o','o','v');
           }))fail("HEIF missing item box");
        out.primary_id=out.items[0].id;
    }
    std::sort(out.items.begin(),out.items.end(),[](const HeifItem& x,const HeifItem& y){return x.id<y.id;});
    for(std::size_t i=1;i<out.items.size();++i)if(out.items[i-1].id==out.items[i].id)fail("HEIF duplicate item ID");
    Cursor loc{payload(bytes,*iloc)};auto lv=loc.full();if(lv>2)fail("HEIF iloc version");
    unsigned a=unsigned(loc.read(1)),b=unsigned(loc.read(1));
    unsigned os=a>>4,ls=a&15,bs=b>>4,is=b&15;
    if(!width(os)||!width(ls)||!width(bs)||!width(is)||(!lv&&is)||!ls)fail("HEIF iloc field widths unsupported");
    auto locations=loc.read(lv==2?4:2);
    if(!locations||locations>out.items.size())fail("HEIF location count");
    std::size_t extent_count=0,aggregate=0;
    for(std::uint64_t n=0;n<locations;++n){
        auto id=static_cast<std::uint32_t>(loc.read(lv==2?4:2));
        auto i=std::lower_bound(out.items.begin(),out.items.end(),id,[](const HeifItem& x,std::uint32_t k){return x.id<k;});
        if(i==out.items.end()||i->id!=id||i->located)fail("HEIF unknown/duplicate location");
        auto method=lv?loc.read(2):0;
        if(method>1||loc.read(2)!=0)fail("HEIF construction/external reference unsupported");
        if(method==1&&!idat)fail("HEIF missing idat");
        auto base=loc.read(bs),num=loc.read(2);
        if(!num||num>max_extents-extent_count)fail("HEIF extent count");
        extent_count+=static_cast<std::size_t>(num);
        i->method=static_cast<std::uint8_t>(method);i->located=true;i->extents.reserve(static_cast<std::size_t>(num));
        const std::size_t origin=method?idat->payload_offset:0,limit=method?idat->payload_size:stream_size;
        for(std::uint64_t k=0;k<num;++k){
            if(lv&&is)(void)loc.read(is); // index not used for local construction methods
            auto off=add(base,loc.read(os)),len=loc.read(ls);
            // A zero-byte Exif placeholder at EOF has no image data.
            if(!len&&off==limit&&num==1&&!method&&i->id!=out.primary_id&&i->type==fourcc('E','x','i','f')){
                i->located=false;continue;
            }
            if(!len||off>limit||len>limit-off||len>budget-aggregate)fail("HEIF extent range/budget");
            auto size=static_cast<std::size_t>(len);
            aggregate+=size;i->total_size+=size;
            i->extents.push_back({origin+static_cast<std::size_t>(off),size});
        }
    }
    loc.done();
    const auto* primary=out.find(out.primary_id);
    if(!primary||(!primary->located&&primary->type!=fourcc('i','d','e','n'))||primary->hidden)fail("HEIF primary item unavailable");
    return out;
}
}
