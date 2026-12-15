// P2.2a: exercise the actual legacy MD5 implementation, not a substitute.
#include "Md5.h"
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <stdexcept>
#include <string>
#include <vector>
#include <algorithm>
#define CHECK(x) do { if(!(x)) throw std::runtime_error(#x); } while(false)
int main(int argc,char** argv) {
    try {
        static_assert(sizeof(UINT4)==4 && sizeof(unsigned int)==4);
        CHECK(argc==2);
        std::ifstream in(argv[1]); CHECK(in);
        std::string id,hex; unsigned long seed; unsigned int chunk,repeat;
        while(in>>id>>seed>>chunk>>repeat>>hex) {
            CHECK(chunk>0 && repeat>0);
            std::vector<unsigned char> data;
            if(hex!="-") {
                CHECK(hex.size()%2==0);
                for(size_t i=0;i<hex.size();i+=2)
                    data.push_back(static_cast<unsigned char>(std::stoul(hex.substr(i,2),nullptr,16)));
            }
            MD5_CTX ctx{}; MD5Init(&ctx,seed);
            MD5Update(&ctx,nullptr,0);
            for(unsigned int r=0;r<repeat;++r)
                for(size_t p=0;p<data.size();) {
                    const auto n=static_cast<unsigned int>(std::min<size_t>(chunk,data.size()-p));
                    MD5Update(&ctx,data.data()+p,n); p+=n;
                }
            const uint64_t bits=uint64_t(data.size())*repeat*8;
            CHECK(ctx.i[0]==uint32_t(bits) && ctx.i[1]==uint32_t(bits>>32));
            MD5Final(&ctx);
            std::cout<<id<<' '<<std::hex<<std::setfill('0');
            for(auto c:ctx.digest) std::cout<<std::setw(2)<<unsigned(c);
            std::cout<<' ';
            for(auto word:ctx.digest32) std::cout<<std::setw(8)<<word;
            std::cout<<std::dec<<'\n';
        }
        CHECK(in.eof()); return 0;
    } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
