#include "jpeg_color.hpp"
#include "jpeg_idct.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <iostream>
#include <stdexcept>
#include <vector>
using Byte=std::uint8_t;
namespace color=cpv::jpeg_color;
using Convert=void(*)(const Byte*,const Byte*,const Byte*,Byte*,std::size_t);
void require(bool b,const char* s){if(!b)throw std::runtime_error(s);}
int main(){try{
    const bool avx=cpv::jpeg_idct::avx2_available();
    std::array<Byte,256> y{},cb{},cr{};
    for(unsigned i=0;i<256;++i)y[i]=static_cast<Byte>(i);
    std::array<Byte,1024> expected{},actual{};
    std::uint64_t pixels=0;
    // Exhaustive 256^3 color triples, includes every clipping/rounding case.
    for(unsigned b=0;b<256;++b)for(unsigned r=0;r<256;++r){
        cb.fill(static_cast<Byte>(b));cr.fill(static_cast<Byte>(r));
        color::scalar(y.data(),cb.data(),cr.data(),expected.data(),256);
        color::convert(y.data(),cb.data(),cr.data(),actual.data(),256);
        require(expected==actual,"exhaustive automatic/scalar color mismatch");
        pixels+=256;
    }
    // Unaligned starts and lengths from zero to 257; guard both ends,
    // including final short SIMD tail. No over-write permitted.
    std::vector<Byte> l(265),u(265),v(265);
    for(unsigned i=0;i<265;++i){l[i]=static_cast<Byte>(i*19);u[i]=static_cast<Byte>(i*53);v[i]=static_cast<Byte>(i*97);}
    for(unsigned n=0;n<=257;++n){
        std::vector<Byte> a(4*n+9,0xA5),b=a;
        color::scalar(l.data()+1,u.data()+2,v.data()+3,a.data()+3,n);
        color::convert(l.data()+1,u.data()+2,v.data()+3,b.data()+3,n);
        require(a==b,"color tail/guard mismatch");
        if(avx){
            std::fill(b.begin(),b.end(),0xA5);
            color::avx2_kernel(l.data()+1,u.data()+2,v.data()+3,b.data()+3,n);
            require(a==b,"direct AVX2 tail/guard mismatch");
        }
    }
    std::cout<<"YCbCr exhaustive automatic/scalar exact: "<<pixels<<"/"<<pixels<<" PASS\n";
    std::cout<<"YCbCr unaligned/tail/guard: 258/258 PASS; AVX2 "<<(avx?"supported":"unavailable (scalar fallback)")<<"\n";
    constexpr std::size_t n=1024*1024;
    std::vector<Byte> p(n),q(n),r(n),out(n*4);
    std::uint32_t rng=20261209u;
    for(std::size_t i=0;i<n;++i){
        rng=rng*1664525u+1013904223u;p[i]=static_cast<Byte>(rng>>24);
        rng=rng*1664525u+1013904223u;q[i]=static_cast<Byte>(rng>>24);
        rng=rng*1664525u+1013904223u;r[i]=static_cast<Byte>(rng>>24);
    }
    auto measure=[&](Convert fn){
        std::uint64_t sum=0;auto start=std::chrono::steady_clock::now();
        for(unsigned i=0;i<8;++i){fn(p.data(),q.data(),r.data(),out.data(),n);sum+=out[(i*123457u)%out.size()];}
        double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
        return std::pair{ms,sum};
    };
    auto s=measure(color::scalar),a=measure(color::convert);
    require(s.second==a.second,"color benchmark checksum");
    std::cout<<"YCbCr benchmark scalar_ms="<<s.first<<" auto_ms="<<a.first<<" speedup="<<s.first/a.first<<" checksum="<<s.second<<"\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
