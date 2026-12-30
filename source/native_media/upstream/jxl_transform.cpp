#include "jxl_transform.hpp"
#include "jxl_basis.hpp"
#include <numbers>
#include <numeric>
namespace cpv::jxl {
namespace {
// Default frequency bands of ISO/IEC 18181-1. First entry is absolute,
// subsequent entries specify multiplicative changes.
constexpr double bands[][3][8]={
 {{3150,0,-.4,-.4,-.4,-2},{560,0,-.3,-.3,-.3,-.3},{512,-2,-1,0,-1,-2}},
 {{2200,0,0,0},{392,0,0,0},{112,-.25,-.25,-.5}},
 {{8996.873,-1.3000778,-.4942453,-.43909377,-.6350102,-.9017726,-1.6162099},{3191.4836,-.67424583,-.80745816,-.4492584,-.3586544,-.3132239,-.37615025},{1157.504,-2.0531423,-1.4,-.5068713,-.4270873,-1.4856834,-4.920914}},
 {{15718.408,-1.025,-.98,-.9012,-.4,-.48819396,-.421064,-.27},{7305.7637,-.8041958,-.76330364,-.5566038,-.49785304,-.43699592,-.40180868,-.27321684},{3803.5317,-3.0607336,-2.041327,-2.023565,-.54953897,-.4,-.4,-.3}},
 {{7240.7734,-.7,-.7,-.2,-.2,-.2,-.5},{1448.1547,-.5,-.5,-.5,-.2,-.2,-.2},{506.85413,-1.4,-.2,-.5,-.5,-1.5,-3.6}},
 {{16283.249,-1.7812846,-1.6309059,-1.0382179,-.85,-.7,-.9,-1.2360638},{5089.1577,-.3200494,-.3536285,-.3034,-.61,-.5,-.5,-.6},{3397.7761,-.32132736,-.3450762,-.7034,-.9,-1,-1,-1.1754606}},
 {{13844.971,-.971138,-.658,-.42026,-.22712,-.2206,-.226,-.6},{4798.964,-.6112531,-.8377079,-.7901486,-.26927274,-.38272768,-.22924222,-.20719099},{1807.2369,-1.2,-1.2,-.7,-.7,-.7,-.4,-.5}},
 {{1,-1.025,-.78,-.65012,-.19041574,-.20819396,-.421064,-.32733846},{1,-.30419582,-.36330363,-.3566038,-.34430745,-.33699593,-.30180866,-.27321684},{1,-1.2,-1.2,-.8,-.7,-.7,-.4,-.5}},
 {{2198.0505,-.96269625,-.7619425,-.65511405},{764.36554,-.926302,-.967523,-.2784529},{527.10754,-1.4594386,-1.4500821,-1.5843723}}
};
constexpr double large[6][3]={{23966.166,8380.191,4493.024},{15358.898,5597.3604,2919.9617},{47932.332,16760.383,8986.048},{30717.797,11194.721,5839.9233},{95864.664,33520.766,17972.096},{61435.594,24209.441,12979.847}};
double radial(unsigned id,unsigned c,double r){
    unsigned steps=id==0?5:id==1||id==8?3:id==2||id==4?6:7;
    const double* q=bands[id][c];
    double v=q[0],f=r*steps;
    for(unsigned i=1;i<=steps&&f>0;++i,f-=1){
        double m=q[i]<0?1/(1-q[i]):1+q[i];
        v*=f>=1?m:std::pow(m,f);
    }
    return v;
}
using Array=List<float>;
constexpr double pi=std::numbers::pi;
const Array& basis(unsigned n,bool forward){
    static const auto matrices=[](){
        std::array<Array,18> out;
        for(unsigned l=0;l<=8;l++){
            unsigned m=1u<<l;
            auto& a=out[l];auto& b=out[9+l];a.resize(m*m);b.resize(m*m);
            for(unsigned x=0;x<m;x++)for(unsigned k=0;k<m;k++){
                float v=k?float(std::numbers::sqrt2*std::cos(pi*(x+.5)*k/m)):1.f;
                a[x*m+k]=v;b[k*m+x]=v/float(m);
            }
        }
        return out;
    }();
    return matrices.at(std::countr_zero(n)+(forward?9:0));
}
void cosine(Array& a,unsigned w,unsigned h,bool forward=false){
    // Common 8x8 blocks need no heap scratch. Skip only trailing
    // zero coefficients and keep the summation order for nonzero terms.
    if(!forward&&w==8&&h==8){
        const auto& mat=basis(8,false);
        auto pass=[&](const float* src,float* dst){
            for(unsigned r=0;r<8;++r,src+=8){
                unsigned count=8;
                while(count>1&&src[count-1]==0.f)--count;
                if(count==1){
                    for(unsigned x=0;x<8;++x)dst[8*x+r]=src[0];
                }else for(unsigned x=0;x<8;++x)
                    dst[8*x+r]=std::inner_product(src,src+count,mat.data()+8*x,0.f);
            }
        };
        float scratch[64];
        pass(a.data(),scratch);pass(scratch,a.data());
        return;
    }
    Array tmp(w*h);
    auto pass=[&](const Array& src,Array& dst,unsigned n,unsigned rows){
        const auto& mat=basis(n,forward);
        for(unsigned r=0;r<rows;r++){
            const float* data=src.data()+r*n;
            for(unsigned x=0;x<n;x++)dst[x*rows+r]=std::inner_product(data,data+n,mat.data()+x*n,0.f);
        }
    };
    pass(a,tmp,w,h);pass(tmp,a,h,w);
}
void lift(Array& a,unsigned n){
    float tmp[64]{};
    for(unsigned y=0;y<n;y++)for(unsigned x=0;x<n;x++){
        unsigned base=y/2*8+x/2;
        float sx=y%2?-1.f:1.f,sy=x%2?-1.f:1.f;
        tmp[8*y+x]=a[base]+sx*a[base+n/2]+sy*(a[base+4*n]+sx*a[base+4*n+n/2]);
    }
    for(unsigned y=0;y<n;y++)std::copy_n(tmp+y*8,n,a.begin()+8*y);
}
void special(Array& a,unsigned kind){
    if(kind==2){for(unsigned s:{2u,4u,8u})lift(a,s);return;}
    if(kind==1||kind==3){
        lift(a,2);auto src=a;
        for(unsigned i=0;i<4;i++){
            Array t(16);
            for(unsigned j=0;j<16;j++){
                unsigned k=kind==1?j:j%4*4+j/4;
                t[j]=src[(i/2+k/4*2)*8+i%2+k%4*2];
            }
            if(kind==3)cosine(t,4,4);
            else {
                float m=t[0]-std::accumulate(t.begin()+1,t.end(),0.f)/16;
                t[0]=t[5];t[5]=0;for(auto& x:t)x+=m;
            }
            for(unsigned j=0;j<16;j++)a[(i/2*4+j/4)*8+i%2*4+j%4]=t[j];
        }
        return;
    }
    Array src=a;
    if(kind<=13){
        for(unsigned r=0;r<2;++r){
            Array t(32);
            for(unsigned i=0;i<32;++i)t[i]=src[(i/8*2+r)*8+i%8];
            t[0]=src[0]+(r?-src[8]:src[8]);cosine(t,8,4);
            for(unsigned i=0;i<32;++i)a[kind==12?r*32+i:i%8*8+i/8+r*4]=t[i];
        }
        return;
    }
    unsigned fx=(kind-14)%2,fy=(kind-14)/2;
    Array base(16),other(16),half(32);
    for(unsigned i=0;i<16;i++){
        base[i]=src[i/4*16+i%4*2];
        other[i]=src[i%4*16+i/4*2+1];
    }
    for(unsigned i=0;i<32;i++)half[i]=src[i/8*16+8+i%8];
    base[0]=4*(src[0]+src[1]+src[8]);other[0]=src[0]-src[1]+src[8];half[0]=src[0]-src[8];
    cosine(other,4,4);cosine(half,8,4);
    for(unsigned i=0;i<16;i++){
        unsigned x=i%4,y=i/4;
        a[(fy?7-y:y)*8+(fx?7-x:x)]=std::inner_product(base.begin(),base.end(),afvMatrix[i],0.f);
        a[(fy*4+y)*8+(1-fx)*4+x]=other[i];
    }
    std::copy(half.begin(),half.end(),a.begin()+(1-fy)*32);
}
}
float quantWeight(unsigned kind,unsigned c,unsigned x,unsigned y){
    auto [w,h,order]=shapes[kind];
    double gain=1;
    if(order==1){
        if(kind==1){
            constexpr float q[3][2]={{280,3160},{60,864},{18,200}};
            return 1/q[c][x<2&&y<2];
        }
        if(kind==2){
            constexpr float q[3][6]={{3840,2560,1280,640,480,300},{960,640,320,180,140,120},{640,320,128,64,32,16}};
            unsigned k=std::bit_width(std::max({x,y,1u}))-1;
            return 1/q[c][2*k+((x>>k)&(y>>k))];
        }
        if(kind>=14&&((x==1&&!y)||(!x&&y==1)))return 1.f/(c==0?3072:c==1?1024:384);
        if(kind>=14&&!(x%2||y%2)){
            if(x<=2&&y<=2)return 1.f/(c==0?256:c==1?50:12);
            constexpr double freq[]={0,0,.8517779,5.3777843,0,0,4.734748,5.4492455,1.659827,4,7.275749,10.423227,2.6629324,7.6306577,8.962389,12.971662};
            return c==0?1.f/414:c==1?1.f/58:float(std::pow(1.25,3*(freq[y/2*4+x/2]-.8517779)/12.119885)/22);
        }
        bool wide=kind==12||kind==13||(kind>=14&&y%2);
        return float(1/radial(wide?8:1,c,std::hypot(wide?x/7.:double(x/2)/3,double(y/2)/3)/1.41421456));
    }
    if(order>=7){gain=large[order-7][c];order=7;}
    return float(1/(gain*radial(order,c,std::hypot(double(x)/(8*w-1),double(y)/(8*h-1))/1.41421456)));
}
void inverse(List<float>& a,unsigned kind,unsigned c,const Grid& low,unsigned stride,unsigned index){
    auto [w,h,order]=shapes[kind];
    if(w*h==1)a[0]=low[index][c];
    else{
        Array lf(w*h);
        for(unsigned j=0;j<w*h;++j)lf[j]=low[index+(j/w)*stride+j%w][c];
        cosine(lf,w,h,true);
        auto scale=[](unsigned k,unsigned n){
            if(!k)return 1.;
            return 8*std::sin(pi*k/(16*n))/std::sin(pi*k/(2*n));
        };
        for(unsigned y=0;y<h;++y)for(unsigned x=0;x<w;++x)
            a[y*w*8+x]=float(lf[y*w+x]*scale(x,w)*scale(y,h));
    }
    if(order==1)special(a,kind);
    else cosine(a,w*8,h*8);
}
}
