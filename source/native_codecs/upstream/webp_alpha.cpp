#include "webp_alpha.hpp"
#include "webp_lossless.hpp"
#include "webp_vp8.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
constexpr std::size_t budget=256u*1024u*1024u;
std::span<const std::uint8_t> range(std::span<const std::uint8_t> bytes,WebpRange r){
    if(r.offset>bytes.size()||r.size>bytes.size()-r.offset||!r.size)
        throw std::runtime_error("WebP frame range");
    return bytes.subspan(r.offset,r.size);
}
}
std::vector<std::uint8_t> decode_webp_alpha(std::span<const std::uint8_t> payload,unsigned w,unsigned h){
    if(!w||!h||w>16384||h>16384||std::uint64_t(w)*h>budget/4||
       payload.size()<2||payload.size()>budget)throw std::runtime_error("WebP alpha bounds");
    const unsigned flags=payload[0],method=flags&3,filter=(flags>>2)&3,preprocess=(flags>>4)&3;
    // Match the existing strict container policy for reserved fields.
    if(method>1||preprocess>1||(flags&0xc0))throw std::runtime_error("WebP alpha flags");
    const auto count=std::size_t(w)*h;
    std::vector<std::uint8_t> alpha;
    const auto data=payload.subspan(1);
    if(method==0){
        if(data.size()!=count)throw std::runtime_error("WebP raw alpha length");
        alpha.assign(data.begin(),data.end());
    }else{
        const auto im=decode_webp_lossless_stream(data,w,h);
        alpha.resize(count);
        for(std::size_t i=0;i<count;++i)alpha[i]=im.pixels[4*i+1];
    }
    // The level-reduction flag is informational. No optional dithering.
    if(filter)for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
        const auto i=std::size_t(y)*w+x;
        int predictor=0;
        if(!y){if(x)predictor=alpha[i-1];}
        else if(!x)predictor=alpha[i-w];
        else if(filter==1)predictor=alpha[i-1];
        else if(filter==2)predictor=alpha[i-w];
        else predictor=std::clamp(int(alpha[i-1])+int(alpha[i-w])-int(alpha[i-w-1]),0,255);
        alpha[i]=static_cast<std::uint8_t>(alpha[i]+predictor);
    }
    return alpha;
}
Image decode_webp_frame(std::span<const std::uint8_t> bytes,const WebpFrame& f){
    if(bytes.size()>budget)throw std::runtime_error("WebP frame input budget");
    const auto image=range(bytes,f.image);
    if(f.codec!=WebpCodec::vp8&&f.codec!=WebpCodec::vp8l)throw std::runtime_error("WebP frame codec");
    if(f.alpha&&f.codec!=WebpCodec::vp8)throw std::runtime_error("WebP ALPH with VP8L");
    auto im=f.codec==WebpCodec::vp8?decode_vp8(image):decode_webp_lossless(image);
    if(im.width!=f.width||im.height!=f.height)throw std::runtime_error("WebP frame dimensions");
    if(f.alpha){
        const auto alpha=decode_webp_alpha(range(bytes,*f.alpha),im.width,im.height);
        for(std::size_t i=0;i<alpha.size();++i)im.pixels[4*i+3]=alpha[i];
    }
    return im;
}
}
