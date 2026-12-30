#include "heif_icc.hpp"
#include "heif_parallel.hpp"
#include "heif_direct.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <map>
#include <vector>

namespace cpv {
namespace {
using Bytes=std::span<const std::uint8_t>;
using Triple=std::array<double,3>;
void check(bool valid){if(!valid)throw HeifUnsupported("HEIF invalid or unsupported RGB ICC profile");}
unsigned be(Bytes b,std::size_t off,unsigned n=4){
    check(off<=b.size()&&n<=b.size()-off);
    unsigned x=0;
    for(unsigned j=0;j<n;++j)x=x*256+b[off+j];
    return x;
}
double fixed(Bytes b,unsigned off){
    return std::bit_cast<std::int32_t>(be(b,off))/65536.;
}
Triple xyz(Bytes b){
    check(b.size()==20&&be(b,0)==fourcc('X','Y','Z',' ')&&!be(b,4));
    return {fixed(b,8),fixed(b,12),fixed(b,16)};
}
template<unsigned N=256>
std::array<double,N> trc(Bytes b){
    std::array<double,N> table{};
    check(!be(b,4));
    auto type=be(b,0);
    if(type==fourcc('p','a','r','a')){
        const auto fn=be(b,8,2);
        constexpr unsigned counts[]{1,3,4,5,7};
        check(fn<=4&&!be(b,10,2)&&b.size()==12+4*counts[fn]);
        double p[7]{};
        for(unsigned i=0;i<counts[fn];++i)p[i]=fixed(b,12+4*i);
        const auto [g,a,bias,c,d,e,f]=p;
        check(g>0&&g<=10&&(!fn||a>0));
        for(unsigned i=0;i<N;++i){
            const double x=double(i)/(N-1);
            if(!fn)table[i]=std::pow(x,g);
            else if(fn<3)table[i]=std::pow(std::max(0.,a*x+bias),g)+c;
            else table[i]=x>=d?std::pow(a*x+bias,g)+e:c*x+f;
        }
    }else{
        check(type==fourcc('c','u','r','v'));
        const unsigned n=be(b,8);
        check(n<=65536&&b.size()==12+2*n);
        for(unsigned i=0;i<N;++i){
            const double x=double(i)/(N-1);
            if(!n)table[i]=x;
            else if(n==1)table[i]=std::pow(x,be(b,12,2)/256.);
            else{
                unsigned lo=i*(n-1)/(N-1),hi=std::min(lo+1,n-1);
                table[i]=std::lerp(double(be(b,12+2*lo,2)),double(be(b,12+2*hi,2)),x*(n-1)-lo)/65535.;
            }
        }
    }
    for(unsigned i=0;i<N;++i)check(table[i]>=-0.001&&table[i]<=1.001&&(!i||table[i]+1e-5>=table[i-1]));
    return table;
}
const auto& encoding(){
    static const auto lut=[]{
        std::array<std::uint8_t,32769> a{};
        for(unsigned i=0;i<a.size();++i){
            const double x=i/32768.;
            a[i]=static_cast<std::uint8_t>(255*(x<=.0031308?12.92*x:1.055*std::pow(x,1/2.4)-.055)+.5);
        }
        return a;
    }();
    return lut;
}
inline std::uint8_t encode(double v,const std::array<std::uint8_t,32769>& lut){
    return lut[unsigned(std::clamp(v,0.,1.)*32768+.5)];
}
}
template<unsigned N>
static void matrix(Bytes b,bool gray,bool allow_matrix_fallback,
        std::array<std::array<double,N>,3>& curves,std::array<Triple,3>& columns){
    const auto size=be(b,0);
    if(size<b.size()&&b.size()-size<=3&&std::ranges::all_of(b.subspan(size),[](auto c){return c==0;}))
        b=b.first(size);
    check(b.size()>=132&&be(b,0)==b.size()&&(b[8]==2||b[8]==4)&&
        (be(b,12)==fourcc('m','n','t','r')||be(b,12)==fourcc('s','c','n','r'))&&
        be(b,16)==(gray?fourcc('G','R','A','Y'):fourcc('R','G','B',' '))&&be(b,20)==fourcc('X','Y','Z',' ')&&be(b,36)==fourcc('a','c','s','p'));
    const unsigned n=be(b,128);
    check(n<=256&&132+12*n<=b.size());
    std::map<unsigned,Bytes> tags;
    for(unsigned i=0;i<n;++i){
        const unsigned base=132+12*i,tag=be(b,base),off=be(b,base+4),len=be(b,base+8);
        check(off>=132+12*n&&off%4==0&&off<=b.size()&&len>=8&&len<=b.size()-off);
        if(!allow_matrix_fallback)check((tag>>8)!=(fourcc('A','2','B','0')>>8)&&(tag>>8)!=(fourcc('D','2','B','0')>>8));
        check(tags.emplace(tag,b.subspan(off,len)).second);
    }
    auto get=[&](unsigned tag){auto t=tags.find(tag);check(t!=tags.end());return t->second;};
    if(gray){
        curves[0]=trc<N>(get(fourcc('k','T','R','C')));
        columns[0]={1.,1.,1.};return;
    }
    // D50 XYZ to linear sRGB, including chromatic adaptation to D65.
    constexpr double m[3][3]={{3.1338561,-1.6168667,-.4906146},{-.9787684,1.9161415,.0334540},{.0719453,-.2289914,1.4052427}};
    Triple white{};
    for(unsigned c=0;c<3;++c){
        const char key="rgb"[c];
        const auto column=xyz(get(fourcc(key,'X','Y','Z')));
        const auto curve=get(fourcc(key,'T','R','C'));
        const auto red=get(fourcc('r','T','R','C'));
        if(c&&curve.data()==red.data()&&curve.size()==red.size())curves[c]=curves[0];
        else curves[c]=trc<N>(curve);
        for(unsigned j=0;j<3;++j){
            check(std::abs(column[j])<4.);
            const double v=m[j][0]*column[0]+m[j][1]*column[1]+m[j][2]*column[2];
            white[j]+=v;
            columns[c][j]=v;
        }
    }
    for(double x:white)check(std::abs(x-1)<.025);
}
// ICC AToB transforms. Table entries remain normalized until the PCS
// conversion. Build the interpolation data once per profile, not per pixel.
struct RgbLut {
    using Tables=std::array<std::vector<double>,3>;
    Tables mid,output;
    std::array<std::vector<double>,4> input;
    std::array<unsigned,4> size{};
    bool cmyk=false;
    std::vector<Triple> grid;
    Triple shift{};
    std::array<Triple,3> m{{{1,0,0},{0,1,0},{0,0,1}}};
    bool lab=false,legacy=false;
    double xyzScale=65535./32768.;
    static double interpolate(const std::vector<double>& t,double v){
        if(t.empty())return v;
        const unsigned top=unsigned(t.size()-1);
        const double x=std::clamp(v,0.,1.)*top;
        unsigned lo=std::min(unsigned(x),top-1);
        return std::lerp(t[lo],t[lo+1],x-lo);
    }
    static Triple apply(const auto& t,Triple v){
        for(unsigned i=0;i<3;++i)v[i]=interpolate(t[i],v[i]);
        return v;
    }
    Triple convert(Triple v,double black=0)const{
        v=apply(input,v);
        if(!grid.empty()){
            const unsigned stride=cmyk?size[3]:1;
            unsigned offset=0;
            unsigned step[]{size[1]*size[2]*stride,size[2]*stride,stride};
            for(unsigned i=0;i<3;++i){
                double q=std::clamp(v[i],0.,1.)*(size[i]-1);
                unsigned base=std::min(unsigned(q),size[i]-2);
                offset+=base*step[i];v[i]=q-base;
            }
            // Sort fractional coordinates to select the enclosing tetrahedron.
            auto order=[&](unsigned i,unsigned j){
                if(v[i]<v[j]){std::swap(v[i],v[j]);std::swap(step[i],step[j]);}
            };
            order(0,1);order(1,2);order(0,1);
            auto [u,s,t]=v;
            auto slice=[&](unsigned p){
                auto& a=grid[p];auto& b=grid[p+step[0]];
                auto& c=grid[p+step[0]+step[1]];auto& d=grid[p+step[0]+step[1]+step[2]];
                Triple result;
                for(unsigned i=0;i<3;++i)
                    result[i]=a[i]*(1-u)+b[i]*(u-s)+c[i]*(s-t)+d[i]*t;
                return result;
            };
            if(cmyk){
                // K varies fastest. Both slices share the same CMY tetrahedron.
                double k=std::clamp(interpolate(input[3],black),0.,1.)*(stride-1);
                unsigned lo=std::min(unsigned(k),stride-2);
                v=slice(offset+lo);
                if(k!=lo){
                    const auto hi=slice(offset+lo+1);
                    for(unsigned j=0;j<3;++j)v[j]=std::lerp(v[j],hi[j],k-lo);
                }
            }else v=slice(offset);
        }
        v=apply(mid,v);
        auto pcs=shift;
        for(unsigned i=0;i<3;++i)for(unsigned j=0;j<3;++j)pcs[i]+=m[i][j]*v[j];
        pcs=apply(output,pcs);
        if(lab){
            if(legacy)for(auto& x:pcs)x*=65535./65280.;
            double y=(100*pcs[0]+16)/116;
            auto f=[](double x){return x>6./29?x*x*x:(x-4./29)*108./841;};
            pcs={.9642*f(y+(255*pcs[1]-128)/500),f(y),.8249*f(y-(255*pcs[2]-128)/200)};
        }else for(auto& x:pcs)x*=xyzScale;
        auto [x,y,z]=pcs;
        return {3.1338561*x-1.6168667*y-.4906146*z,-.9787684*x+1.9161415*y+.0334540*z,
                .0719453*x-.2289914*y+1.4052427*z};
    }
    void parse(Bytes b){
        auto type=be(b,0);
        const unsigned channels=cmyk?4:3;
        check(!be(b,4)&&be(b,8,1)==channels&&be(b,9,1)==3);
        unsigned pos=0,bytes=0;
        auto read=[&](){
            double x=be(b,pos,bytes)/(bytes==1?255.:65535.);
            pos+=bytes;return x;
        };
        auto cube=[&]{
            unsigned n=1;
            for(unsigned i=0;i<channels;++i){auto g=size[i];check(g>=2&&g<=65);n*=g;}
            check(n<=1024*1024);
            check((bytes==1||bytes==2)&&pos<=b.size()&&n*3*bytes<=b.size()-pos);
            grid.resize(n);
            for(auto& v:grid)for(auto& x:v)x=read();
        };
        if(type==fourcc('m','A','B',' ')){
            auto section=[&](unsigned p){
                unsigned q=be(b,p);check(!q||(q>=32&&q%4==0&&q<b.size()));return q;
            };
            auto curves=[&](unsigned q,auto& tables){
                if(!q)return;
                for(auto& t:std::span(tables).first(std::min<std::size_t>(channels,tables.size()))){
                    unsigned len=0;
                    if(be(b,q)==fourcc('p','a','r','a')){
                        constexpr unsigned counts[]{1,3,4,5,7};
                        auto fn=be(b,q+8,2);check(fn<=4);len=12+4*counts[fn];
                    }else{
                        auto n=be(b,q+8);check(n<=65536);len=12+2*n;
                    }
                    check(q+len<=b.size());
                    auto values=trc<4097>(b.subspan(q,len));
                    t.assign(values.begin(),values.end());q+=(len+3)&~3u;
                }
            };
            check(section(12)&&bool(section(16))==bool(section(20))&&bool(section(24))==bool(section(28)));
            curves(section(28),input);curves(section(20),mid);curves(section(12),output);
            if(unsigned q=section(24)){
                for(unsigned i=0;i<channels;++i)size[i]=be(b,q+i,1);
                bytes=be(b,q+16,1);pos=q+20;cube();
            }
            if(unsigned q=section(16)){
                for(unsigned i=0;i<3;++i){
                    for(unsigned j=0;j<3;++j)m[i][j]=fixed(b,q+4*(i*3+j));
                    shift[i]=fixed(b,q+36+4*i);
                }
            }
        }else{
            bool small=type==fourcc('m','f','t','1');
            check(small||type==fourcc('m','f','t','2'));
            size.fill(be(b,10,1));bytes=small?1:2;
            legacy=!small;pos=small?48:52;
            if(small)xyzScale=255./128;
            auto table=[&](auto& tables,unsigned n){
                check(n>=2&&n<=4096);
                for(auto& t:std::span(tables).first(std::min<std::size_t>(channels,tables.size()))){t.resize(n);for(auto& x:t)x=read();}
            };
            table(input,small?256:be(b,48,2));cube();table(output,small?256:be(b,50,2));
        }
    }
};
static std::shared_ptr<const RgbLut> readLut(Bytes b,bool cmyk=false){
    const auto space=cmyk?fourcc('C','M','Y','K'):fourcc('R','G','B',' ');
    if(b.size()<132||be(b,16)!=space)return {};
    unsigned n=be(b,128);check(n<=256&&132+12*n<=b.size());
    unsigned selected=0,relative=0;
    for(unsigned i=0;i<n;++i){
        unsigned p=132+12*i;
        if(be(b,p)==fourcc('A','2','B','0')){check(!selected);selected=p;}
        if(be(b,p)==fourcc('A','2','B','1')){check(!relative);relative=p;}
    }
    if(!selected)selected=relative;
    if(!selected)return {};
    auto len=be(b,0);
    check(len>=132+12*n&&len<=b.size()&&b.size()-len<=3&&len<=4*1024*1024&&
          (b[8]==2||b[8]==4)&&be(b,36)==fourcc('a','c','s','p')&&
          (be(b,12)==fourcc('m','n','t','r')||be(b,12)==fourcc('s','c','n','r')||be(b,12)==fourcc('p','r','t','r')));
    auto lut=std::make_shared<RgbLut>();
    lut->cmyk=cmyk;
    lut->lab=be(b,20)==fourcc('L','a','b',' ');
    check(lut->lab||be(b,20)==fourcc('X','Y','Z',' '));
    unsigned off=be(b,selected+4),sz=be(b,selected+8);
    check(off>=132+12*n&&off%4==0&&off<=len&&sz<=len-off);
    lut->parse(b.subspan(off,sz));
    check(!cmyk||!lut->grid.empty());
    return lut;
}
CmykIcc read_cmyk_icc(Bytes b){
    try{return {readLut(b,true)};}
    catch(const HeifUnsupported&){return {};}
}
void CmykIcc::store(std::uint8_t* dst,double c,double m,double y,double k)const{
    const auto colour=lut->convert({c,m,y},k);
    const auto& table=encoding();
    for(unsigned i=0;i<3;++i)dst[2-i]=encode(colour[i],table);
}
Triple MatrixIcc::lookup(Triple v)const{return lut->convert(v);}

bool gray_icc(Bytes b) noexcept{
    return b.size()>=20&&be(b,16)==fourcc('G','R','A','Y');
}
void read_matrix_icc(MatrixIcc& dst,Bytes b,bool gray){
    dst.lut=gray?nullptr:readLut(b);
    if(dst.lut)return;
    matrix<4097>(b,gray,false,dst.curves,dst.columns);
}
void heif_icc_to_srgb(Image& im,Bytes bytes,const HeifColor* profile,unsigned workers,bool allow_matrix_fallback){
    if(!profile)return;
    const auto& range=profile->profile;
    check(range.offset<=bytes.size()&&range.size<=bytes.size()-range.offset&&range.size<=4*1024*1024);
    auto b=bytes.subspan(range.offset,range.size);
    std::array<std::array<double,256>,3> curves{};
    std::array<Triple,3> columns{};
    std::shared_ptr<const RgbLut> lut;
    bool gray=gray_icc(b);
    try{if(!gray)lut=readLut(b);}catch(const HeifUnsupported&){if(!allow_matrix_fallback)throw;}
    if(!lut)matrix<256>(b,gray,allow_matrix_fallback,curves,columns);
    std::array<std::array<Triple,256>,3> linear{};
    for(unsigned c=0;c<3;c++)for(unsigned i=0;i<256;++i)for(unsigned j=0;j<3;++j)
        linear[c][i][j]=columns[c][j]*curves[c][i];
    const auto& table=encoding();
    check(im.pixels.size()%4==0);
    constexpr std::size_t chunk=4*65536;
    if(im.pixels.size()<4*512*1024)workers=1;
    heif_parallel_for(0,(im.pixels.size()+chunk-1)/chunk,workers,[&](std::size_t part){
        const auto end=std::min(im.pixels.size(),(part+1)*chunk);
        for(std::size_t i=part*chunk;i<end;i+=4){
            auto p=im.pixels.data()+i;
            if(lut){
                auto v=lut->convert({p[2]/255.,p[1]/255.,p[0]/255.});
                for(unsigned j=0;j<3;++j)p[2-j]=encode(v[j],table);
                continue;
            }
            const auto& r=linear[0][p[2]];const auto& g=linear[1][p[1]];const auto& blue=linear[2][p[0]];
            for(unsigned j=0;j<3;++j)p[2-j]=encode(r[j]+g[j]+blue[j],table);
        }
    });
}

std::vector<std::uint8_t> jpeg_profile(Bytes b){
    if(b.size()<4||b[0]!=255||b[1]!=216)return {};
    std::array<Bytes,255> chunks;
    unsigned count=0,found=0;
    std::size_t size=0;
    for(std::size_t i=2;i+4<=b.size()&&i<(8u<<20)&&b[i]==255;){
        while(i<b.size()&&b[i]==255)++i;
        if(b.size()-i<3||b[i]==218||b[i]==217)break;
        auto marker=b[i++];
        unsigned n=unsigned(b[i])*256+b[i+1];
        if(n<2||n>b.size()-i)break;
        auto body=b.subspan(i+2,n-2);i+=n;
        if(marker!=226||body.size()<=14||
           !std::equal(body.begin(),body.begin()+12,"ICC_PROFILE"))continue;
        const unsigned index=body[12],total=body[13];
        if(!index||index>total||(count&&count!=total)||!chunks[index-1].empty())return {};
        count=total;
        chunks[index-1]=body.subspan(14);
        size+=body.size()-14;
        if(size>(4u<<20))return {};
        ++found;
    }
    if(!count||found!=count)return {};
    std::vector<std::uint8_t> profile;
    profile.reserve(size);
    for(unsigned i=0;i<count;++i)profile.insert(profile.end(),chunks[i].begin(),chunks[i].end());
    return profile;
}
void manage_jpeg(Image& image,Bytes bytes){
    auto data=jpeg_profile(bytes);
    if(data.empty())return;
    HeifColor profile{};
    profile.profile.size=data.size();
    try{heif_icc_to_srgb(image,data,&profile,4,true);}
    catch(const HeifUnsupported&){/* Invalid optional color metadata. */}
}
}
