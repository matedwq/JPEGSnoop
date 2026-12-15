#include "jpeg_idct.hpp"
#include <chrono>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace cpv::jpeg_idct;
int main(){try{
    std::vector<Block> blocks;
    for(int dc:{-134215680,-2048,-1024,-4,0,4,1024,2047,134150145}){
        Block b{};b[0]=dc;blocks.push_back(b);
    }
    for(unsigned i=0;i<64;++i)for(int value:{-65535,-512,-1,1,512,65535}){
        Block b{};b[i]=value;blocks.push_back(b);
    }
    std::uint32_t rng=20261209u;
    for(unsigned i=0;i<8192;++i){
        Block b{};
        for(unsigned k=0;k<64;++k){
            rng=rng*1664525u+1013904223u;
            const int v=int((rng>>16)&2047)-1024;
            b[k]=i%3==0&&k>12?0:v*(i%3==1?64:1);
        }
        blocks.push_back(b);
    }
    const bool supported=avx2_available();
    unsigned direct=0;
    for(const auto& b:blocks){
        auto expected=scalar(b);
        if(transform(b)!=expected)throw std::runtime_error("automatic IDCT pixel mismatch");
        if(supported){
            // DC-only blocks use the common fast path in production.
            bool ac=false;for(unsigned k=1;k<64;++k)ac|=b[k]!=0;
            if(ac){if(avx2_kernel(b,basis())!=expected)throw std::runtime_error("AVX2 IDCT pixel mismatch");++direct;}
        }
    }
    std::cout<<"IDCT automatic/scalar exact: "<<blocks.size()<<"/"<<blocks.size()<<" PASS\n";
    std::cout<<"AVX2 capability: "<<(supported?"supported":"unavailable, scalar fallback")<<"\n";
    if(supported){
        std::cout<<"AVX2 direct/scalar exact: "<<direct<<"/"<<direct<<" PASS\n";
        using clock=std::chrono::steady_clock;
        auto measure=[&](auto fn){
            std::uint64_t checksum=0;
            const auto start=clock::now();
            for(unsigned r=0;r<8;++r)for(std::size_t i=393;i<blocks.size();++i){
                auto out=fn(blocks[i]);checksum+=out[(i+r)%64];
            }
            auto ms=std::chrono::duration<double,std::milli>(clock::now()-start).count();
            return std::pair{ms,checksum};
        };
        auto s=measure(scalar),v=measure(transform);
        if(s.second!=v.second)throw std::runtime_error("benchmark checksum");
        std::cout<<"IDCT benchmark scalar_ms="<<s.first<<" auto_ms="<<v.first<<" speedup="<<s.first/v.first<<" checksum="<<s.second<<"\n";
    }else std::cout<<"AVX2 direct comparison: SKIP (CPU/OS unsupported)\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
