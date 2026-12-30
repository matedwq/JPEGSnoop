#include "av1_palette_map.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <numeric>
namespace cpv {
namespace {
// AV1 specification section 9.3 default palette color CDFs (terminal/count appended).
constexpr std::uint16_t defaults[2][7][5][7]={{{{28710},{16384},{10553},{27036},{31603}},{{27877,30490},{11532,25697},{6544,30234},{23018,28072},{31915,32385}},{{25572,28046,30045},{9478,21590,27256},{7248,26837,29824},{19167,24486,28349},{31400,31825,32250}},{{24779,26955,28576,30282},{8669,20364,24073,28093},{4255,27565,29377,31067},{19864,23674,26716,29530},{31646,31893,32147,32426}},{{23132,25407,26970,28435,30073},{7443,17242,20717,24762,27982},{6300,24862,26944,28784,30671},{18916,22895,25267,27435,29652},{31270,31550,31808,32059,32353}},{{23105,25199,26464,27684,28931,30318},{6950,15447,18952,22681,25567,28563},{7560,23474,25490,27203,28921,30708},{18544,22373,24457,26195,28119,30045},{31198,31451,31670,31882,32123,32391}},{{21689,23883,25163,26352,27506,28827,30195},{6892,15385,17840,21606,24287,26753,29204},{5651,23182,25042,26518,27982,29392,30900},{19349,22578,24418,25994,27524,29031,30448},{31028,31270,31504,31705,31927,32153,32392}}},{{{29089},{16384},{8713},{29257},{31610}},{{25257,29145},{12287,27293},{7033,27960},{20145,25405},{30608,31639}},{{24210,27175,29903},{9888,22386,27214},{5901,26053,29293},{18318,22152,28333},{30459,31136,31926}},{{22980,25479,27781,29986},{8413,21408,24859,28874},{2257,29449,30594,31598},{19189,21202,25915,28620},{31844,32044,32281,32518}},{{22217,24567,26637,28683,30548},{7307,16406,19636,24632,28424},{4441,25064,26879,28942,30919},{17210,20528,23319,26750,29582},{30674,30953,31396,31735,32207}},{{21239,23168,25044,26962,28705,30506},{6545,15012,18004,21817,25503,28701},{3448,26295,27437,28704,30126,31442},{15889,18323,21704,24698,26976,29690},{30988,31204,31479,31734,31983,32325}},{{21442,23288,24758,26246,27649,28980,30563},{5863,14933,17552,20668,23683,26411,29273},{3415,25810,26877,27990,29223,30394,31618},{17965,20084,22232,23974,26274,28402,30390},{31190,31329,31516,31679,31825,32026,32322}}}};
Av1PaletteMap read_map(Av1RangeDecoder& d,Av1PaletteMapCdfs& cdfs,unsigned n,unsigned w,unsigned h,unsigned vw,unsigned vh,bool uv){
    if(n<2||n>8||!w||!h||w>64||h>64||!vw||!vh||vw>w||vh>h)throw std::runtime_error("AV1 palette map geometry");
    Av1PaletteMap out{w,h,vw,vh,std::vector<unsigned>(w*h)};
    auto& bank=cdfs.rows[uv][n-2];
    const unsigned bits=std::bit_width(n),cut=(1u<<bits)-n;
    const auto v=d.literal(bits-1);
    out.indices[0]=v<cut?v:2*v-cut+d.boolean();
    constexpr int contexts[]{-1,-1,0,-1,-1,4,3,2,1};
    for(unsigned sum=1;sum<vw+vh-1;++sum){
        const unsigned first=sum>=vh?sum-vh+1:0;
        for(unsigned col=std::min(sum,vw-1)+1;col>first;){
            --col;const unsigned row=sum-col,i=row*w+col;
            std::array<unsigned,8> score{},order{};
            std::iota(order.begin(),order.end(),0u);
            if(col)score[out.indices[i-1]]+=2;
            if(row)score[out.indices[i-w]]+=2;
            if(row&&col)++score[out.indices[i-w-1]];
            std::stable_sort(order.begin(),order.begin()+n,[&](unsigned a,unsigned b){return score[a]>score[b];});
            unsigned hash=score[order[0]]+2*score[order[1]]+2*score[order[2]];
            if(hash>8||contexts[hash]<0)throw std::runtime_error("AV1 palette context");
            auto& c=bank[contexts[hash]];
            out.indices[i]=order[d.symbol(std::span<std::uint16_t>(c).first(n+1))];
        }
    }
    for(unsigned row=0;row<vh;++row)for(unsigned col=vw;col<w;++col)out.indices[row*w+col]=out.indices[row*w+vw-1];
    for(unsigned row=vh;row<h;++row)std::copy_n(out.indices.begin()+(vh-1)*w,w,out.indices.begin()+row*w);
    return out;
}
}
Av1PaletteMapCdfs::Av1PaletteMapCdfs(){
    for(unsigned p=0;p<2;++p)for(unsigned n=2;n<=8;++n)for(unsigned c=0;c<5;++c){
        auto& row=rows[p][n-2][c];
        std::copy_n(defaults[p][n-2][c],n-1,row.begin());row[n-1]=32768;
    }
}
Av1PaletteMaps read_av1_palette_maps(Av1RangeDecoder& d,Av1PaletteMapCdfs& bank,const Av1Sequence& s,const Av1FramePrefix& f,const Av1FirstBlock& b,const Av1IntraTools& t,unsigned row,unsigned col){
    Av1PaletteMaps out;out.deferred_intrabc=t.deferred_intrabc;
    if(t.deferred_intrabc){if(!t.y.empty()||!t.u.empty()||!t.v.empty())throw std::runtime_error("AV1 IntraBC palette");return out;}
    if(t.y.empty()&&t.u.empty()&&t.v.empty())return out;
    if(s.sx>1||s.sy>1||row>=f.mi_rows||col>=f.mi_cols||!b.mi_width||!b.mi_height||b.mi_width>16||b.mi_height>16||t.u.size()!=t.v.size()||(s.mono&&!t.u.empty()))throw std::runtime_error("AV1 palette map context");
    unsigned w=b.mi_width*4,h=b.mi_height*4,vw=std::min(b.mi_width,f.mi_cols-col)*4,vh=std::min(b.mi_height,f.mi_rows-row)*4;
    if(!t.y.empty())out.y=read_map(d,bank,static_cast<unsigned>(t.y.size()),w,h,vw,vh,false);
    if(!t.u.empty()){
        w>>=s.sx;h>>=s.sy;vw>>=s.sx;vh>>=s.sy;
        if(w<4){w+=2;vw+=2;}if(h<4){h+=2;vh+=2;}
        out.uv=read_map(d,bank,static_cast<unsigned>(t.u.size()),w,h,vw,vh,true);
    }
    return out;
}
Av1PaletteMaps read_av1_palette_maps(Av1RangeDecoder& d,const Av1Sequence& s,const Av1FramePrefix& f,const Av1FirstBlock& b,const Av1IntraTools& t,unsigned row,unsigned col){
    Av1PaletteMapCdfs bank;
    return read_av1_palette_maps(d,bank,s,f,b,t,row,col);
}
}
