#include "tiff_predictor.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>
using Bytes=std::vector<std::uint8_t>;
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
int main(){try{
    unsigned good=0,bad=0;
    for(unsigned depth:{8u,16u})for(unsigned stride:{1u,2u,3u,4u})for(bool little:{false,true}){
        const unsigned mask=depth==8?255:65535;
        Bytes delta,want;
        auto put=[&](Bytes& b,unsigned v){
            if(depth==8)b.push_back(static_cast<std::uint8_t>(v));
            else for(unsigned k=0;k<2;++k)b.push_back(static_cast<std::uint8_t>(v>>(8*(little?k:1-k))));
        };
        for(unsigned y=0;y<5;++y)for(unsigned x=0;x<9;++x)for(unsigned c=0;c<stride;++c){
            auto value=[&](unsigned xx){return (xx*40503u+y*1949u+c*8191u+mask-3)&mask;};
            put(want,value(x));put(delta,x?(value(x)-value(x-1))&mask:value(x));
        }
        cpv::undo_tiff_predictor2(delta,9*stride*(depth/8),depth,stride,little);
        require(delta==want,"predictor row/channel/word exact");++good;
    }
    auto reject=[&](Bytes b,std::size_t row,unsigned depth,unsigned stride){
        bool rejected=false;try{cpv::undo_tiff_predictor2(b,row,depth,stride,true);}
        catch(const std::runtime_error&){rejected=true;}
        require(rejected,"malformed predictor accepted");++bad;
    };
    reject({},4,8,1);reject({1},0,8,1);reject({1,2},2,4,1);
    reject({1,2},2,8,0);reject({1,2},2,8,5);reject({1,2,3},2,8,1);
    reject({1,2,3},3,16,1);reject({1,2,3,4},4,16,3);
    std::cout<<"TIFF Predictor2: "<<good<<"/16 exact, "<<bad<<"/8 malformed rejected PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
