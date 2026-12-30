#include "jxl_transform.hpp"
#include "heif_icc.hpp"
#include "heif_parallel.hpp"
namespace cpv::jxl {
namespace {
int edge(int i,int n){if(unsigned(i)<unsigned(n))return i;
    i=std::abs(i<0?i+1:i)%(n*2);
    return i<n?i:2*n-i-1;}
// ISO/IEC 18181-1 default upsampling coefficients, upper triangle in
// phase-major order. These fixed numbers are part of the bitstream definition.
constexpr float kernel2[]={
    -0.01716200f, -0.03452303f, -0.04022174f, -0.02921014f, -0.00624645f, 0.14111091f,
    0.28896755f, 0.00278718f, -0.01610267f, 0.56661550f, 0.03777607f, -0.01986694f,
    -0.03144731f, -0.01185068f, -0.00213539f,
};
constexpr float kernel4[]={
    -0.02419067f, -0.03491987f, -0.03693351f, -0.03094285f, -0.00529785f, -0.01663432f,
    -0.03556863f, -0.03888905f, -0.03516850f, -0.00989469f, 0.23651958f, 0.33392945f,
    -0.01073543f, -0.01313181f, -0.03556694f, 0.13048175f, 0.40103025f, 0.03951150f,
    -0.02077584f, 0.46914198f, -0.00209270f, -0.01484589f, -0.04064806f, 0.18942530f,
    0.56279892f, 0.06674400f, -0.02335494f, -0.03551682f, -0.00754830f, -0.02267919f,
    -0.02363578f, 0.00315804f, -0.03399098f, -0.01359519f, -0.00091653f, -0.00335467f,
    -0.01163294f, -0.01610294f, -0.00974088f, -0.00191622f, -0.01095446f, -0.03198464f,
    -0.04455121f, -0.02799790f, -0.00645912f, 0.06390599f, 0.22963888f, 0.00630981f,
    -0.01897349f, 0.67537268f, 0.08483369f, -0.02534994f, -0.02205197f, -0.01667999f,
    -0.00384443f,
};
constexpr float kernel8[]={
    -0.02928613f, -0.03706353f, -0.03783812f, -0.03324558f, -0.00447632f, -0.02519406f,
    -0.03752601f, -0.03901508f, -0.03663285f, -0.00646649f, -0.02066407f, -0.03838633f,
    -0.04002101f, -0.03900035f, -0.00901973f, -0.01626393f, -0.03954148f, -0.04046620f,
    -0.03979621f, -0.01224485f, 0.29895328f, 0.35757708f, -0.02447552f, -0.01081748f,
    -0.04314594f, 0.23903219f, 0.41119301f, -0.00573046f, -0.01450239f, -0.04246845f,
    0.17567618f, 0.45220643f, 0.02287757f, -0.01936783f, -0.03583255f, 0.11572472f,
    0.47416733f, 0.06284440f, -0.02685066f, 0.42720050f, -0.02248939f, -0.01155273f,
    -0.04562755f, 0.28689496f, 0.49093869f, -0.00007891f, -0.01545926f, -0.04562659f,
    0.21238920f, 0.53980934f, 0.03369474f, -0.02070211f, -0.03866988f, 0.14229550f,
    0.56593398f, 0.08045181f, -0.02888298f, -0.03680918f, -0.00542229f, -0.02920477f,
    -0.02788574f, -0.02118180f, -0.03942402f, -0.00775547f, -0.02433614f, -0.03193943f,
    -0.02030828f, -0.04044014f, -0.01074016f, -0.01930822f, -0.03620399f, -0.01974125f,
    -0.03919545f, -0.01456093f, -0.00045072f, -0.00360110f, -0.01020207f, -0.01231907f,
    -0.00638988f, -0.00071592f, -0.00279122f, -0.00957115f, -0.01288327f, -0.00730937f,
    -0.00107783f, -0.00210156f, -0.00890705f, -0.01317668f, -0.00813895f, -0.00153491f,
    -0.02128481f, -0.04173044f, -0.04831487f, -0.03293190f, -0.00525260f, -0.01720322f,
    -0.04052736f, -0.05045706f, -0.03607317f, -0.00738030f, -0.01341764f, -0.03965629f,
    -0.05151616f, -0.03814886f, -0.01005819f, 0.18968273f, 0.33063684f, -0.01300105f,
    -0.01372950f, -0.04017465f, 0.13727832f, 0.36402234f, 0.01027890f, -0.01832107f,
    -0.03365072f, 0.08734506f, 0.38194295f, 0.04338228f, -0.02525993f, 0.56408126f,
    0.00458352f, -0.01648227f, -0.04887868f, 0.24585519f, 0.62026135f, 0.04314807f,
    -0.02213737f, -0.04158014f, 0.16637289f, 0.65027023f, 0.09621636f, -0.03101388f,
    -0.04082742f, -0.00904519f, -0.02790922f, -0.02117818f, 0.00798662f, -0.03995711f,
    -0.01243427f, -0.02231705f, -0.02946266f, 0.00992055f, -0.03600283f, -0.01684920f,
    -0.00111684f, -0.00411204f, -0.01297130f, -0.01723725f, -0.01022545f, -0.00165306f,
    -0.00313110f, -0.01218016f, -0.01763266f, -0.01125620f, -0.00231663f, -0.01374149f,
    -0.03797620f, -0.05142937f, -0.03117307f, -0.00581914f, -0.01064003f, -0.03608089f,
    -0.05272168f, -0.03375670f, -0.00795586f, 0.09628104f, 0.27129991f, -0.00353779f,
    -0.01734151f, -0.03153981f, 0.05686230f, 0.28500998f, 0.02230594f, -0.02374955f,
    0.68214326f, 0.05018048f, -0.02320852f, -0.04383616f, 0.18459474f, 0.71517975f,
    0.10805613f, -0.03263677f, -0.03637639f, -0.01394373f, -0.02511203f, -0.01728636f,
    0.05407331f, -0.02867568f, -0.01893131f, -0.00240854f, -0.00446511f, -0.01636187f,
    -0.02377053f, -0.01522848f, -0.00333334f, -0.00819975f, -0.02964169f, -0.04499287f,
    -0.02745350f, -0.00612408f, 0.02727416f, 0.19446600f, 0.00159832f, -0.02232473f,
    0.74982506f, 0.11452620f, -0.03348048f, -0.01605681f, -0.02070339f, -0.00458223f,
};
auto phaseMasks(unsigned n,const JxlInfo& info){
    const auto* weights=n==2?kernel2:n==4?kernel4:kernel8;
    if(info.customWeights&(n/2))weights=info.weights+(n==2?0:n==4?15:70);
    std::array<std::array<float,25>,64> masks{};
    auto tap=[&](unsigned phase,unsigned p){
        return phase<n/2?phase*5+p:(n-phase)*5-1-p;
    };
    for(unsigned i=0;i<n*n;i++)for(unsigned j=0;j<25;j++){
        unsigned a=tap(i/n,j/5),b=tap(i%n,j%5);
        if(a>b)std::swap(a,b);
        masks[i][j]=weights[a*(5*n/2)-a*(a+1)/2+b];
    }
    return masks;
}
void resample(Grid& grid,unsigned& pitch,const Frame& f,const JxlInfo& info){
    unsigned n=f.scale;
    if(n==1)return;
    const auto masks=phaseMasks(n,info);
    unsigned stride=(f.outputW+7)&~7u;
    Grid dst(size_t(stride)*f.outputH);
    heif_parallel_for(0,f.h,u64(f.outputW)*f.outputH>=262144?4:1,[&](size_t row){
        unsigned y=unsigned(row);
        for(unsigned x=0;x<f.w;++x){
            Pixel region[25],lo=grid[y*pitch+x],hi=lo;
            for(unsigned k=0;k<25;k++){
                const auto& p=grid[edge(int(y)+int(k/5)-2,int(f.h))*pitch+edge(int(x)+int(k%5)-2,int(f.w))];
                region[k]=p;
                for(int c=0;c<3;c++){lo[c]=std::min(lo[c],p[c]);hi[c]=std::max(hi[c],p[c]);}
            }
            for(unsigned dy=0;dy<n&&y*n+dy<f.outputH;dy++)for(unsigned dx=0;dx<n&&x*n+dx<f.outputW;dx++){
                auto& mask=masks[dy*n+dx];
                Pixel v{};
                for(int k=0;k<25;k++)for(int c=0;c<3;c++)v[c]+=mask[k]*region[k][c];
                for(int c=0;c<3;c++)v[c]=std::clamp(v[c],lo[c],hi[c]);
                dst[(y*n+dy)*stride+x*n+dx]=v;
            }
        }
    });
    pitch=stride;grid.swap(dst);
}

void filter(Grid& grid,int w,int,const Frame& f,const List<float>& strength){
    if(!f.epf&&!f.gab)return;
    Grid next(grid.size());
    auto at=[&](int x,int y)->const Pixel&{return grid[edge(y,int(f.h))*w+edge(x,int(f.w))];};
    if(f.gab){
        constexpr float orth=.115169525f,diag=.061248592f;
        heif_parallel_for(0,f.h,grid.size()>=262144?4:1,[&](size_t row){
          int y=int(row);
          for(int x=0;x<int(f.w);x++){
            Pixel accum=at(x,y);
            for(int dy=-1;dy<=1;++dy)for(int dx=-1;dx<=1;++dx)if(dx||dy){
                auto& pixel=at(x+dx,y+dy);
                for(int c=0;c<3;c++)accum[c]+=(dx&&dy?diag:orth)*pixel[c];
            }
            for(auto& v:accum)v/=1+4*(orth+diag);
            next[y*w+x]=accum;
          }
        });
        next.swap(grid);
    }
    if(!f.epf)return;
    constexpr int offsets[][2]={{0,0},{0,-1},{0,1},{-1,0},{1,0},{0,-2},{0,2},{-2,0},{2,0},{1,1},{1,-1},{-1,1},{-1,-1}};
    for(int pass=f.epf==3?0:1;pass<=(f.epf>=2?2:1);++pass){
        heif_parallel_for(0,f.h,grid.size()>=262144?4:1,[&](size_t row){
          int y=int(row);
          for(int x=0;x<int(f.w);x++){
            float sigma=strength[(y/8)*(w/8)+x/8];
            Pixel center=at(x,y);
            if(sigma>=.3f){
                float slope=1.93309524f*(pass==0?.9f:pass==1?1.f:6.5f)/sigma;
                if(x%8==0||y%8==0||x%8==7||y%8==7)slope*=2.f/3;
                float total=1;
                for(int k=1;k<=(pass==0?12:4);k++){
                    auto [dx,dy]=offsets[k];
                    float cost=0;
                    for(int j=0;j<=(pass==2?0:4);j++){
                        auto [u,v]=offsets[j];
                        const auto& a=at(x+u,y+v);const auto& b=at(x+dx+u,y+dy+v);
                        cost+=40*std::abs(a[0]-b[0])+5*std::abs(a[1]-b[1])+3.5f*std::abs(a[2]-b[2]);
                    }
                    float wt=std::max(0.f,1-cost*slope);
                    const auto& p=at(x+dx,y+dy);
                    total+=wt;
                    for(int c=0;c<3;c++)center[c]+=wt*p[c];
                }
                for(auto& v:center)v/=total;
            }
            next[y*w+x]=center;
          }
        });
        grid.swap(next);
    }
}
uint8_t srgb(float x){
    require(std::isfinite(x),"Nonfinite JPEG XL colour");
    if(x<=0)return 0;
    if(x>=1)return 255;
    // Monotonic transfer. Only intervals crossing an 8-bit boundary
    // need the original power function, preserving exact rounding.
    auto encode=[](float t){return uint8_t(std::min(255.f,.5f+255*(t<=.0031308f?12.92f*t:1.055f*std::pow(t,1.f/2.4f)-.055f)));};
    static const auto table=[encode]{
        std::array<uint8_t,16385> lut{};
        for(unsigned k=0;k<lut.size();k++)lut[k]=encode(k/16384.f);
        return lut;
    }();
    unsigned index=unsigned(x*16384);
    return table[index]==table[index+1]?table[index]:encode(x);
}
}
// Convert the enumerated D65 encodings to the viewer's SDR sRGB target.
// PQ and HLG share a hue-preserving shoulder above diffuse white.
void sizeExtras(Planes& planes,unsigned first,const Frame& f,const JxlInfo& j){
    for(unsigned c=0;c<j.extras;++c){
        require(f.extraShift[c]<=3,"JPEG XL extra-channel shift");
        const unsigned shift=f.extraShift[c],n=1u<<shift;
        require(n>=f.scale&&n<=8,"JPEG XL extra-channel scale");
        if(n==1)continue;
        require(((!f.patches&&!f.reference)||f.scale==1)&&!f.useLF&&!j.extraExponent[c]&&j.extraDepth[c]<=24,
                "JPEG XL sampled extra-channel tools");
        auto& p=planes.at(first+c);
        p.w=(f.outputW+n-1)/n;p.h=(f.outputH+n-1)/n;
        p.sx=p.sy=shift-unsigned(std::countr_zero(f.scale));
    }
}
void expandExtras(Planes& planes,unsigned first,const Frame& f,const JxlInfo& j){
    for(unsigned c=0;c<j.extras;++c){
        auto& p=planes.at(first+c);
        const unsigned n=1u<<f.extraShift[c];
        require(p.w==(f.outputW+n-1)/n&&p.h==(f.outputH+n-1)/n&&
                p.data.size()==size_t(p.w)*p.h,"JPEG XL extra-channel dimensions");
        if(n==1)continue;
        // Same 5x5 phase weights and mirrored boundaries as the colour grid.
        // Keep the native integer precision until the display conversion.
        const auto masks=phaseMasks(n,j);
        Plane out{f.outputW,f.outputH,{}};out.allocate();
        const int maximum=(1<<j.extraDepth[c])-1;
        heif_parallel_for(0,p.h,u64(out.w)*out.h>=262144?4:1,[&](size_t row){
            unsigned y=unsigned(row);
            for(unsigned x=0;x<p.w;++x){
                int lo=maximum,hi=0;
                float region[25];
                for(int k=0;k<25;++k){
                    auto v=p.at(edge(int(x)+k%5-2,int(p.w)),edge(int(y)+k/5-2,int(p.h)));
                    v=std::clamp(v,0,maximum);
                    region[k]=float(v);lo=std::min(lo,v);hi=std::max(hi,v);
                }
                for(unsigned dy=0;dy<n&&y*n+dy<out.h;++dy)for(unsigned dx=0;dx<n&&x*n+dx<out.w;++dx){
                    float v=0;
                    for(unsigned k=0;k<25;++k)v+=masks[dy*n+dx][k]*region[k];
                    out.at(x*n+dx,y*n+dy)=int(std::clamp(v,float(lo),float(hi))+.5f);
                }
            }
        });
        p=std::move(out);
    }
}
float unbounded(int v,unsigned depth,unsigned exponent){
    if(!exponent)return float(v)/float((1u<<depth)-1);
    const unsigned bits=unsigned(v);
    if(depth==32&&exponent==8){
        auto x=std::bit_cast<float>(bits);
        require(std::isfinite(x),"JPEG XL nonfinite component");
        return x;
    }
    const unsigned m=depth-exponent-1,eMask=(1u<<exponent)-1;
    unsigned e=(bits>>m)&eMask,mantissa=bits&((1u<<m)-1);
    require(e!=eMask,"JPEG XL nonfinite component");
    float x=std::ldexp(float(mantissa+(e?1u<<m:0u)),int(std::max(e,1u))-int(eMask/2)-int(m));
    return (bits>>(depth-1))&1?-x:x;
}
float sample(int v,unsigned depth,unsigned exponent){
    return std::clamp(unbounded(v,depth,exponent),0.f,1.f);
}
// JPEG XL stores inverted ink channels. ICC v2 printer profiles use a
// four-dimensional AToB table and encode the PCS in D50 Lab units.
static Image printDisplay(const JxlInfo& j,const Planes& p,Bytes profile){
    require(j.blackIndex<j.extras&&!j.gray&&!j.exponent&&profile.size()>=132&&
            profile[8]==2&&std::memcmp(profile.data()+16,"CMYKLab ",8)==0,
            "Unsupported JPEG XL CMYK profile");
    auto be=[&](size_t pos,unsigned n=2){
        unsigned v=0;
        while(n--)v=256*v+profile[pos++];
        return v;
    };
    auto tags=be(128,4);
    require(tags<=(profile.size()-132)/12,"JPEG XL CMYK tag count");
    size_t start=0,size=0;
    for(unsigned i=0;i<tags;i++){
        size_t pos=132+i*12;
        auto t=be(pos,4);
        if(t==0x41324231||t==0x41324230){
            start=be(pos+4,4);size=be(pos+8,4);
            if(t==0x41324231)break;
        }
    }
    require(start>=132&&start<=profile.size()&&size>=52&&size<=profile.size()-start&&
            be(start,4)==0x6d667432&&be(start+8)==0x0403,"JPEG XL CMYK AToB");
    unsigned n=profile[start+10],in=be(start+48),out=be(start+50);
    require(n>=2&&n<=33&&in>=2&&out>=2&&52+8*in+6*n*n*n*n+6*out<=size,"JPEG XL CMYK table extent");
    auto curve=[&](size_t offset,unsigned length,float t){
        float x=std::clamp(t,0.f,1.f)*(length-1);
        auto index=std::min(unsigned(x),length-2);
        return std::lerp(float(be(offset+2*index)),float(be(offset+2*index+2)),x-index)/65535.f;
    };
    const size_t grid=start+52+8*in,output=grid+6*n*n*n*n;
    Image image{j.width,j.height,{}};
    image.pixels.resize(size_t(j.width)*j.height*4);
    unsigned black=3+j.blackIndex;
    if(j.alpha&&black==p.size()-1)black=3+j.alphaIndex;
    heif_parallel_for(0,j.height,image.pixels.size()>=262144?4:1,[&](size_t y){
        for(size_t i=y*j.width;i<(y+1)*j.width;i++){
            float a=j.alpha?sample(p.back().data[i],j.alpha,j.alphaExponent):1;
            size_t offset=grid;
            float frac[4];
            unsigned stride=6*n*n*n;
            for(unsigned c=0;c<4;c++,stride/=n){
                float v=sample(p[c==3?black:c].data[i],j.depth,0);
                if(j.associated&&a>0)v/=a;
                float pos=curve(start+52+2*c*in,in,1-v)*(n-1);
                unsigned k=std::min(unsigned(pos),n-2);
                offset+=k*stride;frac[c]=pos-k;
            }
            // Linear interpolation between two tetrahedra in adjacent C slices.
            unsigned order[]{1,2,3},step[]{6*n*n*n,6*n*n,6*n,6};
            if(frac[order[0]]<frac[order[1]])std::swap(order[0],order[1]);
            if(frac[order[1]]<frac[order[2]])std::swap(order[1],order[2]);
            if(frac[order[0]]<frac[order[1]])std::swap(order[0],order[1]);
            float lab[3];
            for(unsigned c=0;c<3;c++){
                auto at=[&](size_t pos){
                    return std::lerp(float(be(pos)),float(be(pos+step[0])),frac[0]);
                };
                size_t index=offset+2*c;
                float prev=at(index),value=prev;
                for(unsigned axis:order){
                    index+=step[axis];
                    float next=at(index);value+=frac[axis]*(next-prev);prev=next;
                }
                lab[c]=curve(output+2*c*out,out,value/65535)*65535/256;
            }
            float fy=(100*lab[0]/255+16)/116;
            auto xyz=[](float v){return v>6.f/29?v*v*v:(v-4.f/29)*(108.f/841);};
            float X=.9642f*xyz(fy+(lab[1]-128)/500),Y=xyz(fy),Z=.8249f*xyz(fy-(lab[2]-128)/200);
            auto dst=image.pixels.data()+4*i;
            dst[2]=srgb(3.1338561f*X-1.6168667f*Y-.4906146f*Z);
            dst[1]=srgb(-.9787684f*X+1.9161415f*Y+.0334540f*Z);
            dst[0]=srgb(.0719453f*X-.2289914f*Y+1.4052427f*Z);
            dst[3]=uint8_t(a*255+.5f);
        }
    });
    return image;
}
Image colorDisplay(const JxlInfo& j,const Planes& planes,Bytes icc){
    if(j.blackIndex<j.extras)return printDisplay(j,planes,icc);
    std::unique_ptr<MatrixIcc> profile;
    if(!icc.empty()){
        profile=std::make_unique<MatrixIcc>();
        read_matrix_icc(*profile,icc,j.gray);
    }
    Image out{j.width,j.height,{}};out.pixels.resize(size_t(j.width)*j.height*4);
    auto linear=[&](float t){
        if(j.gamma)return std::pow(t,1.f/j.gamma);
        switch(j.transfer){
        case 8:return t;
        case 13:return t<=.04045f?t/12.92f:std::pow((t+.055f)/1.055f,2.4f);
        case 1:return t<.081f?t/4.5f:std::pow((t+.099f)/1.099f,1/.45f);
        case 17:return std::pow(t,2.6f);
        case 16:{
            double u=std::pow(double(t),32./2523);
            return float(10000./203*std::pow(std::max(0.,u-3424./4096)/(2413./128-2392./128*u),16384./2610));
        }
        case 18:return t<=.5f?t*t/3:(std::exp((t-.55991073f)/.17883277f)+.28466892f)/12;
        default:throw std::runtime_error("Unsupported JPEG XL transfer");
        }
    };
    // Reuse the exact transfer result for integer codes. Floating point
    // and unpremultiplied values do not lie on this grid.
    std::vector<float> transfer;
    if(!profile&&!j.associated&&!j.exponent&&j.depth<=16&&j.transfer!=8&&
       out.pixels.size()/4>=(1u<<j.depth)){
        transfer.resize(1u<<j.depth);
        for(unsigned v=0;v<transfer.size();++v)transfer[v]=linear(sample(int(v),j.depth,0));
    }
    for(size_t i=0;i<out.pixels.size()/4;i++){
        float alpha=j.alpha?sample(planes.back().data[i],j.alpha,j.alphaExponent):1.f;
        Pixel rgb{};
        for(unsigned c=0;c<3;c++){
            const int raw=planes[j.gray?0:c].data[i];
            if(!transfer.empty()){
                rgb[c]=transfer[std::clamp(raw,0,int(transfer.size())-1)];
                continue;
            }
            float t=sample(raw,j.depth,j.exponent);
            if(j.associated&&alpha>0)t=std::min(1.f,t/alpha);
            if(profile&&profile->lut)rgb[c]=t;
            else if(profile){
                auto& lut=profile->curves[c];
                double q=double(t)*4096;
                unsigned k=std::min(unsigned(q),4095u);
                auto value=std::lerp(lut[k],lut[k+1],q-k);
                for(unsigned a=0;a<3;++a)rgb[a]+=float(value*profile->columns[c][a]);
                if(j.gray)break;
            }else rgb[c]=linear(t);
        }
        if(profile&&profile->lut){
            auto converted=profile->lookup({rgb[0],rgb[1],rgb[2]});
            for(unsigned c=0;c<3;++c)rgb[c]=float(converted[c]);
        }
        auto [r,g,b]=rgb;
        if(j.primaries==9)rgb={1.660491f*r-.587641f*g-.07285f*b,-.12455f*r+1.13290f*g-.00835f*b,-.018151f*r-.100579f*g+1.11873f*b};
        if(j.primaries==11)rgb={1.22494f*r-.22494f*g,-.042057f*r+1.042057f*g,-.019638f*r-.078636f*g+1.098274f*b};
        float scale=1;
        if(j.transfer==16||j.transfer==18){
            float luma=std::max(0.f,.2126f*rgb[0]+.7152f*rgb[1]+.0722f*rgb[2]);
            if(j.transfer==18)scale=1000.f/203*std::pow(luma,.2f);
            scale/=1+scale*luma;
        }
        for(unsigned c=0;c<3;c++)out.pixels[4*i+2-c]=srgb(rgb[c]*scale);
        out.pixels[4*i+3]=uint8_t(alpha*255+.5f);
    }
    return out;
}
void blendPatch(const Patch& patch,const JxlInfo& j,unsigned colors,const PatchPixel& top,PatchPixel& bottom){
    const auto original=bottom;
    for(unsigned c=0;c<colors+j.extras;++c){
        const auto op=patch.ops[c<colors?0:1+c-colors];
        if(!op.mode)continue;
        const bool below=op.mode==5||op.mode==7;
        const auto& fg=below?original:top;
        const auto& bg=below?top:original;
        auto clipped=[&](float v){return op.clamp?std::clamp(v,0.f,1.f):v;};
        float v=fg[c];
        if(op.mode==2)v+=bg[c];
        if(op.mode==3)v=bg[c]*clipped(v);
        if(op.mode>=4){
            require(op.channel<j.extras,"JPEG XL patch mask");
            const unsigned mask=colors+op.channel;
            const float a=clipped(fg[mask]),b=bg[mask];
            if(op.mode>=6)v=c==mask?bg[c]:bg[c]+a*v;
            else if(j.premultiplied[op.channel])v+=bg[c]*(1-a);
            else{
                const float alpha=a+b*(1-a);
                v=c==mask?alpha:alpha>0?(v*a+bg[c]*b*(1-a))/alpha:0;
            }
        }
        require(std::isfinite(v),"JPEG XL patch range");
        bottom[c]=v;
    }
}
Image display(Grid& grid,const Frame& f,const JxlInfo& info,const Plane* alpha,const List<float>& strength,
              float cx,float cb,std::span<const Plane> extras){
    unsigned w=(f.w+7)&~7u,h=(f.h+7)&~7u;
    filter(grid,int(w),int(h),f,strength);
    // Patch coordinates are in the filtered XYB grid. Keep each referenced
    // extra channel in the same coordinate system, at float precision.
    const bool save=f.reference&&f.encoded;
    Planes masks;
    if(info.extras&&(save||!f.copies.empty())){
        require(info.xyb&&f.scale==1&&extras.size()==info.extras,"JPEG XL patch channel layout");
        for(unsigned c=0;c<info.extras;++c){
            const auto& plane=extras[c];
            require(plane.w==f.w&&plane.h==f.h&&plane.data.size()==size_t(f.w)*f.h,
                    "JPEG XL patch channel dimensions");
            auto& target=masks.emplace_back(Plane{f.w,f.h,{}});
            target.data.reserve(plane.data.size());
            for(auto v:plane.data)
                target.data.push_back(std::bit_cast<int>(unbounded(v,info.extraDepth[c],info.extraExponent[c])));
        }
    }
    for(const auto& patch:f.copies){
        const auto& ref=f.sources->at(patch.ref);
        const auto& p=ref.planes;
        require(ref.nativeXYB&&p.size()==3+info.extras,"JPEG XL XYB patch source");
        for(unsigned y=0;y<patch.h;++y)for(unsigned x=0;x<patch.w;++x){
            const size_t src=size_t(patch.sy+y)*p[0].w+patch.sx+x;
            const size_t dst=size_t(patch.dy+y)*f.w+patch.dx+x;
            auto& pixel=grid.at(size_t(patch.dy+y)*w+patch.dx+x);
            PatchPixel top{},bottom{pixel[0],pixel[1],pixel[2]};
            for(unsigned c=0;c<p.size();++c)top[c]=std::bit_cast<float>(p[c].data.at(src));
            for(unsigned c=0;c<info.extras;++c)bottom[3+c]=std::bit_cast<float>(masks[c].data.at(dst));
            blendPatch(patch,info,3,top,bottom);
            std::copy_n(bottom.begin(),3,pixel.begin());
            for(unsigned c=0;c<info.extras;++c)masks[c].data[dst]=std::bit_cast<int>(bottom[3+c]);
        }
    }
    if(save){
        require(info.xyb&&!f.splines&&!f.noise&&f.scale==1,"JPEG XL complex XYB reference");
        Planes planes(3,Plane{f.w,f.h,{}});
        for(unsigned c=0;c<3;c++){
            planes[c].allocate();
            for(unsigned y=0;y<f.h;y++)for(unsigned x=0;x<f.w;x++)
                planes[c].at(x,y)=std::bit_cast<int>(grid[y*w+x][c]);
        }
        for(auto& mask:masks)planes.push_back(std::move(mask));
        f.sources->at(f.slot)={std::move(planes),{},true,true};
        return {};
    }
    if(f.lowOut){*f.lowOut=std::move(grid);return {};}
    effects(grid,w,f,cx,cb);
    resample(grid,w,f,info);
    Image out{f.outputW,f.outputH,{}};out.pixels.resize(size_t(out.width)*out.height*4);
    constexpr float matrix[3][3]={{-3.65885129f,2.71292305f,1.94592824f},{-3.25414738f,4.41877039f,-.164623f},{11.0315669f,-9.86694392f,-.164623f}};
    auto expand=[](float v){v+=.155954201f;return v*v*v-.003793073255f;};
    Pixel root{};
    if(info.customMatrix)for(int i=0;i<3;i++)root[i]=std::cbrt(info.bias[i]);
    heif_parallel_for(0,out.height,out.pixels.size()>=1048576?4:1,[&](size_t row){
      unsigned y=unsigned(row);
      for(unsigned x=0;x<out.width;x++){
        auto [a,b,c]=grid[y*w+x];
        Pixel lms{expand(b+a),expand(b-a),expand(c)};
        if(info.customMatrix){
            lms={b+a,b-a,c};
            for(int k=0;k<3;k++){float v=lms[k]-root[k];lms[k]=v*v*v+info.bias[k];}
        }
        unsigned i=y*out.width+x;
        float opacity=!alpha?1.f:masks.empty()?sample(alpha->data.at(i),info.alpha,info.alphaExponent):
            sample(masks.at(info.alphaIndex).data.at(i),32,8);
        auto p=out.pixels.data()+4*i;
        p[3]=uint8_t(.5f+255*opacity);
        for(unsigned channel=0;channel<3;channel++){
            if(!info.xyb){
                p[channel]=uint8_t(std::clamp(grid[y*w+x][2-channel]*255+.5f,0.f,255.f));
                continue;
            }
            const float* m=info.customMatrix?info.matrix+3*(2-channel):matrix[channel];
            float v=m[0]*lms[0]+m[1]*lms[1]+m[2]*lms[2];
            if(info.associated&&opacity>0)v/=opacity;
            p[channel]=srgb(v);
        }
      }
    });
    return out;
}
}
