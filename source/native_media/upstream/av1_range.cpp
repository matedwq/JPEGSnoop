#include "av1_range.hpp"
#include <algorithm>
#include <array>
#include <bit>
namespace cpv {
unsigned Av1RangeDecoder::read_bits(unsigned n){
    if(n>15||n>data_.size()*8-state_.input_bits)throw std::runtime_error("AV1 range input bounds");
    if(!n)return 0;
    const auto pos=state_.input_bits/8;
    const unsigned shift=state_.input_bits%8;
    state_.input_bits+=n;
    unsigned v=unsigned(data_[pos])<<16;
    if(shift+n>8)v|=unsigned(data_[pos+1])<<8;
    if(shift+n>16)v|=data_[pos+2];
    return (v>>(24-shift-n))&((1u<<n)-1);
}
Av1RangeDecoder::Av1RangeDecoder(std::span<const std::uint8_t> data,bool adapt,std::size_t budget):data_(data),budget_(budget),adapt_(adapt){
    if(data.empty()||data.size()>256u*1024u*1024u||!budget_)throw std::runtime_error("AV1 range context");
    const unsigned n=static_cast<unsigned>(std::min<std::size_t>(15,data.size()*8));
    state_.range=32768;state_.value=32767u^(read_bits(n)<<(15-n));
    state_.remaining=static_cast<std::int64_t>(data.size())*8-15;
}
inline void Av1RangeDecoder::normalize(unsigned width,unsigned v){
    if(v>=width)throw std::runtime_error("AV1 range value");
    const unsigned shift=16-static_cast<unsigned>(std::bit_width(width));
    const auto remaining=state_.remaining-static_cast<std::int64_t>(shift);
    if(remaining< -14)throw Av1Exhausted("AV1 range overread");
    const unsigned take=static_cast<unsigned>(std::min<std::int64_t>(shift,std::max<std::int64_t>(0,state_.remaining)));
    const unsigned new_data=read_bits(take)<<(shift-take);
    state_.range=width<<shift;state_.value=new_data^(((v+1)<<shift)-1);
    state_.remaining=remaining;++state_.symbols;
}
unsigned Av1RangeDecoder::symbol(std::span<std::uint16_t> cdf){
    if(finished_||state_.symbols>=budget_)throw std::runtime_error("AV1 range symbol budget/state");
    if(cdf.size()<3||cdf.size()>17)throw std::runtime_error("AV1 CDF alphabet");
    const unsigned n=static_cast<unsigned>(cdf.size()-1);
    if(cdf[n-1]!=32768||cdf[n]>32||!cdf[0])throw std::runtime_error("AV1 CDF terminal/count");
    // The terminal and count checks already prove the entire order
    // for a binary CDF once its first boundary is checked.
    if(n==2){
        if(cdf[0]>32768)throw std::runtime_error("AV1 CDF order");
        const unsigned split=(((state_.range>>8)*((32768u-cdf[0])>>6))>>1)+4;
        if(split>=state_.range)throw std::runtime_error("AV1 range interval");
        const unsigned k=state_.value<split;
        normalize(k?split:state_.range-split,k?state_.value:state_.value-split);
        if(adapt_){
            const unsigned rate=4+(cdf[2]>>4),x=cdf[0];
            cdf[0]=std::uint16_t(k?x-(x>>rate):x+((32768-x)>>rate));
            if(cdf[2]<32)++cdf[2];
        }
        return k;
    }
    unsigned last=0;
    for(unsigned i=0;i<n;++i){if(cdf[i]<last||cdf[i]>32768)throw std::runtime_error("AV1 CDF order");last=cdf[i];}
    unsigned upper=state_.range,lower=0,k=0;
    for(;k<n;++k){
        lower=(((state_.range>>8)*((32768u-cdf[k])>>6))>>1)+4*(n-k-1);
        if(lower>=upper)throw std::runtime_error("AV1 range interval");
        if(state_.value>=lower)break;
        upper=lower;
    }
    if(k==n)throw std::runtime_error("AV1 range symbol");
    const unsigned width=upper-lower,v=state_.value-lower;
    normalize(width,v);
    if(adapt_){
        const unsigned rate=3+unsigned(cdf[n]>15)+unsigned(cdf[n]>31)+std::min(2u,static_cast<unsigned>(std::bit_width(n))-1);
        for(unsigned i=0;i<n-1;++i){
            const unsigned x=cdf[i];
            cdf[i]=static_cast<std::uint16_t>(i<k?x-(x>>rate):x+((32768u-x)>>rate));
        }
        if(cdf[n]<32)++cdf[n];
    }
    return k;
}
unsigned Av1RangeDecoder::boolean(){
    if(finished_||state_.symbols>=budget_)throw std::runtime_error("AV1 range symbol budget/state");
    const auto split=((state_.range>>8)<<7)+4;
    const unsigned bit=state_.value<split;
    normalize(bit?split:state_.range-split,bit?state_.value:state_.value-split);
    return bit;
}
std::uint32_t Av1RangeDecoder::literal(unsigned n){
    if(n>32)throw std::runtime_error("AV1 range literal width");
    std::uint32_t x=0;while(n--)x=(x<<1)|boolean();return x;
}
void Av1RangeDecoder::finish(){
    if(finished_||state_.remaining< -14)throw std::runtime_error("AV1 range termination state");
    const auto total=data_.size()*8;
    const auto tail=static_cast<std::int64_t>(total)-state_.remaining-15;
    if(tail<0||static_cast<std::uint64_t>(tail)>=total)throw std::runtime_error("AV1 range trailing position");
    std::size_t i=static_cast<std::size_t>(tail);
    if(!(data_[i/8]&(1u<<(7-i%8))))throw Av1BadTermination("AV1 range missing trailing one");
    if(data_[i/8]&((1u<<(7-i%8))-1))throw Av1BadTermination("AV1 range trailing padding");
    for(i=i/8+1;i<data_.size();++i)if(data_[i])throw Av1BadTermination("AV1 range nonzero trailing bytes");
    state_.input_bits=total;finished_=true;
}
}
