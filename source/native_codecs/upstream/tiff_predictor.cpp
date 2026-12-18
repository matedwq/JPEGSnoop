#include "tiff_predictor.hpp"
#include <stdexcept>
namespace cpv {
void undo_tiff_predictor2(std::span<std::uint8_t> bytes,std::size_t row_bytes,
    unsigned depth,unsigned stride,bool little){
    auto bad=[](){throw std::runtime_error("invalid or unsupported TIFF");};
    if((depth!=8&&depth!=16)||!stride||stride>4||!row_bytes||bytes.empty()||
       bytes.size()%row_bytes)bad();
    const auto step=depth/8;
    if(row_bytes%(stride*step))bad();
    for(std::size_t row=0;row<bytes.size();row+=row_bytes){
        auto line=bytes.subspan(row,row_bytes);
        if(depth==8){
            for(std::size_t i=stride;i<row_bytes;++i)
                line[i]=static_cast<std::uint8_t>(unsigned(line[i])+line[i-stride]);
        }else{
            auto get=[&](std::size_t p)->unsigned{
                return little?unsigned(line[p])|(unsigned(line[p+1])<<8):
                    unsigned(line[p+1])|(unsigned(line[p])<<8);
            };
            for(std::size_t i=2*stride;i<row_bytes;i+=2){
                auto v=(get(i)+get(i-2*stride))&65535u;
                line[i+(little?0:1)]=static_cast<std::uint8_t>(v);
                line[i+(little?1:0)]=static_cast<std::uint8_t>(v>>8);
            }
        }
    }
}
}
