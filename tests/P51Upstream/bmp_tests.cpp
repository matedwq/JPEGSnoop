#include "bmp.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>
int main() {
    std::vector<std::uint8_t> b(62);
    auto put=[&](int p,std::uint32_t v){for(int i=0;i<4;++i)b[p+i]=static_cast<std::uint8_t>(v>>(i*8));};
    auto check=[](bool v){if(!v) throw std::runtime_error("test failed");};
    b[0]='B';b[1]='M';put(2,62);put(10,54);put(14,40);put(18,1);put(22,2);b[26]=1;b[28]=24;
    b[54]=10;b[55]=20;b[56]=30;b[58]=40;b[59]=50;b[60]=60;
    try {
        auto i=cpv::decode_bmp(b);check(i.width==1 && i.height==2);
        check(i.pixels==std::vector<std::uint8_t>{40,50,60,255,10,20,30,255});
        put(22,0xfffffffeu); i=cpv::decode_bmp(b);check(i.pixels[0]==10 && i.pixels[4]==40);
        b[28]=32;i=cpv::decode_bmp(b);check(i.pixels[3]==255 && i.pixels[4]==40);
        auto reject=[&](){try{cpv::decode_bmp(b);}catch(const std::runtime_error&){return;}throw std::runtime_error("accepted invalid BMP");};
        put(18,0x7fffffffu);reject();put(18,1);put(10,0);reject();put(10,54);
        b.pop_back();reject();b.resize(20);reject();
        std::cout<<"Native BMP checks passed\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
