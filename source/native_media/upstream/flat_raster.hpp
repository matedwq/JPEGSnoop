#pragma once
#include "tiff.hpp"
#include "row_sums.hpp"
#include "pixel_ops.hpp"
#include <algorithm>
#include <array>
#include <cstring>
#include <optional>
#include <memory>
#include <stdexcept>
#include <stop_token>

namespace cpv {
// Opaque byte rasters with independently addressable rows. A descriptor never
// owns an open file. The caller supplies a checked snapshot for each operation.
struct GrayRows {
    int solid=-1;
    virtual ~GrayRows()=default;
    virtual void read(std::uint64_t,std::span<std::uint8_t>)const=0;
};
struct FlatRaster {
    unsigned width{},height{},step{};
    std::uint64_t first{},stride{};
    bool bottom{},rgb{};
    std::shared_ptr<const GrayRows> gray{};
    bool valid(std::uint64_t bytes)const{
        if(!width||!height||width>65536||height>65536||std::uint64_t(width)*height>(1ull<<30)||
           (step!=1&&step!=3&&step!=4)||stride<width*step||stride>262144||first>bytes)return false;
        return stride*(height-1)+width*step<=bytes-first;
    }
    bool large()const{return std::uint64_t(width)*height>16ull*1024*1024;}
    // Keep the original full-frame viewing budget for medium images. Reading
    // into the final buffer avoids both an input-sized copy and a resample.
    bool needs_overview()const{return std::uint64_t(width)*height>64ull*1024*1024;}
    TiffRegion initial()const{return needs_overview()?overview(4096):TiffRegion{0,0,width,height};}
    TiffRegion overview(unsigned edge)const{
        auto axis=std::max(width,height);
        auto fit=[&](unsigned n){return std::max(1u,unsigned((std::uint64_t(n)*std::min(axis,edge)+axis/2)/axis));};
        return {0,0,width,height,fit(width),fit(height)};
    }
};

inline void flat_read(TiffInput in,std::uint64_t pos,std::span<std::uint8_t> dst){
    if(pos>in.length||dst.size()>in.length-pos)throw std::runtime_error("Truncated raster");
    if(in.read)in.read(in.context,pos,dst);
    else{
        if(in.length!=in.memory.size())throw std::runtime_error("Invalid raster input");
        std::memcpy(dst.data(),in.memory.data()+pos,dst.size());
    }
}
inline std::optional<FlatRaster> flat_header(std::span<const std::uint8_t> b,std::uint64_t length){
    if(b.size()<8)return {};
    FlatRaster f;
    if(b[0]=='B'&&b[1]=='M'&&b.size()>=54){
        auto u16=[&](unsigned i){return unsigned(b[i])|(unsigned(b[i+1])<<8);};
        auto u32=[&](unsigned i){return u16(i)|(u16(i+2)<<16);};
        unsigned bits=u16(28),dib=u32(14);
        f.first=u32(10);
        if(dib<40||14ull+dib>f.first||u16(26)!=1||u32(30)||(bits!=24&&bits!=32))return {};
        f.width=u32(18);f.height=u32(22);f.bottom=!(f.height>>31);
        if(!f.bottom)f.height=0u-f.height;
        f.step=bits/8;
        f.stride=(std::uint64_t(f.width)*f.step+3)&~3ull;
    }else if(b[0]=='P'&&(b[1]=='5'||b[1]=='6')){
        size_t i=2;
        auto space=[](unsigned c){return c==32||(c>=9&&c<=13);};
        auto number=[&](){
            if(i==b.size()||(!space(b[i])&&b[i]!='#'))return 0u;
            while(i<b.size()){
                if(space(b[i]))++i;
                else if(b[i]=='#'){while(i<b.size()&&b[i]!='\n'&&b[i]!='\r')++i;}
                else break;
            }
            unsigned n=0;
            while(i<b.size()&&b[i]>='0'&&b[i]<='9'){
                n=n*10+b[i++]-'0';
                if(n>65536)return 0u;
            }
            return n;
        };
        f.width=number();f.height=number();
        if(number()!=255||i==b.size()||!space(b[i]))return {};
        f.first=i+1;f.step=b[1]=='5'?1:3;f.rgb=true;
        f.stride=f.width*f.step;
        if(b[i]=='\r'&&i+1<b.size()&&b[i+1]=='\n'&&length==i+2+f.height*f.stride)++f.first;
    }else return {};
    if(!f.valid(length))return {};
    return f;
}
inline std::optional<FlatRaster> flat_probe(TiffInput input){
    std::array<std::uint8_t,4096> b{};
    auto bytes=std::span(b).first(std::min<std::uint64_t>(input.length,b.size()));
    flat_read(input,0,bytes);
    return flat_header(bytes,input.length);
}

// Integrate the exact covered area in integer units. One horizontal pass,
// at most two destination rows per source row, one final rounding per channel.
// The largest byte-weight sum is 255 * 2^30 and fits comfortably in uint64_t.
inline Image flat_region(TiffInput input,const FlatRaster& f,TiffRegion r,std::stop_token stop={}){
    using U=std::uint64_t;
    auto w=r.width,h=r.height,ow=r.targetWidth?r.targetWidth:w,oh=r.targetHeight?r.targetHeight:h;
    const U maxOutput=(w==ow&&h==oh?64ull:16ull)*1024*1024;
    if(f.gray)input=TiffInput{U(f.width)*f.height,nullptr,nullptr};
    if(!f.valid(input.length)||!ow||!oh||ow>w||oh>h||w>f.width||h>f.height||
       r.x>f.width-w||r.y>f.height-h||U(ow)*oh>maxOutput||stop.stop_requested())
        throw std::runtime_error("Invalid or cancelled raster region");
    Image out{ow,oh,std::vector<std::uint8_t>(4ull*ow*oh)};
    if(f.gray&&f.gray->solid>=0){
        const auto c=std::uint8_t(f.gray->solid);
        for(std::size_t i=0;i<out.pixels.size();i+=4){
            out.pixels[i]=out.pixels[i+1]=out.pixels[i+2]=c;out.pixels[i+3]=255;
        }
        return out;
    }
    struct Tap {unsigned a,b,left,right;};
    std::vector<Tap> taps;
    std::vector<std::array<U,3>> sums;
    if(w!=ow||h!=oh){
        sums.resize(ow);taps.reserve(ow);
        for(unsigned i=0;i<ow;++i){
            U l=U(i)*w,e=l+w;
            unsigned a=unsigned(l/ow),b=unsigned((e-1)/ow);
            taps.push_back({a,b,unsigned(U(a+1)*ow-l),unsigned(e-U(b)*ow)});
        }
    }
    const unsigned row=w*f.step;
    const unsigned batch=std::min(h,row*2<f.stride?1u:unsigned((512u<<10)/f.stride));
    // A top-down, tightly packed BGRX region already has the output
    // layout. Populate the final storage in bounded, cancellable blocks.
    if(taps.empty()&&!f.gray&&!f.bottom&&f.step==4&&row==f.stride){
        for(unsigned y=0;y<h;){
            if(stop.stop_requested())throw std::runtime_error("Cancelled");
            const auto n=std::min(batch,h-y);
            auto region=std::span(out.pixels).subspan(U(y)*row,U(n)*row);
            flat_read(input,f.first+f.stride*(r.y+y),region);
            for(std::size_t i=3;i<region.size();i+=4)region[i]=255;
            y+=n;
        }
        return out;
    }
    std::vector<std::uint8_t> buffer((batch-1)*f.stride+row);
    const U den=U(w)*h;
    // At most 2^30 source pixels. The rounded numerator is < 2^38
    // and the product fits 56 bits. A rounded-up reciprocal can only
    // overestimate by one, corrected using the original denominator.
    const U reciprocal=((U(1)<<48)+den-1)/den;
    auto divide=[&](U value){
        auto n=value+den/2,q=(n*reciprocal)>>48;
        return std::uint8_t(q-(q*den>n));
    };
    unsigned dy=0;
    for(unsigned start=0;start<h;){
        if(stop.stop_requested())throw std::runtime_error("Cancelled");
        unsigned n=std::min(batch,h-start);
        auto fileRow=(f.bottom?f.height-r.y-h:r.y)+start;
        const auto offset=f.first+f.stride*fileRow+r.x*f.step;
        auto block=std::span(buffer).first((n-1)*f.stride+row);
        if(f.gray)f.gray->read(offset,block);
        else flat_read(input,offset,block);
        for(unsigned j=0;j<n;++j){
            auto p=buffer.data()+j*f.stride;
            unsigned y=start+j;
            auto dst=out.pixels.data()+U(f.bottom?oh-1-dy:dy)*ow*4;
            if(taps.empty()){
                if(f.step==3)pixel_ops::expand24(p,dst,w,f.rgb);
                else if(f.step==1)for(unsigned i=0;i<w;++i,dst+=4){
                    dst[0]=dst[1]=dst[2]=p[i];dst[3]=255;
                }
                else for(unsigned i=0;i<w;++i,p+=4,dst+=4){
                    std::memcpy(dst,p,4);
                    dst[3]=255;
                }
                ++dy;continue;
            }
            const U end=U(y+1)*oh,boundary=U(dy+1)*h;
            const unsigned tail=end>boundary?unsigned(end-boundary):0;
            for(unsigned i=0;i<ow;++i){
                auto [a,b,left,right]=taps[i];
                unsigned line[4]{},x=a+1;
                if(f.step==3)x=pixel_ops::accumulate_row<3,false>(p,x,b,line);
                if(f.step==4)x=pixel_ops::accumulate_row<4,false>(p,x,b,line);
                const unsigned channels=f.step==1?1:3;
                for(;x<b;++x)for(unsigned k=0;k<channels;++k)line[k]+=p[x*f.step+k];
                for(unsigned k=0;k<channels;++k){
                    auto value=line[k]*ow+left*p[a*f.step+k]+(a==b?0:right*p[b*f.step+k]);
                    auto& acc=sums[i][k];
                    acc+=U(value)*(oh-tail);
                    if(end>=boundary){
                        dst[4*i+(f.rgb&&channels==3?2-k:k)]=divide(acc);
                        acc=U(value)*tail;
                    }
                }
                if(end>=boundary){
                    if(channels==1)dst[4*i+1]=dst[4*i+2]=dst[4*i];
                    dst[4*i+3]=255;
                }
            }
            if(end>=boundary)++dy;
        }
        start+=n;
    }
    return out;
}
}
