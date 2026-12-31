#include "png.hpp"
#include "deflate.hpp"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <stdexcept>
namespace cpv {
namespace deflate {
Bytes damaged_png_bytes(View input,std::size_t limit);
}
namespace {
using pack::View;using pack::Bytes;
[[noreturn]] void bad(){throw std::runtime_error("invalid or unsupported PNG");}
std::uint32_t be32(View b,std::size_t p){
    if(p>b.size()||b.size()-p<4)bad();
    return (std::uint32_t(b[p])<<24)|(std::uint32_t(b[p+1])<<16)|(std::uint32_t(b[p+2])<<8)|b[p+3];
}
constexpr auto kCrcTable = [] {
    std::array<std::uint32_t,256> table{};
    for(std::size_t i=0;i<table.size();++i){
        std::uint32_t c=static_cast<std::uint32_t>(i);
        for(unsigned bit=0;bit<8;++bit)c=(c>>1)^((c&1)?0xedb88320u:0);
        table[i]=c;
    }
    return table;
}();
std::uint32_t crc(View b){
    std::uint32_t c=0xffffffffu;
    for(auto v:b)c=kCrcTable[(c^v)&0xffu]^(c>>8);
    return c^0xffffffffu;
}
unsigned paeth(int a,int b,int c){
    const int p=a+b-c,pa=std::abs(p-a),pb=std::abs(p-b),pc=std::abs(p-c);
    return static_cast<unsigned>(pa<=pb&&pa<=pc?a:pb<=pc?b:c);
}
struct Review {
    std::size_t samples=0;
    std::uint32_t first=0;
    bool varied=false;
    bool missingEnd=false;
};

template<bool review>
Image read_png(View b,Review* evidence){
    constexpr std::array<std::uint8_t,8> sig{137,80,78,71,13,10,26,10};
    if(b.size()<8||b.size()>pack::limit||!std::equal(sig.begin(),sig.end(),b.begin()))bad();
    std::size_t p=8,w=0,h=0,channels=0,filterBpp=0;
    unsigned depth=0,color=0,maximum=0,interlace=0;
    bool header=false,idat=false,closed=false,end=false,palette=false,transparent=false;
    std::array<unsigned,3> transparent_rgb{};
    std::array<std::array<std::uint8_t,4>,256> entries{};
    std::size_t entryCount=0;
    Bytes stream;
    auto word=[](View v,std::size_t i){return (unsigned(v[i])<<8)|v[i+1];};
    while(p<b.size()){
        if(b.size()-p<12)bad();
        std::size_t n=be32(b,p);if(n>b.size()-p-12)bad();
        auto t=be32(b,p+4);auto payload=b.subspan(p+8,n);
        if(crc(b.subspan(p+4,n+4))!=be32(b,p+8+n))bad();
        for(unsigned j=0;j<4;++j){auto c=b[p+4+j];if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')))bad();}
        if(b[p+6]&32)bad();
        if(!header&&t!=0x49484452u)bad();
        if(idat&&t!=0x49444154u)closed=true;
        switch(t){
        case 0x49484452u:
            if(header||n!=13)bad();
            w=be32(payload,0);h=be32(payload,4);depth=payload[8];color=payload[9];
            interlace=payload[12];
            if(!w||!h||payload[10]||payload[11]||interlace>1)bad();
            switch(color){
            case 0:channels=1;if(depth!=1&&depth!=2&&depth!=4&&depth!=8&&depth!=16)bad();break;
            case 2:channels=3;if(depth!=8&&depth!=16)bad();break;
            case 3:channels=1;if(depth!=1&&depth!=2&&depth!=4&&depth!=8)bad();break;
            case 4:channels=2;if(depth!=8&&depth!=16)bad();break;
            case 6:channels=4;if(depth!=8&&depth!=16)bad();break;
            default:bad();
            }
            maximum=(1u<<depth)-1;
            // x64 size_t; PNG dimensions are bounded before products.
            if(w>pack::limit/4||h>pack::limit/(w*4))bad();
            filterBpp=(channels*depth+7)/8;
            header=true;break;
        case 0x504c5445u:
            if(palette||idat||transparent||color==0||color==4||!n||n>768||n%3)bad();
            entryCount=n/3;
            if(color==3&&entryCount>std::size_t(maximum)+1)bad();
            for(std::size_t i=0;i<entryCount;++i)entries[i]={payload[3*i+2],payload[3*i+1],payload[3*i],255};
            palette=true;break;
        case 0x74524e53u:
            if(transparent||idat)bad();
            if(color==0||color==2){
                const unsigned count=color==0?1:3;
                if(n!=2*count)bad();
                for(unsigned i=0;i<count;++i){transparent_rgb[i]=word(payload,2*i);if(transparent_rgb[i]>maximum)bad();}
            }else if(color==3){
                if(!palette||!n||n>entryCount)bad();
                for(std::size_t i=0;i<n;++i)entries[i][3]=payload[i];
            }else bad();
            transparent=true;break;
        case 0x49444154u:
            if(closed||(color==3&&!palette)||n>pack::limit-stream.size())bad();
            stream.insert(stream.end(),payload.begin(),payload.end());idat=true;break;
        case 0x49454e44u:
            if(n||!idat||p+12!=b.size())bad();end=true;break;
        case 0x6163544cu:case 0x6663544cu:case 0x66644154u:bad();
        default:if(!(b[p+4]&32))bad();break;
        }
        if(end)break;
        p+=n+12;
    }
    if(!header||!idat||!end)bad();
    struct Pass{std::size_t x,y,dx,dy,w=0,h=0,row=0;};
    std::array<Pass,7> passes{{{0,0,8,8},{4,0,8,8},{0,4,4,8},{2,0,4,4},{0,2,2,4},{1,0,2,2},{0,1,1,2}}};
    const unsigned passCount=interlace?7:1;
    if(!interlace)passes[0]={0,0,1,1};
    std::size_t expected=0;
    for(unsigned i=0;i<passCount;++i){
        auto& pass=passes[i];
        if(w<=pass.x||h<=pass.y)continue;
        pass.w=(w-pass.x+pass.dx-1)/pass.dx;
        pass.h=(h-pass.y+pass.dy-1)/pass.dy;
        pass.row=(pass.w*channels*depth+7)/8;
        if(pass.row>=pack::limit||pass.h>(pack::limit-expected)/(pass.row+1)){
            if constexpr(!review)bad();
            expected=pack::limit;
        }else expected+=pass.h*(pass.row+1);
    }
    // Retain the stricter single-byte proof for CRC-only stored blocks.
    if constexpr(review){
        if(stream.size()<6||(!evidence->missingEnd && !(stream[2]&6)))return {};
    }
    auto filtered=review ? deflate::damaged_png_bytes(stream,expected)
                         : deflate::inflate_zlib(stream,expected);
    Bytes().swap(stream);
    Image image{static_cast<std::uint32_t>(w),static_cast<std::uint32_t>(h),Bytes(review?0:w*h*4)};
    std::size_t offset=0;
    auto scale=[&](unsigned v){return static_cast<std::uint8_t>((v*255u+maximum/2)/maximum);};
    for(unsigned i=0;i<passCount;++i){
      const auto& pass=passes[i];
      if(!pass.w||!pass.h)continue;
      const auto row=pass.row;
      if constexpr(review)if(row>=filtered.size()-offset)return {};
      Bytes prev(row),current(row);
      for(std::size_t y=0;y<pass.h;++y){
        if constexpr(review){
            if(row+1>filtered.size()-offset||filtered[offset]>4)return {};
        }
        const auto f=filtered[offset++];
        if(f>4)throw PngRasterError("invalid PNG scanline filter");
        const auto* src=filtered.data()+offset;
        if(f==0)std::copy_n(src,row,current.data());
        else if(f==2){
            for(std::size_t x=0;x<row;++x)current[x]=static_cast<std::uint8_t>(src[x]+prev[x]);
        }else{
            for(std::size_t x=0;x<filterBpp;++x){
                const unsigned initial=f==1?0:f==3?prev[x]/2:prev[x];
                current[x]=static_cast<std::uint8_t>(src[x]+initial);
            }
            for(std::size_t x=filterBpp;x<row;++x){
                const unsigned a=current[x-filterBpp];
                const auto predictor=f==1?a:f==3?(a+prev[x])/2:paeth(a,prev[x],prev[x-filterBpp]);
                current[x]=static_cast<std::uint8_t>(src[x]+predictor);
            }
        }
        auto sampleAt=[&](std::size_t i)->unsigned{
            if(depth==8)return current[i];
            if(depth==16)return word(current,i*2);
            const auto bit=i*depth;
            return (unsigned(current[bit/8])>>(8-depth-bit%8))&maximum;
        };
        offset+=row;
        if constexpr(!review){
            if(color==6 && depth==8 && !interlace){
                auto* dst=image.pixels.data()+y*row;
                for(std::size_t x=0;x<row;x+=4){
                    dst[x]=current[x+2];dst[x+1]=current[x+1];
                    dst[x+2]=current[x];dst[x+3]=current[x+3];
                }
                prev.swap(current);
                continue;
            }
        }
        bool varied=false;
        for(std::size_t x=0;x<pass.w;++x){
            const auto s=x*channels,d=((pass.y+y*pass.dy)*w+pass.x+x*pass.dx)*4;
            std::uint8_t pixel[4];
            auto* out=review?pixel:image.pixels.data()+d;
            if(color==3){
                const auto index=sampleAt(s);
                if(index>=entryCount){
                    if constexpr(review)return {};
                    throw PngRasterError("PNG sample outside palette");
                }
                std::copy(entries[index].begin(),entries[index].end(),out);
            }else if(color==0||color==4){
                const unsigned g=sampleAt(s);
                out[0]=out[1]=out[2]=scale(g);
                out[3]=color==4?scale(sampleAt(s+1)):static_cast<std::uint8_t>(transparent&&g==transparent_rgb[0]?0:255);
            }else{
                const unsigned r=sampleAt(s),g=sampleAt(s+1),bl=sampleAt(s+2);
                out[0]=scale(bl);out[1]=scale(g);out[2]=scale(r);
                out[3]=color==6?scale(sampleAt(s+3)):static_cast<std::uint8_t>(transparent&&r==transparent_rgb[0]&&g==transparent_rgb[1]&&bl==transparent_rgb[2]?0:255);
            }
            if constexpr(review){
                const auto value=out[3] ? (std::uint32_t(out[3])<<24)|
                    (std::uint32_t(out[2])<<16)|(std::uint32_t(out[1])<<8)|out[0] : 0u;
                if(!evidence->samples&&!x)evidence->first=value;
                varied|=value!=evidence->first;
            }
        }
        if constexpr(review){
            evidence->samples+=pass.w;
            evidence->varied|=varied;
        }
        prev.swap(current);
      }
    }
    if(offset!=filtered.size())bad();
    return image;
}
} // namespace
Image decode_png(View b){
    return read_png<false>(b,nullptr);
}
std::size_t damaged_png_samples(View bytes,bool missingEnd){
    Review review;
    review.missingEnd=missingEnd;
    read_png<true>(bytes,&review);
    return review.varied?review.samples:0;
}
}
