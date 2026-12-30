#include "bmff.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
constexpr std::size_t max_input=256u*1024u*1024u,max_boxes=65536,max_brands=4096;
[[noreturn]] void fail(const char* what){throw std::runtime_error(what);}
std::uint64_t be(Bytes b,std::size_t pos,unsigned n){
    if(n>8||pos>b.size()||n>b.size()-pos)fail("BMFF integer bounds");
    std::uint64_t v=0;for(unsigned i=0;i<n;++i)v=(v<<8)|b[pos+i];return v;
}
struct Reader {
    Bytes bytes;std::size_t count=0;
    BmffBox next(std::size_t& p,std::size_t end,bool top){
        if(++count>max_boxes||end>bytes.size()||p>end||end-p<8)fail("BMFF box header/count");
        const auto start=p;
        auto size=be(bytes,p,4);const auto type=static_cast<FourCC>(be(bytes,p+4,4));
        p+=8;
        if(size==1){if(end-p<8)fail("BMFF largesize");size=be(bytes,p,8);p+=8;}
        else if(size==0){if(!top)fail("BMFF nested size zero");size=end-start;}
        BmffBox box;box.type=type;box.offset=start;
        if(type==fourcc('u','u','i','d')){
            if(end-p<16)fail("BMFF UUID header");
            std::array<std::uint8_t,16> id{};
            std::copy_n(bytes.data()+p,16,id.data());box.user_type=id;p+=16;
        }
        const auto header=p-start;
        if(size<header||size>end-start)fail("BMFF box size");
        box.size=static_cast<std::size_t>(size);box.payload_offset=p;
        box.payload_size=box.size-header;p=start+box.size;return box;
    }
};
void brand(BmffFile& out,FourCC b){
    switch(b){
    case fourcc('h','e','i','c'):case fourcc('h','e','i','x'):
    case fourcc('h','e','i','m'):case fourcc('h','e','i','s'):
        out.hevc_brand=true;break;
    case fourcc('h','e','v','c'):case fourcc('h','e','v','x'):
    case fourcc('h','e','v','m'):case fourcc('h','e','v','s'):
        out.hevc_brand=true;out.sequence_brand=true;break;
    case fourcc('a','v','i','f'):out.av1_brand=true;break;
    case fourcc('a','v','i','s'):out.av1_brand=true;out.sequence_brand=true;break;
    case fourcc('m','s','f','1'):out.heif_brand=true;out.sequence_brand=true;break;
    case fourcc('m','i','f','1'):case fourcc('m','i','f','2'):
    case fourcc('m','i','f','3'):out.heif_brand=true;break;
    default:break;
    }
}
}
Bytes first_avif_file(Bytes bytes){
    if(bytes.size()<48||bytes.size()>max_input||be(bytes,8,4)!=fourcc('a','v','i','f'))return bytes;
    // Recognise only consecutive ftyp/meta/mdat triples on box boundaries.
    // Neither compressed payloads nor embedded signatures are searched.
    // The full parser still checks the isolated file, including all extents.
    Reader reader{bytes};
    std::size_t pos=0,first=0;
    while(pos<bytes.size()){
        const auto type=reader.next(pos,bytes.size(),true);
        if(type.type!=fourcc('f','t','y','p')||type.payload_size<8||
           type.payload_size%4||type.payload_size>8+4*max_brands||
           be(bytes,type.payload_offset,4)!=fourcc('a','v','i','f'))return bytes;
        for(std::size_t j=8;j<type.payload_size;j+=4){
            auto b=be(bytes,type.payload_offset+j,4);
            if(b==fourcc('a','v','i','s')||b==fourcc('m','s','f','1'))return bytes;
        }
        if(pos==bytes.size())return bytes;
        const auto meta=reader.next(pos,bytes.size(),true);
        if(meta.type!=fourcc('m','e','t','a')||meta.payload_size<4||pos==bytes.size())return bytes;
        const auto data=reader.next(pos,bytes.size(),true);
        if(data.type!=fourcc('m','d','a','t')||!data.payload_size)return bytes;
        if(!first)first=pos;
    }
    return bytes.first(first);
}
BmffFile parse_bmff(Bytes bytes){
    if(bytes.size()>max_input)fail("BMFF input budget");
    Reader reader{bytes};BmffFile out;bool found_ftyp=false;
    std::size_t p=0;
    while(p<bytes.size()){
        auto b=reader.next(p,bytes.size(),true);
        if(b.type==fourcc('f','t','y','p')){
            if(found_ftyp||b.payload_size<8||(b.payload_size-8)%4||
                (b.payload_size-8)/4>max_brands)fail("BMFF ftyp shape/count");
            found_ftyp=true;
            out.major_brand=static_cast<FourCC>(be(bytes,b.payload_offset,4));
            out.minor_version=static_cast<std::uint32_t>(be(bytes,b.payload_offset+4,4));
            brand(out,out.major_brand);
            for(std::size_t i=8;i<b.payload_size;i+=4){
                auto value=static_cast<FourCC>(be(bytes,b.payload_offset+i,4));
                out.compatible_brands.push_back(value);brand(out,value);
            }
        }else if(b.type==fourcc('m','e','t','a')){
            if(out.meta||b.payload_size<4||be(bytes,b.payload_offset,4)!=0)fail("BMFF meta fullbox");
            out.meta=b;auto q=b.payload_offset+4;const auto end=b.offset+b.size;
            while(q<end)out.meta_children.push_back(reader.next(q,end,false));
        }
        out.top.push_back(b);
    }
    if(!found_ftyp)fail("BMFF missing ftyp");
    if(out.major_brand==fourcc('m','i','f','3')&&out.minor_version==fourcc('a','v','i','f'))
        out.av1_brand=true;
    out.heif_brand=out.heif_brand||out.hevc_brand||out.av1_brand;
    return out;
}
}
