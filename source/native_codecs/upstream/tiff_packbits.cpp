#include "tiff_packbits.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
std::vector<std::uint8_t> decode_tiff_packbits(std::span<const std::uint8_t> input,
    std::size_t row_bytes,std::size_t rows){
    constexpr std::size_t limit=256u*1024u*1024u;
    auto bad=[](){throw std::runtime_error("invalid or unsupported TIFF");};
    if(!row_bytes||!rows||row_bytes>limit/rows||input.empty()||input.size()>limit)bad();
    // Decode incrementally rather than reserve an attacker-controlled size.
    std::vector<std::uint8_t> out;
    std::size_t p=0;
    for(std::size_t y=0;y<rows;++y){
        std::size_t remaining=row_bytes;
        while(remaining){
            if(p==input.size())bad();
            const unsigned code=input[p++];
            if(code==128)continue;
            const std::size_t n=code<128?code+1:257-code;
            if(n>remaining)bad();
            if(code<128){
                if(n>input.size()-p)bad();
                out.insert(out.end(),input.begin()+p,input.begin()+p+n);p+=n;
            }else{
                if(p==input.size())bad();
                out.insert(out.end(),n,input[p++]);
            }
            remaining-=n;
        }
    }
    while(p<input.size())if(input[p++]!=128)bad();
    return out;
}
}
