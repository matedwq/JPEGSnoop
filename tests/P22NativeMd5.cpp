// P2.2b: same oracle protocol, independent native C++23 implementation.
#include "P22NativeMd5.h"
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
        static_assert(sizeof(jpeg_md5::Word)==4);
        CHECK(argc==2);
        std::ifstream in(argv[1]); CHECK(in);
        std::string id,hex; std::uint32_t seed; unsigned int chunk,repeat;
        while(in>>id>>seed>>chunk>>repeat>>hex) {
            CHECK(chunk>0 && repeat>0);
            std::vector<unsigned char> data;
            if(hex!="-") {
                CHECK(hex.size()%2==0);
                for(size_t i=0;i<hex.size();i+=2)
                    data.push_back(static_cast<unsigned char>(std::stoul(hex.substr(i,2),nullptr,16)));
            }
            // Exercise direct block loads from an intentionally unaligned address.
            std::vector<unsigned char> unaligned(data.size()+1);
            std::copy(data.begin(),data.end(),unaligned.begin()+1);
            jpeg_md5::Context ctx{}; jpeg_md5::init(ctx,seed);
            jpeg_md5::update(ctx,nullptr,0);
            for(unsigned int r=0;r<repeat;++r)
                for(size_t p=0;p<data.size();) {
                    const auto n=static_cast<unsigned int>(std::min<size_t>(chunk,data.size()-p));
                    jpeg_md5::update(ctx,unaligned.data()+1+p,n); p+=n;
                }
            const uint64_t bits=uint64_t(data.size())*repeat*8;
            CHECK(ctx.bit_count==bits);
            jpeg_md5::finish(ctx);
            std::cout<<id<<' '<<std::hex<<std::setfill('0');
            for(auto c:ctx.digest) std::cout<<std::setw(2)<<unsigned(c);
            std::cout<<' ';
            for(auto word:ctx.digest32) std::cout<<std::setw(8)<<word;
            std::cout<<std::dec<<'\n';
        }
        CHECK(in.eof()); return 0;
    } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
