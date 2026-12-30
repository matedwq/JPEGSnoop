#include "av1_coeff_prefix.hpp"
#include <algorithm>
#include <bit>
namespace cpv {
namespace {
constexpr std::uint16_t zero_defaults[4][5][13]={
    {{31849,5892,12112,21935,20289,27473,32487,7654,19473,29984,9961,30242,32117},{31548,1549,10130,16656,18591,26308,32537,5403,18096,30003,16384,16384,16384},{29957,5391,18039,23566,22431,25822,32197,3778,15336,28981,16384,16384,16384},{17920,1818,7282,25273,10923,31554,32624,1366,15628,30462,146,5132,31657},{6308,117,1638,2161,16384,10923,30247,16384,16384,16384,16384,16384,16384}},
    {{30371,7570,13155,20751,20969,27067,32013,5495,17942,28280,16384,16384,16384},{31782,1836,10689,17604,21622,27518,32399,4419,16294,28345,16384,16384,16384},{31901,10311,18047,24806,23288,27914,32296,4215,15756,28341,16384,16384,16384},{26726,1045,11703,20590,18554,25970,31938,5583,21313,29390,641,22265,31452},{26584,188,8847,24519,22938,30583,32608,16384,16384,16384,16384,16384,16384}},
    {{29614,9068,12924,19538,17737,24619,30642,4119,16026,25657,16384,16384,16384},{31957,3230,11153,18123,20143,26536,31986,3050,14603,25155,16384,16384,16384},{32363,10692,19090,24357,24442,28312,32169,3648,15690,26815,16384,16384,16384},{30669,3832,11663,18889,19782,23313,31330,5124,18719,28468,3082,20982,29443},{28573,3183,17802,25977,26677,27832,32387,16384,16384,16384,16384,16384,16384}},
    {{26887,6729,10361,17442,15045,22478,29072,2713,11861,20773,16384,16384,16384},{31903,2044,7528,14618,16182,24168,31037,2786,11194,20155,16384,16384,16384},{32510,8430,17318,24154,23674,28789,32139,3440,13117,22702,16384,16384,16384},{31671,2056,11746,16852,18635,24715,31484,4656,16074,24704,1806,14645,25336},{31539,8433,20576,27904,27852,30026,32441,16384,16384,16384,16384,16384,16384}}
};
constexpr std::uint16_t set1_defaults[2][13][8]={
    {{1535,8035,9461,12751,23467,27825,32768,0},{564,3335,9709,10870,18143,28094,32768,0},{672,3247,3676,11982,19415,23127,32768,0},{5279,13885,15487,18044,23527,30252,32768,0},{4423,6074,7985,10416,25693,29298,32768,0},{1486,4241,9460,10662,16456,27694,32768,0},{439,2838,3522,6737,18058,23754,32768,0},{1190,4233,4855,11670,20281,24377,32768,0},{1045,4312,8647,10159,18644,29335,32768,0},{202,3734,4747,7298,17127,24016,32768,0},{447,4312,6819,8884,16010,23858,32768,0},{277,4369,5255,8905,16465,22271,32768,0},{3409,5436,10599,15599,19687,24040,32768,0}},
    {{1870,13742,14530,16498,23770,27698,32768,0},{326,8796,14632,15079,19272,27486,32768,0},{484,7576,7712,14443,19159,22591,32768,0},{1126,15340,15895,17023,20896,30279,32768,0},{655,4854,5249,5913,22099,27138,32768,0},{1299,6458,8885,9290,14851,25497,32768,0},{311,5295,5552,6885,16107,22672,32768,0},{883,8059,8270,11258,17289,21549,32768,0},{741,7580,9318,10345,16688,29046,32768,0},{110,7406,7915,9195,16041,23329,32768,0},{363,7974,9357,10673,15629,24474,32768,0},{153,7647,8112,9936,15307,19996,32768,0},{3511,6332,11165,15335,19323,23594,32768,0}}
};
constexpr std::uint16_t set2_defaults[3][13][6]={
    {{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0}},
    {{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0},{6554,13107,19661,26214,32768,0}},
    {{1127,12814,22772,27483,32768,0},{145,6761,11980,26667,32768,0},{362,5887,11678,16725,32768,0},{385,15213,18587,30693,32768,0},{25,2914,23134,27903,32768,0},{60,4470,11749,23991,32768,0},{37,3332,14511,21448,32768,0},{157,6320,13036,17439,32768,0},{119,6719,12906,29396,32768,0},{47,5537,12576,21499,32768,0},{269,6076,11258,23115,32768,0},{83,5615,12001,17228,32768,0},{1968,5556,12023,18547,32768,0}}
};
constexpr unsigned inv1[]{9,0,10,11,3,1,2},inv2[]{9,0,3,1,2};
constexpr unsigned inter_inv1[]{9,10,11,12,13,14,15,0,1,2,4,5,3,6,7,8},inter_inv2[]{9,10,11,0,1,2,4,5,3,6,7,8},inter_inv3[]{9,0};
constexpr std::uint16_t inter1_defaults[2][17]={{4458,5560,7695,9709,13330,14789,17537,20266,21504,22848,23934,25474,27727,28915,30631,32768,0},{1645,2573,4778,5711,7807,8622,10522,15357,17674,20408,22517,25010,27116,28856,30749,32768,0}};
constexpr std::uint16_t inter2_defaults[13]={770,2421,5225,12907,15819,18927,21561,24089,26595,28526,30529,32768,0};
constexpr std::uint16_t inter3_defaults[4][3]={{16384,32768,0},{4167,32768,0},{1998,32768,0},{748,32768,0}};
constexpr unsigned uv_types[]{0,1,2,0,3,1,2,2,1,3,1,2,3,0};
constexpr unsigned filter_dirs[]{0,1,2,6,0};
bool allowed(unsigned set,unsigned t){return t==0||(set&&(t<=3||t==9||(set==1&&(t==10||t==11))));}
}
unsigned av1_all_zero_context(const Av1CoeffContext& c){
    const auto g=av1_coeff_geometry(c.tx_size);
    if(c.plane>2||c.block_width<g.width||c.block_height<g.height||c.block_width>128||c.block_height>128||
       !std::has_single_bit(c.block_width)||!std::has_single_bit(c.block_height)||c.above.size()>g.width/4||c.left.size()>g.height/4)
        throw std::runtime_error("AV1 all_zero geometry");
    unsigned a=0,b=0;
    auto edge=[&](std::span<const Av1CoeffNeighbor> n){
        unsigned v=0;
        for(auto x:n){if(x.dc>2||x.level>255)throw std::runtime_error("AV1 coefficient neighbor");
            if(c.plane)v|=x.level|x.dc;else v=std::max(v,x.level);}
        return v;
    };
    a=edge(c.above);b=edge(c.left);
    if(c.plane)return 7u+unsigned(a!=0)+unsigned(b!=0)+3u*unsigned(c.block_width*c.block_height>g.width*g.height);
    if(c.block_width==g.width&&c.block_height==g.height)return 0;
    if(!a&&!b)return 1;
    if(!a||!b)return 2u+unsigned(std::max(a,b)>3);
    if(std::max(a,b)<=3)return 4;
    return std::min(a,b)<=3?5u:6u;
}
unsigned av1_intra_tx_set(unsigned sz,bool reduced){
    const auto g=av1_coeff_geometry(sz);
    if(std::max(g.width,g.height)>=32)return 0;
    return reduced||std::min(g.width,g.height)==16?2u:1u;
}
unsigned av1_chroma_tx_type(unsigned sz,bool reduced,bool lossless,unsigned uv){
    if(uv>13)throw std::runtime_error("AV1 chroma TX mode");
    const unsigned set=av1_intra_tx_set(sz,reduced);
    return !lossless&&allowed(set,uv_types[uv])?uv_types[uv]:0u;
}
unsigned av1_inter_tx_set(unsigned sz,bool reduced){
    const auto g=av1_coeff_geometry(sz);
    if(std::max(g.width,g.height)>32)return 0;
    if(reduced||std::max(g.width,g.height)==32)return 3;
    return std::min(g.width,g.height)==16?2u:1u;
}
unsigned av1_inter_chroma_tx_type(unsigned sz,bool reduced,bool lossless,unsigned t){
    if(t>15)throw std::runtime_error("AV1 inter chroma TX type");
    const unsigned set=av1_inter_tx_set(sz,reduced);
    if(lossless||!set)return 0;
    return (set==1||(set==2&&t<12)||(set==3&&(t==0||t==9)))?t:0u;
}
Av1CoeffPrefixCdfs::Av1CoeffPrefixCdfs(unsigned q):eob_(q){
    for(unsigned i=0;i<2;++i)std::copy_n(inter1_defaults[i],17,inter1_[i].begin());
    std::copy_n(inter2_defaults,13,inter2_.begin());
    for(unsigned i=0;i<4;++i)std::copy_n(inter3_defaults[i],3,inter3_[i].begin());
    const unsigned band=q<=20?0:q<=60?1:q<=120?2:3;
    for(unsigned i=0;i<5;++i)for(unsigned j=0;j<13;++j)zero_[i][j]={zero_defaults[band][i][j],32768,0};
    for(unsigned i=0;i<2;++i)for(unsigned j=0;j<13;++j)std::copy_n(set1_defaults[i][j],8,set1_[i][j].begin());
    for(unsigned i=0;i<3;++i)for(unsigned j=0;j<13;++j)std::copy_n(set2_defaults[i][j],6,set2_[i][j].begin());
}
bool Av1CoeffPrefixCdfs::all_zero(Av1RangeDecoder& d,const Av1CoeffContext& c){
    const unsigned ctx=av1_all_zero_context(c),sz=av1_coeff_geometry(c.tx_size).size_context;
    return d.symbol(zero_[sz][ctx])!=0;
}
unsigned Av1CoeffPrefixCdfs::luma_type(Av1RangeDecoder& d,unsigned sz,bool reduced,unsigned q,unsigned y,int filter){
    if(q>255||y>12||filter< -1||filter>4)throw std::runtime_error("AV1 luma TX mode");
    const auto g=av1_coeff_geometry(sz);
    const unsigned set=av1_intra_tx_set(sz,reduced);
    if(!set||!q)return 0;
    const unsigned sq=static_cast<unsigned>(std::bit_width(std::min(g.width,g.height)))-3u;
    const unsigned dir=filter<0?y:filter_dirs[filter];
    return set==1?inv1[d.symbol(set1_[sq][dir])]:inv2[d.symbol(set2_[sq][dir])];
}
unsigned Av1CoeffPrefixCdfs::inter_luma_type(Av1RangeDecoder& d,unsigned sz,bool reduced,unsigned q){
    if(q>255)throw std::runtime_error("AV1 inter TX Q");
    const unsigned set=av1_inter_tx_set(sz,reduced);
    if(!q||!set)return 0;
    const auto g=av1_coeff_geometry(sz);
    const unsigned sq=static_cast<unsigned>(std::bit_width(std::min(g.width,g.height)))-3u;
    if(set==1)return inter_inv1[d.symbol(inter1_[sq])];
    if(set==2)return inter_inv2[d.symbol(inter2_)];
    return inter_inv3[d.symbol(inter3_[sq])];
}
Av1CoeffPrefix read_av1_coeff_prefix(Av1RangeDecoder& d,Av1CoeffPrefixCdfs& bank,const Av1CoeffContext& c,bool reduced,bool lossless,unsigned q,unsigned y,int filter,unsigned uv){
    if(q>255||y>12||filter< -1||filter>4||(c.plane&&uv>13))throw std::runtime_error("AV1 coefficient prefix mode");
    if(bank.all_zero(d,c))return {true,0,0};
    // transform_type is signaled on luma with syntax Q>0; compute_tx_type
    // forces DCT_DCT for lossless even if transform_type had to be read.
    unsigned type=c.plane?av1_chroma_tx_type(c.tx_size,reduced,lossless,uv):bank.luma_type(d,c.tx_size,reduced,q,y,filter);
    if(lossless)type=0;
    return {false,type,bank.eob(d,c.tx_size,type,c.plane)};
}
} // namespace cpv
