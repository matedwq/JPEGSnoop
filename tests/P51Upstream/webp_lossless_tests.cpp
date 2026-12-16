#include "webp_lossless.hpp"
#include <iostream>
#include <stdexcept>
using B=std::vector<std::uint8_t>;
struct Writer{
    B b{0x2f};unsigned pos=0;
    void bits(unsigned v,unsigned n){
        for(unsigned i=0;i<n;++i,++pos){if(pos%8==0)b.push_back(0);b.back()|=static_cast<std::uint8_t>(((v>>i)&1)<<(pos%8));}
    }
    void single(unsigned s){bits(1,1);bits(0,1);bits(s>1,1);bits(s,s>1?8:1);}
    void header(unsigned w,unsigned h){bits(w-1,14);bits(h-1,14);bits(1,1);bits(0,3);bits(0,1);bits(0,1);bits(0,1);}
};
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
int main(){try{
    unsigned valid=0,invalid=0;
    auto reject=[&](const B& b){bool no=false;try{(void)cpv::decode_webp_lossless(b);}catch(const std::runtime_error&){no=true;}require(no,"invalid VP8L accepted");++invalid;};
    for(unsigned w:{1u,2u,17u,257u})for(unsigned h:{1u,7u})for(unsigned a:{0u,1u,128u,255u}){
        Writer f;f.header(w,h);f.single(9);f.single(71);f.single(19);f.single(a);f.single(0);
        auto im=cpv::decode_webp_lossless(f.b);
        require(im.width==w&&im.height==h&&im.pixels.size()==std::size_t(w)*h*4,"dimensions");
        for(std::size_t i=0;i<im.pixels.size();i+=4)require(im.pixels[i]==19&&im.pixels[i+1]==9&&im.pixels[i+2]==71&&im.pixels[i+3]==a,"constant pixel");
        ++valid;for(std::size_t n=0;n<f.b.size();++n)reject(B(f.b.begin(),f.b.begin()+n));
    }
    Writer f;f.header(1,1);f.single(7);f.single(1);f.single(2);f.single(255);f.single(0);
    auto bad=f.b;bad[4]|=0x20;reject(bad);bad=f.b;bad[5]|=1;reject(bad);bad=f.b;bad[5]|=4;reject(bad);
    bad=f.b;bad[5]=2;reject(bad); // enabled cache, invalid size 0
    // A separate entropy image selects one of two groups in four-pixel blocks.
    Writer multi;
    multi.bits(8,14);multi.bits(4,14);multi.bits(1,1);multi.bits(0,3);
    multi.bits(0,1);multi.bits(0,1);multi.bits(1,1);multi.bits(0,3);
    multi.bits(0,1); // entropy image cache absent, no meta marker
    multi.bits(1,1);multi.bits(1,1);multi.bits(0,1);multi.bits(0,1);multi.bits(1,8);
    multi.single(0);multi.single(0);multi.single(255);multi.single(0);
    for(unsigned i=0;i<6;++i)multi.bits(i%2,1);
    for(unsigned group=0;group<2;++group){
        multi.single(9+group*20);multi.single(71);multi.single(19);multi.single(128);multi.single(0);
    }
    auto m=cpv::decode_webp_lossless(multi.b);
    require(m.width==9&&m.height==5,"spatial dimensions");
    for(unsigned y=0;y<5;++y)for(unsigned x=0;x<9;++x){
        const auto at=(y*9+x)*4,id=((y/4)*3+x/4)%2;
        require(m.pixels[at]==19&&m.pixels[at+1]==9+id*20&&m.pixels[at+2]==71&&m.pixels[at+3]==128,"spatial selection");
    }
    for(std::size_t k=0;k<multi.b.size();++k)reject(B(multi.b.begin(),multi.b.begin()+k));
    Writer tooMany;
    tooMany.bits(0,14);tooMany.bits(0,14);tooMany.bits(1,1);tooMany.bits(0,3);
    tooMany.bits(0,1);tooMany.bits(0,1);tooMany.bits(1,1);tooMany.bits(0,3);
    tooMany.bits(0,1);tooMany.single(0);tooMany.single(16);tooMany.single(0);tooMany.single(255);tooMany.single(0);
    reject(tooMany.b); // entropy id 4096 -> 4097 groups, over policy budget
    Writer sg;sg.bits(2,14);sg.bits(1,14);sg.bits(1,1);sg.bits(0,3);
    sg.bits(1,1);sg.bits(2,2);sg.bits(0,1);sg.bits(0,1);sg.bits(0,1);
    sg.single(200);sg.single(100);sg.single(130);sg.single(128);sg.single(0);
    auto restored=cpv::decode_webp_lossless(sg.b);
    require(restored.width==3&&restored.height==2,"subtract green dimensions");
    for(std::size_t i=0;i<restored.pixels.size();i+=4)
        require(restored.pixels[i]==74&&restored.pixels[i+1]==200&&restored.pixels[i+2]==44&&restored.pixels[i+3]==128,"subtract green modulo");
    Writer dup;dup.bits(0,14);dup.bits(0,14);dup.bits(0,1);dup.bits(0,3);
    dup.bits(1,1);dup.bits(2,2);dup.bits(1,1);dup.bits(2,2);
    reject(dup.b);
    Writer reserved;reserved.bits(0,14);reserved.bits(0,14);reserved.bits(0,1);reserved.bits(0,3);
    reserved.bits(1,1);reserved.bits(0,2);reserved.bits(0,3);reserved.bits(0,1);
    reserved.single(14);reserved.single(0);reserved.single(0);reserved.single(255);reserved.single(0);
    reject(reserved.b);
    std::cout<<"Native VP8L transform: subtract-green exact; duplicate and invalid predictor rejected PASS\n";
    std::cout<<"Native VP8L spatial entropy: 45/45 pixels exact, group budget and truncation rejection PASS\n";
    std::cout<<"Native VP8L entropy: "<<valid<<" exact constants, "<<invalid<<" malformed/truncated/unsupported rejected PASS\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
