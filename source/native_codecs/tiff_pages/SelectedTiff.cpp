#include "tiff.hpp"
#include "tiff_packbits.hpp"
#include "tiff_lzw.hpp"
#include "tiff_predictor.hpp"
#include "tiff_fax.hpp"
#include "deflate.hpp"
#include "jpeg.hpp"
#include <algorithm>
#include <array>
#include <map>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
using View=std::span<const std::uint8_t>;
constexpr std::size_t limit=256u*1024u*1024u;
[[noreturn]] void bad(){throw std::runtime_error("invalid or unsupported TIFF");}
constexpr std::uint8_t reverseBits(std::uint8_t v){
    unsigned x=v;
    x=((x&0x55u)<<1)|((x>>1)&0x55u);
    x=((x&0x33u)<<2)|((x>>2)&0x33u);
    return static_cast<std::uint8_t>((x<<4)|(x>>4));
}
static_assert(reverseBits(0x12)==0x48&&reverseBits(0x80)==1);
struct Reader {
    View b;bool little;
    View at(std::uint64_t p,std::uint64_t n) const {
        if(p>b.size()||n>b.size()-p)bad();
        return b.subspan(static_cast<std::size_t>(p),static_cast<std::size_t>(n));
    }
    std::uint16_t u16(std::uint64_t p) const {
        auto v=at(p,2);
        return static_cast<std::uint16_t>(little?(unsigned(v[0])|(unsigned(v[1])<<8)):(unsigned(v[1])|(unsigned(v[0])<<8)));
    }
    std::uint32_t u32(std::uint64_t p) const {
        auto v=at(p,4);std::uint32_t result=0;
        for(unsigned i=0;i<4;++i)result|=std::uint32_t(v[little?i:3-i])<<(8*i);
        return result;
    }
    std::uint64_t u64(std::uint64_t p) const {
        auto v=at(p,8);std::uint64_t result=0;
        for(unsigned i=0;i<8;++i)result|=std::uint64_t(v[little?i:7-i])<<(8*i);
        return result;
    }
};
struct Entry {unsigned type;std::uint64_t count;std::uint64_t value;};
}
Image decode_tiff_selected(View bytes, std::uint64_t selected_ifd){
    if(bytes.size()<8||bytes.size()>limit)bad();
    const bool little=bytes[0]=='I'&&bytes[1]=='I';
    if(!little&&!(bytes[0]=='M'&&bytes[1]=='M'))bad();
    const Reader r{bytes,little};
    const auto magic=r.u16(2);
    const bool big=magic==43;
    if(magic!=42&&!big)bad();
    if(big&&(r.u16(4)!=8||r.u16(6)!=0))bad();
    const std::uint64_t header=big?16:8, countBytes=big?8:2, entryBytes=big?20:12, fieldBytes=big?8:4;
    const auto ifd=selected_ifd;
    // Accept even IFD offsets for interoperability; all actual ranges
    // are checked with 64-bit arithmetic before converting to span indices.
    if(ifd<header||ifd%2)bad();
    const auto n=big?r.u64(ifd):r.u16(ifd);
    if(!n||n>4096)bad();
    (void)r.at(ifd+countBytes,n*entryBytes+fieldBytes);
    std::map<unsigned,Entry> entries;
    for(std::uint64_t i=0;i<n;++i){
        const auto p=ifd+countBytes+i*entryBytes;
        const auto tag=r.u16(p);
        if(!entries.emplace(tag,Entry{r.u16(p+2),big?r.u64(p+4):r.u32(p+4),p+4+fieldBytes}).second)bad();
    }
    // First IFD only; validate the next directory pointer without following it.
    const auto nextField=ifd+countBytes+n*entryBytes;
    const auto next=big?r.u64(nextField):r.u32(nextField);
    if(next){
        if(next<header||next%2||next==ifd)bad();
        (void)r.at(next,countBytes);
    }
    auto values64=[&](unsigned tag,std::size_t count)->std::vector<std::uint64_t>{
        const auto i=entries.find(tag);
        if(i==entries.end())bad();
        const auto& e=i->second;
        if(!count||e.count!=count||(e.type!=3&&e.type!=4&&!(big&&e.type==16)))bad();
        const std::size_t size=e.type==3?2:e.type==4?4:8;
        if(count>limit/size)bad();
        const auto total=count*size;
        const auto p=total<=fieldBytes?e.value:(big?r.u64(e.value):r.u32(e.value));
        (void)r.at(p,total);
        std::vector<std::uint64_t> v;v.reserve(count);
        for(std::size_t k=0;k<count;++k)v.push_back(size==2?r.u16(p+k*size):size==4?r.u32(p+k*size):r.u64(p+k*size));
        return v;
    };
    auto values=[&](unsigned tag,std::size_t count)->std::vector<std::uint32_t>{
        const auto wide=values64(tag,count);
        std::vector<std::uint32_t> v;v.reserve(count);
        for(auto x:wide){if(x>0xffffffffull)bad();v.push_back(static_cast<std::uint32_t>(x));}
        return v;
    };
    auto scalar=[&](unsigned tag,std::uint32_t fallback,bool required=false){
        if(!entries.contains(tag)){if(required)bad();return fallback;}
        return values(tag,1).front();
    };
    const auto w=scalar(256,0,true),h=scalar(257,0,true);
    if(!w||!h||std::uint64_t(w)*h>limit/4)bad();
    const auto photo=scalar(262,0,true),spp=scalar(277,1);
    const auto compression=scalar(259,1);
    const bool jpeg=compression==7;
    const bool fax=compression==2||compression==3||compression==4;
    const bool cmyk=photo==5;
    if(photo>3&&!cmyk&&!(jpeg&&photo==6))bad();
    if(jpeg&&photo==3)bad();
    const unsigned channels=cmyk?4:photo==2||photo==6?3:1;
    // Conventional four-ink CMYK, not arbitrary separated spot colors.
    if(cmyk&&(scalar(332,1)!=1||scalar(334,4)!=4||entries.contains(333)))bad();
    unsigned alpha=0;
    if(entries.contains(338)){
        if(photo==3||cmyk||spp!=channels+1||entries.at(338).type!=3)bad();
        alpha=values(338,1).front();
        if(alpha!=1&&alpha!=2)bad();
        // Associated WhiteIsZero has ambiguous inversion semantics for
        // our straight BGRA contract; defer rather than guess.
        if(photo==0&&alpha==1)bad();
    }else if(spp!=channels)bad();
    const auto planar=scalar(284,1);
    if(planar!=1&&planar!=2)bad();
    const bool zlibCompression=compression==8||compression==32946;
    const auto predictor=scalar(317,1);
    const auto orientation=scalar(274,1);
    if((compression!=1&&compression!=32773&&compression!=5&&!zlibCompression&&!jpeg&&!fax)||
       orientation<1||orientation>8||(predictor!=1&&predictor!=2))bad();
    const bool tiled=entries.contains(322)||entries.contains(323)||entries.contains(324)||entries.contains(325);
    if(tiled&&(entries.contains(273)||entries.contains(279)||entries.contains(278)))bad();
    const auto depths=entries.contains(258)?values(258,spp):std::vector<std::uint32_t>(spp,1);
    const auto depth=depths.front();
    for(auto bits:depths)if(bits!=depth)bad();
    if(photo==2||cmyk){if(depth!=8&&depth!=16)bad();}
    else if(depth!=1&&depth!=2&&depth!=4&&depth!=8&&!(photo<=1&&depth==16))bad();
    if(alpha&&depth!=8&&depth!=16)bad();
    if(jpeg&&(depth!=8||alpha||predictor!=1||(planar==2&&photo==6)))bad();
    if(fax&&(depth!=1||photo>1||spp!=1||alpha||predictor!=1))bad();
    const auto faxOptions=compression==3?scalar(292,0):compression==4?scalar(293,0):0u;
    if(fax&&(compression==3?(faxOptions&~5u)!=0:faxOptions!=0))bad();
    if(predictor==2&&((depth!=8&&depth!=16)||(compression!=5&&!zlibCompression)))bad();
    // Normalize raw storage bytes before byte-oriented codecs.
    // Fax reads the declared bit order itself; JPEG markers stay unchanged.
    const auto fill=scalar(266,1);
    if(fill!=1&&fill!=2)bad();
    unsigned hsub=1,vsub=1;
    View jpegTables{};
    if(jpeg){
        if(entries.contains(347)){
            const auto& t=entries.at(347);
            if(t.type!=7||t.count<4||t.count>1024u*1024u)bad();
            jpegTables=r.at(t.count<=fieldBytes?t.value:(big?r.u64(t.value):r.u32(t.value)),t.count);
        }
        if(photo==6){
            const auto sub=entries.contains(530)?values(530,2):std::vector<std::uint32_t>{2,2};
            hsub=sub[0];vsub=sub[1];
            if(!((hsub==1&&vsub==1)||(hsub==2&&(vsub==1||vsub==2)))||scalar(531,1)!=1)bad();
            // Support the full-range JFIF-compatible conversion only.
            auto rational=[&](unsigned tag,std::span<const double> expected){
                const auto& t=entries.at(tag);
                if(t.type!=5||t.count!=expected.size())bad();
                const auto size=t.count*8;
                const auto p=size<=fieldBytes?t.value:(big?r.u64(t.value):r.u32(t.value));
                (void)r.at(p,size);
                for(std::size_t i=0;i<expected.size();++i){
                    const auto a=r.u32(p+i*8),b=r.u32(p+i*8+4);
                    if(!b)bad();
                    const auto delta=double(a)/b-expected[i];
                    if(delta< -0.00001||delta>0.00001)bad();
                }
            };
            constexpr std::array<double,3> coeff{0.299,0.587,0.114};
            constexpr std::array<double,6> range{0,255,128,255,128,255};
            if(entries.contains(529))rational(529,coeff);
            if(!entries.contains(532))bad();
            rational(532,range);
        }
    }
    const auto maxSample=(1u<<depth)-1;
    std::vector<std::uint32_t> colors;
    if(photo==3){
        const auto count=3u*(1u<<depth);
        const auto i=entries.find(320);
        if(i==entries.end()||i->second.type!=3)bad();
        colors=values(320,count);
    }
    if(entries.contains(339))for(auto format:values(339,spp))if(format!=1)bad();
    const auto blockWidth=tiled?scalar(322,0,true):w;
    const auto blockHeight=tiled?scalar(323,0,true):scalar(278,0xffffffffu);
    if(!blockWidth||!blockHeight||(tiled&&(blockWidth%16||blockHeight%16)))bad();
    if(jpeg){
        if(tiled&&(blockWidth%(8*hsub)||blockHeight%(8*vsub)))bad();
        if(!tiled&&blockHeight<h&&blockHeight%(8*vsub))bad();
        if(blockWidth>65535||(tiled&&blockHeight>65535))bad();
    }
    const auto rowBytes=jpeg?std::uint64_t(blockWidth)*4:(std::uint64_t(blockWidth)*(planar==2?1:spp)*depth+7)/8;
    if(!rowBytes||rowBytes>limit)bad();
    const std::uint64_t across=(std::uint64_t(w)+blockWidth-1)/blockWidth;
    const std::uint64_t down=(std::uint64_t(h)+blockHeight-1)/blockHeight;
    const unsigned planes=planar==2?spp:1;
    if(across*down>1048576/planes)bad();
    const std::size_t blocks=static_cast<std::size_t>(across*down);
    const auto totalBlocks=blocks*planes;
    const auto offsets=values64(tiled?324:273,totalBlocks),counts=values64(tiled?325:279,totalBlocks);
    auto blockRows=[&](std::size_t i)->std::uint64_t{
        return tiled?blockHeight:std::min<std::uint64_t>(blockHeight,h-(i/across)*blockHeight);
    };
    // Cap padded work as well as actual canvas size; malicious giant edge
    // tiles must not amplify the decoded workload without bound.
    constexpr std::uint64_t workLimit=512ull*1024*1024;
    std::uint64_t work=0,faxWork=0;
    if(fax&&blockWidth>262144)bad();
    for(std::size_t i=0;i<totalBlocks;++i){
        const auto nr=blockRows(i%blocks);
        if(nr>limit/rowBytes||(jpeg&&nr>65535))bad();
        const auto size=rowBytes*nr;
        if(fax){
            constexpr std::uint64_t faxLimit=128ull*1024*1024;
            if(nr>(faxLimit-faxWork)/blockWidth)bad();
            faxWork+=nr*blockWidth;
        }
        if(size>limit/planes||size>workLimit-work)bad();
        work+=size;
        if(compression==1){
            if(counts[i]!=size)bad();
        }else if(!counts[i]||(zlibCompression&&size>pack::limit))bad();
        (void)r.at(offsets[i],counts[i]);
    }
    const bool transpose=orientation>=5;
    Image out{transpose?h:w,transpose?w:h,std::vector<std::uint8_t>(std::size_t(w)*h*4)};
    // Map storage coordinates directly to display coordinates, without a
    // second full-size raster. TIFF orientation is applied exactly once.
    auto pixelAt=[&](std::uint32_t x,std::uint32_t y){
        std::uint32_t dx=x,dy=y;
        switch(orientation){
            case 2:dx=w-1-x;break;
            case 3:dx=w-1-x;dy=h-1-y;break;
            case 4:dy=h-1-y;break;
            case 5:dx=y;dy=x;break;
            case 6:dx=h-1-y;dy=x;break;
            case 7:dx=h-1-y;dy=w-1-x;break;
            case 8:dx=y;dy=w-1-x;break;
            default:break;
        }
        return out.pixels.data()+(std::size_t(dy)*out.width+dx)*4;
    };
    auto scale=[](unsigned sample,unsigned maximum){
        return static_cast<std::uint8_t>((sample*255u+maximum/2)/maximum);
    };
    for(std::size_t s=0;s<blocks;++s){
        const auto x0=static_cast<std::uint32_t>((s%across)*blockWidth);
        const auto y0=static_cast<std::uint32_t>((s/across)*blockHeight);
        const auto nr=blockRows(s);
        const auto visibleRows=std::min<std::uint64_t>(nr,h-y0);
        const auto visibleWidth=std::min(blockWidth,w-x0);
        if(jpeg&&planar==2){
            // Independent monochrome JPEG per sample plane. Keep only one
            // tile/strip group in memory; TIFF determines component order.
            std::array<Image,4> samples;
            for(unsigned p=0;p<planes;++p){
                const auto i=std::size_t(p)*blocks+s;
                try{samples[p]=decode_jpeg_tiff(r.at(offsets[i],counts[i]),jpegTables,blockWidth,static_cast<unsigned>(nr),1,1,1);}
                catch(const std::runtime_error&){bad();}
            }
            for(unsigned yy=0;yy<visibleRows;++yy)for(unsigned x=0;x<visibleWidth;++x){
                const auto pos=(std::size_t(yy)*blockWidth+x)*4;
                auto* d=pixelAt(x0+x,y0+yy);
                auto v=[&](unsigned p){return unsigned(samples[p].pixels[pos]);};
                if(cmyk){
                    const auto k=255-v(3);
                    for(unsigned c=0;c<3;++c)d[2-c]=static_cast<std::uint8_t>(((255-v(c))*k+127)/255);
                }else if(photo==2){
                    for(unsigned c=0;c<3;++c)d[2-c]=static_cast<std::uint8_t>(v(c));
                }else d[0]=d[1]=d[2]=static_cast<std::uint8_t>(photo==0?255-v(0):v(0));
                d[3]=255;
            }
            continue;
        }
        if(jpeg){
            Image im;
            try{im=decode_jpeg_tiff(r.at(offsets[s],counts[s]),jpegTables,blockWidth,static_cast<unsigned>(nr),photo,hsub,vsub);}
            catch(const std::runtime_error&){bad();}
            for(unsigned yy=0;yy<visibleRows;++yy){
                const auto* p=im.pixels.data()+std::size_t(yy)*blockWidth*4;
                if(orientation==1&&photo!=0)std::copy_n(p,std::size_t(visibleWidth)*4,pixelAt(x0,y0+yy));
                else for(unsigned x=0;x<visibleWidth;++x){
                    auto* d=pixelAt(x0+x,y0+yy);
                    std::copy_n(p+std::size_t(x)*4,4,d);
                    if(photo==0)for(unsigned c=0;c<3;++c)d[c]=255-d[c];
                }
            }
            continue;
        }
        std::array<View,4> raw{};
        std::array<std::vector<std::uint8_t>,4> decoded;
        for(unsigned p=0;p<planes;++p){
            const auto i=std::size_t(p)*blocks+s;
            raw[p]=r.at(offsets[i],counts[i]);
            std::vector<std::uint8_t> normalized;
            if(fill==2&&!fax){
                normalized.resize(raw[p].size());
                std::transform(raw[p].begin(),raw[p].end(),normalized.begin(),reverseBits);
                raw[p]=normalized;
            }
            if(fax){
                decoded[p]=decode_tiff_fax(raw[p],blockWidth,static_cast<unsigned>(nr),compression,faxOptions,fill);
                raw[p]=decoded[p];
            }else if(compression==32773){
                decoded[p]=decode_tiff_packbits(raw[p],rowBytes,nr);
                raw[p]=decoded[p];
            }else if(compression==5){
                decoded[p]=decode_tiff_lzw(raw[p],rowBytes*nr);
                raw[p]=decoded[p];
            }else if(zlibCompression){
                try{decoded[p]=deflate::inflate_zlib(raw[p],rowBytes*nr);}
                catch(const std::runtime_error&){bad();}
                raw[p]=decoded[p];
            }else if(fill==2){
                decoded[p]=std::move(normalized);
                raw[p]=decoded[p];
            }
            if(predictor==2)undo_tiff_predictor2(decoded[p],rowBytes,depth,planar==2?1:spp,little);
        }
        for(unsigned yy=0;yy<visibleRows;++yy){
            std::array<View,4> line{};
            for(unsigned p=0;p<planes;++p)
                line[p]=raw[p].subspan(std::size_t(yy)*rowBytes,rowBytes);
            auto sample=[&](unsigned x,unsigned c)->unsigned{
                const auto& bytes=line[planar==2?c:0];
                const auto i=planar==2?std::size_t(x):std::size_t(x)*spp+c;
                if(depth==8)return bytes[i];
                if(depth==16){
                    auto a=unsigned(bytes[2*i]),b=unsigned(bytes[2*i+1]);
                    return little?a|(b<<8):b|(a<<8);
                }
                const auto bit=i*depth;
                unsigned v=0;
                for(unsigned k=0;k<depth;++k){
                    auto pos=bit+k;
                    v=(v<<1)|((bytes[pos/8]>>(7-pos%8))&1u);
                }
                return v;
            };
            for(unsigned x=0;x<visibleWidth;++x){
                auto* d=pixelAt(x0+x,y0+yy);
                const auto a=alpha?sample(x,channels):maxSample;
                auto straight=[&](unsigned v)->unsigned{
                    if(alpha!=1)return v;
                    if(v>a)bad();
                    if(!a)return 0;
                    return static_cast<unsigned>((std::uint64_t(v)*maxSample+a/2)/a);
                };
                if(cmyk){
                    // Unprofiled subtractive conversion, at source precision.
                    // ICC color management is a separate feature.
                    const auto k=maxSample-sample(x,3);
                    auto channel=[&](unsigned c){
                        const auto denominator=std::uint64_t(maxSample)*maxSample;
                        return static_cast<std::uint8_t>((std::uint64_t(maxSample-sample(x,c))*k*255+denominator/2)/denominator);
                    };
                    d[0]=channel(2);d[1]=channel(1);d[2]=channel(0);
                }else if(photo==2){
                    d[0]=scale(straight(sample(x,2)),maxSample);
                    d[1]=scale(straight(sample(x,1)),maxSample);
                    d[2]=scale(straight(sample(x,0)),maxSample);
                }else if(photo==3){
                    auto idx=sample(x,0),size=1u<<depth;
                    d[0]=scale(colors[2*size+idx],65535);
                    d[1]=scale(colors[size+idx],65535);
                    d[2]=scale(colors[idx],65535);
                }else{
                    auto v=sample(x,0);if(photo==0)v=maxSample-v;
                    d[0]=d[1]=d[2]=scale(straight(v),maxSample);
                }
                d[3]=scale(a,maxSample);
            }
        }
    }
    return out;
}
}
