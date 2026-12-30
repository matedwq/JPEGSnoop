#include "av1_intra_tools.hpp"
#include <algorithm>
#include <bit>
namespace cpv {
namespace {
constexpr unsigned sizes_y[7][6]={{7952,13000,18149,21478,25527,29241},{7139,11421,16195,19544,23666,28073},{7788,12741,17325,20500,24315,28530},{8271,14064,18246,21564,25071,28533},{12725,19180,21863,24839,27535,30120},{9711,14888,16923,21052,25661,27875},{14940,20797,21678,24186,27033,28999}};
constexpr unsigned sizes_uv[7][6]={{8713,19979,27128,29609,31331,32272},{5839,15573,23581,26947,29848,31700},{4426,11260,17999,21483,25863,29430},{3228,9464,14993,18089,22523,27420},{3768,8886,13091,17852,22495,27207},{2464,8451,12861,21632,25525,28555},{1269,5435,10433,18963,21700,25865}};
constexpr unsigned dimensions[22][2]={{1,1},{1,2},{2,1},{2,2},{2,4},{4,2},{4,4},{4,8},{8,4},{8,8},{8,16},{16,8},{16,16},{16,32},{32,16},{32,32},{1,4},{4,1},{2,8},{8,2},{4,16},{16,4}};
constexpr unsigned y_mode_prob[7][3]={{31676,3419,1261},{31912,2859,980},{31823,3400,781},{32030,3561,904},{32309,7337,1462},{32265,4015,1521},{32450,7946,129}};
constexpr unsigned filter_prob[]{4621,6743,5893,7866,12551,9394,12408,14301,12756,22343,16384,16384,16384,16384,16384,16384,12770,10368,20229,18101,16384,16384};

void validate(std::span<const unsigned> p,unsigned max){
    if(p.size()>8||p.size()==1||!std::is_sorted(p.begin(),p.end())||(!p.empty()&&p.back()>max))
        throw std::runtime_error("AV1 palette neighbor");
}
std::vector<unsigned> colors(Av1RangeDecoder& d,unsigned n,unsigned depth,bool y,std::span<const unsigned> above,std::span<const unsigned> left,unsigned& cache_size,unsigned& cache_used){
    const unsigned max=(1u<<depth)-1;
    std::vector<unsigned> cache;cache.reserve(16);
    cache.insert(cache.end(),above.begin(),above.end());cache.insert(cache.end(),left.begin(),left.end());
    std::sort(cache.begin(),cache.end());cache.erase(std::unique(cache.begin(),cache.end()),cache.end());
    std::vector<unsigned> out;out.reserve(n);
    for(unsigned v:cache){if(out.size()==n)break;if(d.boolean())out.push_back(v);}
    const auto cached=out.size();
    cache_size=static_cast<unsigned>(cache.size());cache_used=static_cast<unsigned>(cached);
    if(out.size()<n)out.push_back(d.literal(depth));
    if(out.size()<n){
        unsigned bits=depth-3+d.literal(2);
        while(out.size()<n){
            out.push_back(std::min(max,out.back()+d.literal(bits)+unsigned(y)));
            const unsigned range=max-out.back()+unsigned(!y);
            bits=std::min(bits,range>1?static_cast<unsigned>(std::bit_width(range-1)):0u);
        }
    }
    if(cached)std::inplace_merge(out.begin(),out.begin()+cached,out.end());
    return out;
}
}
Av1IntraToolCdfs::Av1IntraToolCdfs(){
    for(unsigned i=0;i<7;++i){
        for(unsigned j=0;j<3;++j)y_mode[i][j]={static_cast<std::uint16_t>(y_mode_prob[i][j]),32768,0};
        for(unsigned j=0;j<6;++j){y_size[i][j]=static_cast<std::uint16_t>(sizes_y[i][j]);uv_size[i][j]=static_cast<std::uint16_t>(sizes_uv[i][j]);}
        y_size[i][6]=uv_size[i][6]=32768;
    }
    for(unsigned i=0;i<22;++i)filter_use[i]={static_cast<std::uint16_t>(filter_prob[i]),32768,0};
}
Av1IntraTools read_av1_intra_tools(Av1RangeDecoder& d,Av1IntraToolCdfs& bank,const Av1Sequence& s,const Av1FramePrefix& f,const Av1FirstBlock& b,const Av1IntraPrefix& m,unsigned row,const Av1PaletteNeighbors& nb){
    unsigned idx=22;
    for(unsigned i=0;i<22;++i)if(dimensions[i][0]==b.mi_width&&dimensions[i][1]==b.mi_height){idx=i;break;}
    if(idx==22||(s.depth!=8&&s.depth!=10&&s.depth!=12)||s.filter_intra>1||f.screen_tools>1||m.has_chroma>1||m.use_intrabc>1)
        throw std::runtime_error("AV1 intra tools context");
    const unsigned max=(1u<<s.depth)-1;
    for(auto p:{nb.above_y,nb.left_y,nb.above_u,nb.left_u})validate(p,max);
    Av1IntraTools out;
    if(m.use_intrabc){out.deferred_intrabc=true;return out;}
    if(m.y_mode<0||m.y_mode>12||(m.has_chroma&&(m.uv_mode<0||m.uv_mode>13)))throw std::runtime_error("AV1 intra tools mode");
    if(f.screen_tools&&idx>=3&&std::max(b.mi_width,b.mi_height)<=16){
        const unsigned ctx=std::countr_zero(b.mi_width)+std::countr_zero(b.mi_height)-2;
        if(ctx>6)throw std::runtime_error("AV1 palette context");
        const unsigned pc=unsigned(!nb.above_y.empty())+unsigned(!nb.left_y.empty());
        const auto ay=row%16?nb.above_y:std::span<const unsigned>{};
        const auto au=row%16?nb.above_u:std::span<const unsigned>{};
        if(m.y_mode==0&&d.symbol(bank.y_mode[ctx][pc]))out.y=colors(d,d.symbol(bank.y_size[ctx])+2,s.depth,true,ay,nb.left_y,out.y_cache_size,out.y_cache_used);
        if(m.has_chroma&&m.uv_mode==0&&d.symbol(bank.uv_mode[!out.y.empty()])){
            const auto n=d.symbol(bank.uv_size[ctx])+2;
            out.u=colors(d,n,s.depth,false,au,nb.left_u,out.u_cache_size,out.u_cache_used);out.v.reserve(n);
            if(d.boolean()){
                const unsigned bits=s.depth-4+d.literal(2),mod=1u<<s.depth;
                out.v.push_back(d.literal(s.depth));
                for(unsigned i=1;i<n;++i){
                    const auto delta=d.literal(bits);const bool neg=delta&&d.boolean();
                    out.v.push_back((out.v.back()+mod+(neg?mod-delta:delta))%mod);
                }
            }else for(unsigned i=0;i<n;++i)out.v.push_back(d.literal(s.depth));
        }
    }
    if(s.filter_intra&&m.y_mode==0&&out.y.empty()&&std::max(b.mi_width,b.mi_height)<=8&&d.symbol(bank.filter_use[idx])){
        out.filter_mode=static_cast<int>(d.symbol(bank.filter_mode));
    }
    return out;
}
Av1IntraTools read_av1_intra_tools(Av1RangeDecoder& d,const Av1Sequence& s,const Av1FramePrefix& f,const Av1FirstBlock& b,const Av1IntraPrefix& m){
    Av1IntraToolCdfs bank;
    return read_av1_intra_tools(d,bank,s,f,b,m,0,{});
}
}
