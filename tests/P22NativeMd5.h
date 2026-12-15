// JPEGsnoop native MD5 candidate, independently implemented from RFC 1321.
// SPDX-License-Identifier: GPL-2.0-or-later
// MD5 is retained solely for compatibility with the JPEG signature database,
// not for security or authentication. Legacy seeded initialization is supported.
#pragma once
#include <algorithm>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace jpeg_md5 {
using Word=std::uint32_t;
struct Context {
    std::uint64_t bit_count=0;
    Word state[4]{};
    unsigned char block[64]{};
    unsigned char digest[16]{};
    Word digest32[4]{};
};
inline constexpr Word constants[64]={
    0xd76aa478u, 0xe8c7b756u, 0x242070dbu, 0xc1bdceeeu, 0xf57c0fafu, 0x4787c62au, 0xa8304613u, 0xfd469501u,
    0x698098d8u, 0x8b44f7afu, 0xffff5bb1u, 0x895cd7beu, 0x6b901122u, 0xfd987193u, 0xa679438eu, 0x49b40821u,
    0xf61e2562u, 0xc040b340u, 0x265e5a51u, 0xe9b6c7aau, 0xd62f105du, 0x02441453u, 0xd8a1e681u, 0xe7d3fbc8u,
    0x21e1cde6u, 0xc33707d6u, 0xf4d50d87u, 0x455a14edu, 0xa9e3e905u, 0xfcefa3f8u, 0x676f02d9u, 0x8d2a4c8au,
    0xfffa3942u, 0x8771f681u, 0x6d9d6122u, 0xfde5380cu, 0xa4beea44u, 0x4bdecfa9u, 0xf6bb4b60u, 0xbebfbc70u,
    0x289b7ec6u, 0xeaa127fau, 0xd4ef3085u, 0x04881d05u, 0xd9d4d039u, 0xe6db99e5u, 0x1fa27cf8u, 0xc4ac5665u,
    0xf4292244u, 0x432aff97u, 0xab9423a7u, 0xfc93a039u, 0x655b59c3u, 0x8f0ccc92u, 0xffeff47du, 0x85845dd1u,
    0x6fa87e4fu, 0xfe2ce6e0u, 0xa3014314u, 0x4e0811a1u, 0xf7537e82u, 0xbd3af235u, 0x2ad7d2bbu, 0xeb86d391u
};
inline constexpr int shifts[4][4]={{7,12,17,22},{5,9,14,20},{4,11,16,23},{6,10,15,21}};
inline Word load_le(const unsigned char* p) noexcept {
    Word w;
    std::memcpy(&w,p,sizeof w);
    if constexpr(std::endian::native==std::endian::big) return std::byteswap(w);
    else return w;
}
static_assert(std::endian::native==std::endian::little || std::endian::native==std::endian::big);
template<unsigned R>
inline void round(Word& a,Word& b,Word& c,Word& d,const Word (&x)[16]) noexcept {
    for(unsigned j=0;j<16;++j) {
        Word f; unsigned k;
        if constexpr(R==0) { f=d^(b&(c^d)); k=j; }
        else if constexpr(R==1) { f=c^(d&(b^c)); k=(5*j+1)&15; }
        else if constexpr(R==2) { f=b^c^d; k=(3*j+5)&15; }
        else { f=c^(b|~d); k=(7*j)&15; }
        const Word next=b+std::rotl(a+f+constants[R*16+j]+x[k],shifts[R][j&3]);
        a=d; d=c; c=b; b=next;
    }
}
inline void compress(Context& ctx,const unsigned char* data) noexcept {
    Word x[16];
    for(unsigned j=0;j<16;++j) x[j]=load_le(data+4*j);
    Word a=ctx.state[0],b=ctx.state[1],c=ctx.state[2],d=ctx.state[3];
    round<0>(a,b,c,d,x); round<1>(a,b,c,d,x);
    round<2>(a,b,c,d,x); round<3>(a,b,c,d,x);
    ctx.state[0]+=a; ctx.state[1]+=b; ctx.state[2]+=c; ctx.state[3]+=d;
}
inline void init(Context& ctx,Word seed=0) noexcept {
    ctx.bit_count=0;
    ctx.state[0]=0x67452301u+seed*11u;
    ctx.state[1]=0xefcdab89u+seed*71u;
    ctx.state[2]=0x98badcfeu+seed*37u;
    ctx.state[3]=0x10325476u+seed*97u;
    for(auto& w:ctx.digest32) w=0;
}
inline void update(Context& ctx,const unsigned char* data,std::size_t count) noexcept {
    if(count==0) return;
    std::size_t used=(ctx.bit_count>>3)&63;
    ctx.bit_count+=std::uint64_t(count)*8u;
    if(used) {
        const auto take=std::min(count,64-used);
        std::memcpy(ctx.block+used,data,take);
        used+=take; data+=take; count-=take;
        if(used<64) return;
        compress(ctx,ctx.block);
    }
    while(count>=64) { compress(ctx,data); data+=64; count-=64; }
    if(count) std::memcpy(ctx.block,data,count);
}
// Terminal operation; call init before reusing the context.
inline void finish(Context& ctx) noexcept {
    auto used=std::size_t((ctx.bit_count>>3)&63);
    ctx.block[used++]=0x80;
    if(used>56) {
        std::memset(ctx.block+used,0,64-used);
        compress(ctx,ctx.block); used=0;
    }
    std::memset(ctx.block+used,0,56-used);
    for(unsigned j=0;j<8;++j) ctx.block[56+j]=static_cast<unsigned char>(ctx.bit_count>>(8*j));
    compress(ctx,ctx.block);
    for(unsigned j=0;j<4;++j) {
        const Word w=ctx.state[j];
        for(unsigned k=0;k<4;++k) ctx.digest[4*j+k]=static_cast<unsigned char>(w>>(8*k));
        ctx.digest32[j]=std::byteswap(w);
    }
}
} // namespace jpeg_md5
