#include "av1_var_tx.hpp"
#include <algorithm>
#include <bit>
namespace cpv {
namespace {
constexpr unsigned widths[]={1,2,4,8,16,1,2,2,4,4,8,8,16,1,4,2,8,4,16};
constexpr unsigned heights[]={1,2,4,8,16,2,1,4,2,8,4,16,8,4,1,8,2,16,4};
constexpr unsigned split[]={0,0,1,2,3,0,0,1,1,2,2,3,3,5,6,7,8,9,10};
unsigned tx_id(unsigned w,unsigned h){
    for(unsigned i=0;i<19;++i)if(widths[i]==w&&heights[i]==h)return i;
    throw std::runtime_error("AV1 variable TX geometry");
}
bool valid_edge(std::span<const unsigned> edge,unsigned n){
    return edge.empty()||(edge.size()==n&&std::all_of(edge.begin(),edge.end(),[](unsigned x){return x>=4&&x<=128&&std::has_single_bit(x);}));
}
}
Av1VarTxCdf::Av1VarTxCdf(){
    constexpr unsigned p[]={28581,23846,20847,24315,18196,12133,18791,10887,11005,27179,20004,11281,26549,19308,14224,28015,21546,14400,28165,22401,16088};
    for(unsigned i=0;i<21;++i)split[i]={static_cast<std::uint16_t>(p[i]),32768,0};
}
Av1VarTxResult read_av1_var_tx(Av1RangeDecoder& d,Av1VarTxCdf& bank,unsigned w,unsigned h,unsigned vw,unsigned vh,
    unsigned mode,bool lossless,bool skip,std::span<const unsigned> above,std::span<const unsigned> left){
    if(!std::has_single_bit(w)||!std::has_single_bit(h)||w>32||h>32||
       std::max(w,h)>4*std::min(w,h)||!vw||!vh||vw>w||vh>h||mode>2||(!mode&&!lossless)||
       !valid_edge(above,vw)||!valid_edge(left,vh))throw std::runtime_error("AV1 variable TX context");
    // Reject non-normative block geometries (e.g. 32x8 MI).
    if(std::max(w,h)==32&&std::min(w,h)<16)throw std::runtime_error("AV1 variable TX block size");
    const auto root=std::max(w,h)>16?4u:tx_id(w,h);
    const unsigned max_square=std::bit_width(std::min(16u,std::max(w,h)))-1;
    const bool variable=mode==2&&!lossless&&!skip&&root!=0;
    Av1VarTxResult out{w,h,std::vector<int>(w*h,-1),{},0};
    auto walk=[&](auto&& self,unsigned r,unsigned c,unsigned tx,unsigned depth)->void{
        if(r>=vh||c>=vw)return;
        const auto tw=widths[tx],th=heights[tx];
        bool divide=false;
        if(variable&&tx&&depth<2){
            unsigned aw=64,lh=64;
            if(r){
                const int prior=out.sizes[(r-1)*w+c];if(prior<0)throw std::runtime_error("AV1 missing above TX");
                aw=4*widths[prior];
            }else if(!above.empty())aw=above[c];
            if(c){
                const int prior=out.sizes[r*w+c-1];if(prior<0)throw std::runtime_error("AV1 missing left TX");
                lh=4*heights[prior];
            }else if(!left.empty())lh=left[r];
            const unsigned square_up=std::bit_width(std::max(tw,th))-1;
            const unsigned ctx=6*(4-max_square)+3*unsigned(square_up!=max_square)+unsigned(aw<4*tw)+unsigned(lh<4*th);
            if(ctx>=bank.split.size())throw std::runtime_error("AV1 variable TX context index");
            divide=d.symbol(bank.split[ctx])!=0;++out.coded_splits;
        }
        if(divide){
            const auto child=split[tx];
            for(unsigned y=0;y<th;y+=heights[child])for(unsigned x=0;x<tw;x+=widths[child])self(self,r+y,c+x,child,depth+1);
        }else{
            if(r+th>h||c+tw>w)throw std::runtime_error("AV1 variable TX extent");
            for(unsigned y=r;y<r+th;++y)for(unsigned x=c;x<c+tw;++x)out.sizes[y*w+x]=static_cast<int>(tx);
            out.leaves.push_back({r,c,tw,th,depth});
        }
    };
    const auto initial=lossless?0u:root;
    for(unsigned r=0;r<h;r+=heights[initial])for(unsigned c=0;c<w;c+=widths[initial])walk(walk,r,c,initial,0);
    // In the fixed-size branch, the syntax assigns the entire nominal MI block.
    if(!variable)std::fill(out.sizes.begin(),out.sizes.end(),static_cast<int>(initial));
    return out;
}
}
