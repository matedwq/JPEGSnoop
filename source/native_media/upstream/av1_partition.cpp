#include "av1_partition.hpp"
namespace cpv {
namespace {
constexpr std::array<std::array<std::uint16_t,11>,20> defaults{{
    {19132,25510,30392,32768,0},
    {13928,19855,28540,32768,0},
    {12522,23679,28629,32768,0},
    {9896,18783,25853,32768,0},
    {15597,20929,24571,26706,27664,28821,29601,30571,31902,32768,0},
    {7925,11043,16785,22470,23971,25043,26651,28701,29834,32768,0},
    {5414,13269,15111,20488,22360,24500,25537,26336,32117,32768,0},
    {2662,6362,8614,20860,23053,24778,26436,27829,31171,32768,0},
    {18462,20920,23124,27647,28227,29049,29519,30178,31544,32768,0},
    {7689,9060,12056,24992,25660,26182,26951,28041,29052,32768,0},
    {6015,9009,10062,24544,25409,26545,27071,27526,32047,32768,0},
    {1394,2208,2796,28614,29061,29466,29840,30185,31899,32768,0},
    {20137,21547,23078,29566,29837,30261,30524,30892,31724,32768,0},
    {6732,7490,9497,27944,28250,28515,28969,29630,30104,32768,0},
    {5945,7663,8348,28683,29117,29749,30064,30298,32238,32768,0},
    {870,1212,1487,31198,31394,31574,31743,31881,32332,32768,0},
    {27899,28219,28529,32484,32539,32619,32639,32768,0},
    {6607,6990,8268,32060,32219,32338,32371,32768,0},
    {5429,6676,7122,32027,32227,32531,32582,32768,0},
    {711,966,1172,32448,32538,32617,32664,32768,0}
}};
}
Av1PartitionCdfs::Av1PartitionCdfs():rows_(defaults){}
std::span<std::uint16_t> Av1PartitionCdfs::row(unsigned bsl,unsigned context){
    if(bsl<1||bsl>5||context>3)throw std::runtime_error("AV1 partition CDF context");
    return std::span<std::uint16_t>(rows_[(bsl-1)*4+context]).first(bsl==1?5:bsl==5?9:11);
}
Av1Partition read_av1_partition(Av1RangeDecoder& decoder,Av1PartitionCdfs& bank,
    unsigned bsl,unsigned context,bool has_rows,bool has_cols){
    if(bsl>5||context>3)throw std::runtime_error("AV1 partition context");
    if(!bsl)return Av1Partition::none;
    auto cdf=bank.row(bsl,context);
    if(has_rows&&has_cols)return static_cast<Av1Partition>(decoder.symbol(cdf));
    if(!has_rows&&!has_cols)return Av1Partition::split;
    if(bsl==1)throw std::runtime_error("AV1 partial 8x8 partition context");
    auto probability=[&](unsigned s){return unsigned(cdf[s])-unsigned(s?cdf[s-1]:0);};
    unsigned sum=probability(3)+probability(4)+probability(6);
    if(has_cols){
        sum+=probability(2)+probability(7);
        if(bsl!=5)sum+=probability(9);
    }else{
        sum+=probability(1)+probability(5);
        if(bsl!=5)sum+=probability(8);
    }
    std::array<std::uint16_t,3> edge{static_cast<std::uint16_t>(32768-sum),32768,0};
    // Edge probability is a temporary CDF, never adapt the original bank.
    return decoder.symbol(edge)?Av1Partition::split:has_cols?Av1Partition::horz:Av1Partition::vert;
}
}
