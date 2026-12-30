#include "av1_sgr.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
// Normative AV1 SGR parameter sets (radius 2, radius 1).
constexpr unsigned strength[16][2]={{140,3236},{112,2158},{93,1618},{80,1438},
    {70,1295},{58,1177},{47,1079},{37,996},{30,925},{25,863},
    {0,2589},{0,1618},{0,1177},{0,925},{56,0},{22,0}};
int rounded(std::int64_t v,unsigned bits){
    const auto den=std::int64_t(1)<<bits;v+=den/2;
    return static_cast<int>(v>=0?v/den:-((-v+den-1)/den));
}
struct LocalModel {int a{},b{};}; // complementary gain and mean term
// Integral sums of original bit-depth samples; use 64-bit squared sums.
struct Statistics {
    unsigned stride;
    std::vector<std::uint64_t> sum,square;
    Statistics(std::span<const std::uint16_t> src,unsigned w,unsigned h):
        stride(w+1),sum(std::size_t(w+1)*(h+1)),square(sum.size()){
        for(unsigned y=0;y<h;++y){
            std::uint64_t s=0,q=0;
            for(unsigned x=0;x<w;++x){
                const std::uint64_t v=src[std::size_t(y)*w+x];
                s+=v;q+=v*v;
                const auto i=std::size_t(y+1)*stride+x+1;
                sum[i]=sum[i-stride]+s;square[i]=square[i-stride]+q;
            }
        }
    }
    std::uint64_t window(const std::vector<std::uint64_t>& table,unsigned x,unsigned y,unsigned n)const{
        const auto i=std::size_t(y)*stride+x,j=i+std::size_t(n)*stride;
        return (table[j+n]-table[j])-(table[i+n]-table[i]);
    }
};
std::vector<LocalModel> models(const Statistics& stats,unsigned w,unsigned h,
    unsigned depth,unsigned radius,unsigned s){
    const unsigned side=2*radius+1,n=side*side,shift=depth-8,reciprocal=(4096+n/2)/n;
    std::vector<LocalModel> result(std::size_t(w+2)*(h+2));
    for(unsigned y=0;y<h+2;++y)for(unsigned x=0;x<w+2;++x){
        // Models are centered at output coordinates -1 through w/h.
        const auto sum=stats.window(stats.sum,x+2-radius,y+2-radius,side);
        const auto square=stats.window(stats.square,x+2-radius,y+2-radius,side);
        const auto a=std::int64_t(rounded(square,2*shift)),b=std::int64_t(rounded(sum,shift));
        const auto variance=std::max<std::int64_t>(0,a*n-b*b);
        const unsigned z=static_cast<unsigned>(std::min<std::int64_t>(255,(variance*s+(1<<19))>>20));
        // AV1 lookup is rounded 256/(z+1), with saturated endpoint values.
        const unsigned gain=z==255?0:std::min(255u,(256u+(z+1)/2)/(z+1));
        result[std::size_t(y)*(w+2)+x]={int(gain),rounded(std::int64_t(gain)*sum*reciprocal,12)};
    }
    return result;
}
int correction(const std::vector<LocalModel>& m,unsigned w,unsigned x,unsigned y,
    unsigned radius,int pixel){
    const unsigned stride=w+2;
    auto delta=[&](unsigned xx,unsigned yy){
        const auto& p=m[std::size_t(yy)*stride+xx];return p.b-p.a*pixel;
    };
    int sum=0;
    if(radius==1){
        for(unsigned j=0;j<3;++j)for(unsigned i=0;i<3;++i)
            sum+=delta(x+i,y+j)*((i==1||j==1)?4:3);
        return rounded(sum,9);
    }
    // Radius two is sampled on alternate model rows. Odd output rows
    // use the same model row; even output rows interpolate above/below.
    auto row=[&](unsigned yy){return 5*delta(x,yy)+6*delta(x+1,yy)+5*delta(x+2,yy);};
    if(y&1)return rounded(row(y+1),8);
    return rounded(row(y)+row(y+2),9);
}
}
std::vector<std::uint16_t> av1_sgr_filter(std::span<const std::uint16_t> halo,
    unsigned w,unsigned h,unsigned depth,unsigned set,const std::array<int,2>& xqd){
    if((depth!=8&&depth!=10&&depth!=12)||!w||w>384||!h||h>64||set>=16||
       halo.size()!=std::size_t(w+6)*(h+6)||xqd[0]<-96||xqd[0]>31||xqd[1]<-32||xqd[1]>95||
       (!strength[set][0]&&xqd[0]!=0)||(!strength[set][1]&&xqd[1]!=95))
        throw std::runtime_error("AV1 SGR geometry or parameters");
    const int max=(1<<depth)-1;
    for(auto v:halo)if(v>max)throw std::runtime_error("AV1 SGR sample range");
    const Statistics stats(halo,w+6,h+6);
    std::vector<LocalModel> r2,r1;
    if(strength[set][0])r2=models(stats,w,h,depth,2,strength[set][0]);
    if(strength[set][1])r1=models(stats,w,h,depth,1,strength[set][1]);
    const int weight0=xqd[0],weight1=128-xqd[0]-xqd[1];
    std::vector<std::uint16_t> out(std::size_t(w)*h);
    for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x){
        const int v=halo[std::size_t(y+3)*(w+6)+x+3];
        std::int64_t p=0;
        if(!r2.empty())p+=std::int64_t(weight0)*correction(r2,w,x,y,2,v);
        if(!r1.empty())p+=std::int64_t(weight1)*correction(r1,w,x,y,1,v);
        out[std::size_t(y)*w+x]=static_cast<std::uint16_t>(std::clamp(v+rounded(p,11),0,max));
    }
    return out;
}
}
