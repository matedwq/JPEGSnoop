#include "webp_vp8.hpp"
#include <iostream>
#include <stdexcept>
void req(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
int main(){try{
    cpv::Vp8TransformBlock b{};
    for(int dc:{-17,-8,-4,-1,0,1,4,8,17,1024}){
        b[0]=dc;auto d=cpv::vp8_inverse_dct(b);auto w=cpv::vp8_inverse_wht(b);
        for(auto v:d)req(v==((dc+4)>>3),"DCT DC");
        for(auto v:w)req(v==((dc+3)>>3),"WHT DC");
    }
    // Independent matrix multiplication, not the production butterfly.
    // Exercise all 16 coefficient locations (including asymmetric AC terms),
    // both signs, rounding boundaries, and combined dense coefficients.
    constexpr int H[4][4]={{1,1,1,1},{1,1,-1,-1},{1,-1,-1,1},{1,-1,1,-1}};
    auto verifyWht=[&](const cpv::Vp8TransformBlock& in){
        const auto got=cpv::vp8_inverse_wht(in);
        for(unsigned y=0;y<4;++y)for(unsigned x=0;x<4;++x){
            std::int64_t sum=3;
            for(unsigned j=0;j<4;++j)for(unsigned i=0;i<4;++i)
                sum+=std::int64_t(H[y][j])*in[j*4+i]*H[x][i];
            const auto want=sum>=0?sum/8:-((-sum+7)/8);
            req(got[y*4+x]==want,"WHT matrix order/rounding");
        }
    };
    unsigned whtCases=0;
    for(unsigned k=0;k<16;++k)for(int v:{-1024,-17,-8,-1,1,8,17,1024}){
        cpv::Vp8TransformBlock input{};input[k]=v;verifyWht(input);++whtCases;
    }
    for(unsigned seed=0;seed<32;++seed){
        cpv::Vp8TransformBlock input{};
        for(unsigned i=0;i<16;++i)input[i]=static_cast<int>((i*73+seed*101+i*seed*29)%4096)-2048;
        verifyWht(input);++whtCases;
    }
    req(whtCases==160,"WHT census");
    std::cout<<"Native VP8 WHT matrix oracle: "<<whtCases<<"/160 exact, all basis vectors and dense signed AC PASS\n";
    std::array<std::uint8_t,8> t{10,20,30,40,50,60,70,80};
    std::array<std::uint8_t,4> l{90,100,110,120};
    auto p=cpv::vp8_predict4(0,t,l,35);for(auto v:p)req(v==65,"DC predictor");
    p=cpv::vp8_predict4(1,t,l,35);req(p[0]==65&&p[15]==125,"TM predictor");
    p=cpv::vp8_predict4(4,t,l,35);req(p[0]==20&&p[15]==78,"LD predictor");
    p=cpv::vp8_predict4(9,t,l,35);req(p[0]==95&&p[15]==120,"HU predictor");
    cpv::Vp8ResidualFrame f;f.modes.header.width=17;f.modes.header.height=19;f.modes.mb_width=2;f.modes.mb_height=2;
    f.modes.macroblocks.resize(4);f.residuals.resize(4);
    for(auto& q:f.quant)q=cpv::vp8_quant_matrix(f.modes.header,0);
    for(auto& r:f.residuals)r.has_y2=true;
    auto yuv=cpv::reconstruct_vp8(f);
    for(auto* q:{&yuv.y,&yuv.u,&yuv.v})for(auto v:q->pixels)req(v==128,"zero residual frame");
    req(yuv.y.width==17&&yuv.y.height==19&&yuv.u.width==9&&yuv.u.height==10,"odd dimensions");
    std::cout<<"Native VP8 reconstruction: inverse DC, predictor edges and odd padded frame PASS\n";return 0;
}catch(const std::exception& ex){std::cerr<<ex.what()<<'\n';return 1;}}
