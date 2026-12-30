#include "hevc_inverse_transform.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
// H.265 integer transform constants, compressed by cosine symmetry.
constexpr int quarter[33]={90,90,90,90,89,88,87,85,83,82,80,78,75,73,70,67,64,61,57,54,50,46,43,38,36,31,25,22,18,13,9,4,0};
constexpr int sine[4][4]={{29,55,74,84},{74,74,0,-74},{84,-29,-74,55},{55,-84,74,-29}};
constexpr int basis(unsigned n,unsigned k,unsigned x,bool dst){
    if(dst)return sine[k][x];
    if(!k)return 64;
    unsigned p=((2*x+1)*k*(32/n))%128;
    if(p>64)p=128-p;
    return p>32?-quarter[64-p]:quarter[p];
}
// Every product sum is bounded by 32*90*32768 < 2^31,
// including the rounding offset; both transform stages clip to int16.
// C++20 and later define signed right shift as arithmetic (floor division).
int rounded(int v,unsigned shift){
    return std::clamp((v+(1<<(shift-1)))>>shift,-32768,32767);
}
template<unsigned N,bool Dst>
constexpr auto make_matrix(){
    std::array<int,N*N> m{};
    for(unsigned x=0;x<N;++x)for(unsigned k=0;k<N;++k)m[x*N+k]=basis(N,k,x,Dst);
    return m;
}
template<unsigned N,bool Dst>
std::vector<int> transform(std::span<const int> in,unsigned depth){
    static constexpr auto matrix=make_matrix<N,Dst>();
    std::vector<int> out(N*N);
    if constexpr(!Dst){
        if(std::all_of(in.begin()+1,in.end(),[](int x){return x==0;})){
            std::fill(out.begin(),out.end(),rounded(64*rounded(64*in[0],7),20-depth));
            return out;
        }
    }
    std::array<int,N*N> tmp;
    std::array<int,N> column;
    // Transposed constant basis and contiguous dot products; no per-TU
    // matrix generation, no strided inner reads, and no 64-bit multiply.
    for(unsigned x=0;x<N;++x){
        unsigned active=N;
        if constexpr(N>=8){
            while(active&&!in[(active-1)*N+x])--active;
            if(active<=1){
                const int value=rounded(64*in[x],7);
                for(unsigned y=0;y<N;++y)tmp[y*N+x]=value;
                continue;
            }
        }
        for(unsigned k=0;k<N;++k)column[k]=in[k*N+x];
        for(unsigned y=0;y<N;++y){
            int sum=0;
            for(unsigned k=0;k<N;++k)sum+=matrix[y*N+k]*column[k];
            tmp[y*N+x]=rounded(sum,7);
        }
    }
    for(unsigned y=0;y<N;++y)for(unsigned x=0;x<N;++x){
        int sum=0;
        for(unsigned k=0;k<N;++k)sum+=matrix[x*N+k]*tmp[y*N+k];
        out[y*N+x]=rounded(sum,20-depth);
    }
    return out;
}
}
std::vector<int> hevc_inverse_transform(std::span<const int> in,unsigned log,unsigned depth,bool dst){
    if(log<2||log>5||(depth!=8&&depth!=10&&depth!=12)||(dst&&log!=2))
        throw std::runtime_error("HEVC inverse transform configuration");
    const unsigned n=1u<<log;
    if(in.size()!=n*n||std::any_of(in.begin(),in.end(),[](int x){return x< -32768||x>32767;}))
        throw std::runtime_error("HEVC inverse transform input");
    if(dst)return transform<4,true>(in,depth);
    switch(log){
    case 2:return transform<4,false>(in,depth);
    case 3:return transform<8,false>(in,depth);
    case 4:return transform<16,false>(in,depth);
    default:return transform<32,false>(in,depth);
    }
}
}
