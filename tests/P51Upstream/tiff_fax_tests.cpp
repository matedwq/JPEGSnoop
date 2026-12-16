#include "tiff_fax.hpp"
#include <iostream>
#include <stdexcept>
#include <string_view>
using Bytes=std::vector<std::uint8_t>;
Bytes bits(std::string_view s,bool reverse=false){
    Bytes b((s.size()+7)/8);
    for(std::size_t i=0;i<s.size();++i)if(s[i]=='1')b[i/8]|=std::uint8_t(1u<<(reverse?i%8:7-i%8));
    return b;
}
int main(){try{
    unsigned good=0,bad=0;
    auto check=[&](std::string_view s,unsigned w,unsigned h,unsigned c,unsigned o,Bytes want){
        for(unsigned fill:{1u,2u}){
            if(cpv::decode_tiff_fax(bits(s,fill==2),w,h,c,o,fill)!=want)throw std::runtime_error("fax fixture mismatch");
            ++good;
        }
    };
    // white 3 + black 5, white zero + black 8, repeated white rows.
    check("10000011",8,1,2,0,{0x1f});
    check("00110101000101",8,1,2,0,{255});
    check("00000000000110000011",8,1,3,0,{0x1f});
    check("0000000000011" "10000011" "0000000000010" "11",8,2,3,1,{0x1f,0x1f});
    check("00110000011" "11" "000000000001000000000001",8,2,4,0,{0x1f,0x1f});
    check("11011" "00110101",64,1,2,0,Bytes(8,0));
    auto reject=[&](Bytes b,unsigned w,unsigned h,unsigned c,unsigned o,unsigned f){
        bool rejected=false;try{(void)cpv::decode_tiff_fax(b,w,h,c,o,f);}catch(const std::runtime_error&){rejected=true;}
        if(!rejected)throw std::runtime_error("malformed fax accepted");++bad;
    };
    reject({},8,1,2,0,1);reject(bits("00000000"),8,1,2,0,1);
    reject(bits("1111"),2,1,2,0,1);reject(bits("10000011"),8,2,2,0,1);
    reject(bits("10000011"),8,1,3,0,1);reject(bits("0000000000010"),8,1,3,1,1);
    reject(bits("0000001"),8,1,4,0,1);reject(bits("1"),8,2,4,0,1);
    reject(bits("1"),8,1,4,2,1);reject(bits("1"),8,1,4,0,3);
    std::cout<<"Native TIFF fax: "<<good<<"/12 exact, "<<bad<<"/10 malformed rejected PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
