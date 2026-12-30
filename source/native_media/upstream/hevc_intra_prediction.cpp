#include "hevc_intra_prediction.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
namespace cpv {
namespace {
int floor_div(int x,int d){return x>=0?x/d:-((-x+d-1)/d);}
// Normative HEVC angular magnitudes, indexed by distance from axis.
constexpr std::array<int,9> angles{0,2,5,9,13,17,21,26,32};
constexpr std::array<int,9> reciprocal{0,4096,1638,910,630,482,390,315,256};
}
std::vector<int> hevc_intra_predict(unsigned log,unsigned depth,unsigned component,
    unsigned mode,int corner,std::span<const int> top,std::span<const int> left){
    if(log<2||log>5||(depth!=8&&depth!=10&&depth!=12)||component>2||mode>34)
        throw std::runtime_error("HEVC intra prediction configuration");
    const int n=1<<log,maximum=(1<<depth)-1;
    auto valid=[&](int v){return v>=0&&v<=maximum;};
    if(top.size()!=unsigned(2*n)||left.size()!=unsigned(2*n)||!valid(corner)||
       !std::all_of(top.begin(),top.end(),valid)||!std::all_of(left.begin(),left.end(),valid))
        throw std::runtime_error("HEVC intra reference samples");
    std::vector<int> pixels(n*n);
    if(mode==0){
        for(int y=0;y<n;++y)for(int x=0;x<n;++x){
            int horizontal=(n-1-x)*left[y]+(x+1)*top[n];
            int vertical=(n-1-y)*top[x]+(y+1)*left[n];
            pixels[y*n+x]=(horizontal+vertical+n)/(2*n);
        }
    }else if(mode==1){
        int sum=n;
        for(int i=0;i<n;++i)sum+=top[i]+left[i];
        int dc=sum/(2*n);
        std::fill(pixels.begin(),pixels.end(),dc);
        if(!component&&n<32){
            pixels[0]=(left[0]+top[0]+2*dc+2)/4;
            for(int i=1;i<n;++i){
                pixels[i]=(top[i]+3*dc+2)/4;
                pixels[i*n]=(left[i]+3*dc+2)/4;
            }
        }
    }else{
        const bool vertical=mode>=18;
        int direction=vertical?int(mode)-26:10-int(mode);
        int magnitude=direction<0?-direction:direction;
        int angle=direction<0?-angles[magnitude]:angles[magnitude];
        auto main=vertical?top:left,side=vertical?left:top;
        std::array<int,97> storage{};
        int* ref=storage.data()+32;ref[0]=corner;
        for(int i=0;i<2*n;++i)ref[i+1]=main[i];
        if(angle<0){
            int limit=floor_div(n*angle,32);
            // The lowest prediction index is 1 + floor(n * angle / 32).
            // Extending one sample further can exceed the side reference.
            for(int i=-1;i>limit;--i){
                int j=((-i)*reciprocal[magnitude]+128)/256;
                if(unsigned(j)>side.size())throw std::runtime_error("HEVC angular reference");
                ref[i]=j?side[j-1]:corner;
            }
        }
        for(int y=0;y<n;++y)for(int x=0;x<n;++x){
            int along=vertical?x:y,across=vertical?y:x;
            int phase=(across+1)*angle,idx=floor_div(phase,32),frac=phase-32*idx;
            int k=along+idx+1;
            int pred=ref[k];
            if(frac)pred=((32-frac)*pred+frac*ref[k+1]+16)/32;
            pixels[y*n+x]=pred;
        }
        if(!component&&n<32&&(mode==10||mode==26)){
            for(int i=0;i<n;++i){
                int v=main[0]+floor_div(side[i]-corner,2);
                pixels[vertical?i*n:i]=std::clamp(v,0,maximum);
            }
        }
    }
    return pixels;
}
} // namespace cpv
