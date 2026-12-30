#include "heif_parallel.hpp"
#include "jxl_internal.hpp"

namespace cpv::jxl {
namespace {
// Deterministic image grain uses a separate stream for each JPEG XL group.
// Every row consumes complete groups of 16 samples, including its right edge.
struct Grain {
    struct Lane {u64 a,b;};
    Lane lanes[8];
    static u64 mix(u64 z){
        z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;
        z=(z^(z>>27))*0x94d049bb133111ebULL;
        return z^(z>>31);
    }
    Grain(u64 frame,u64 origin){
        constexpr u64 offset=0x9e3779b97f4a7c15ULL;
        frame+=offset;origin+=offset;
        for(auto& p:lanes){frame=mix(frame);origin=mix(origin);p={frame,origin};}
    }
    void fill(float* row,unsigned n){
        for(unsigned x=0;x<n;x+=16){
            unsigned i=x;
            for(auto& p:lanes){
                u64 v=p.a+p.b,t=p.a^(p.a<<23);
                p={p.b,p.b^(p.b>>5)^t^(t>>18)};
                for(unsigned shift:{9u,41u}){
                    if(i<x+16&&i<n)row[i]=float((v>>shift)&8388607)*(1.f/8388608);
                    ++i;
                }
            }
        }
    }
};
int reflected(int v,int n){
    if(v<0)v=-1-v;
    if(v>=n)v=2*n-v-1;
    return std::max(0,v);
}
void grain(Grid& grid,unsigned pitch,const Frame& f,float cx,float cb){
    const unsigned w=f.w,h=f.h;
    require(u64(w)*h<=16777216,"JPEG XL grain size");
    List<float> plane(size_t(w)*h*3);
    for(unsigned top=0;top<h;top+=f.group)for(unsigned left=0;left<w;left+=f.group){
        Grain seq(f.seed,(u64(left)<<32)|top);
        for(unsigned c=0;c<3;c++)for(unsigned y=top;y<std::min(h,top+f.group);++y)
            seq.fill(plane.data()+(c*h+y)*w+left,std::min(f.group,w-left));
    }
    auto amplitude=[&](float v){
        float x=std::clamp(v*3,0.f,7.f);
        unsigned i=std::min(6u,unsigned(x));
        return std::lerp(f.noiseLut[i],f.noiseLut[i+1],x-i)*(.22f/128);
    };
    // Separable box sum with a centre correction gives the 5x5 Laplacian.
    List<Pixel> column(w);
    for(unsigned y=0;y<h;y++){
        for(unsigned x=0;x<w;x++){
            Pixel v{};
            for(int k=-2;k<=2;k++){
                unsigned i=unsigned(reflected(int(y)+k,int(h)))*w+x;
                for(unsigned c=0;c<3;c++)v[c]+=plane[i+c*w*h];
            }
            column[x]=v;
        }
        for(unsigned x=0;x<w;x++){
            Pixel n{};
            for(int k=-2;k<=2;k++){
                auto& v=column[reflected(int(x)+k,int(w))];
                for(unsigned c=0;c<3;c++)n[c]+=v[c];
            }
            for(unsigned c=0;c<3;c++)n[c]=.16f*n[c]-4*plane[(c*h+y)*w+x];
            auto& p=grid[y*pitch+x];
            float r=amplitude(p[1]+p[0])*(127*n[2]+n[0]);
            float g=amplitude(p[1]-p[0])*(127*n[2]+n[1]);
            p[0]+=r-g+cx*(r+g);p[1]+=r+g;p[2]+=cb*(r+g);
        }
    }
}
using Point=std::array<float,2>;
float distance(Point a,Point b){return std::hypot(a[0]-b[0],a[1]-b[1]);}
Point extend(Point a,Point b){return {2*a[0]-b[0],2*a[1]-b[1]};}
Point lerp(Point a,Point b,float t){return {a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])};}
// Sample a centripetal Catmull-Rom curve, then walk it at unit distance.
List<Point> outline(const List<Point>& controls){
    List<Point> path;
    for(size_t i=1;i<controls.size();++i){
        Point b=controls[i-1],c=controls[i];
        Point a=i==1?extend(b,c):controls[i-2];
        Point d=i+1==controls.size()?extend(c,b):controls[i+1];
        float l=std::sqrt(distance(a,b)),m=std::sqrt(distance(b,c)),r=std::sqrt(distance(c,d));
        require(l>0&&m>0&&r>0,"JPEG XL coincident spline points");
        for(int j=0;j<16;j++){
            float t=j/16.f,u=m*t;
            Point mid=lerp(b,c,t);
            auto start=lerp(lerp(a,b,1+u/l),mid,(l+u)/(l+m));
            auto end=lerp(mid,lerp(c,d,(u-m)/r),u/(m+r));
            path.push_back(lerp(start,end,t));
        }
    }
    path.push_back(controls.back());return path;
}
// Keep stroke order per pixel, even when a wide stroke touches many rows.
// Bound scratch independently of the number of control points in the file.
struct Dabs {
    struct Dot {Point center;int x0,x1,y0,y1;float sigma;std::array<float,3> color;};
    List<Dot> dots;
    Grid& grid;
    unsigned pitch;
    u64 work{},budget{};
    void flush(){
        if(dots.empty())return;
        // Interpolate erf in double precision. At a 1/8192 step the
        // analytic absolute interpolation error is below 2e-9.
        auto erf=[](double z){
            static const auto lut=[]{
                List<double> table(49153);
                for(unsigned i=0;i<table.size();i++)table[i]=std::erf(double(i)/8192);
                return table;
            }();
            double t=std::abs(z)*8192;
            if(t>=49152)return std::copysign(1.,z);
            unsigned i=unsigned(t);
            return std::copysign(lut[i]+(lut[i+1]-lut[i])*(t-i),z);
        };
        unsigned strips=work>=524288?16:1;
        heif_parallel_for(0,strips,4,[&](size_t strip){
            for(const auto& dot:dots){
                const auto& [a,x0,x1,y0,y1,sigma,color]=dot;
                int start=y0+int((strip-unsigned(y0))&(strips-1));
                for(int y=start;y<y1;y+=int(strips)){
                    float dy=y-a[1];
                    auto row=grid.data()+size_t(y)*pitch;
                    for(int x=x0;x<x1;x++){
                        float dx=x-a[0];
                        float d=.5f*std::sqrt(dx*dx+dy*dy);
                        float w=float(erf((d+.35355339f)/sigma)-erf((d-.35355339f)/sigma));
                        for(int c=0;c<3;c++)row[x][c]+=color[c]*w*w;
                    }
                }
            }
        });
        dots.clear();work=0;
    }
};
void draw(Dabs& batch,const Frame& f,const Stroke& s,float cx,float cb){
    auto line=outline(s.nodes);
    float length=0;
    for(size_t i=1;i<line.size();++i)length+=distance(line[i-1],line[i]);
    require(length<=1048576,"JPEG XL spline arc limit");
    auto paint=[&](Point a,float progress,float amount){
        batch.budget+=128;
        require(batch.budget<=402653184,"JPEG XL stroke work limit");
        float v[4]{};
        for(int k=0;k<32;k++){
            float scale=1.414213562f*std::cos((31*progress+.5f)*(3.14159265f/32)*k);
            for(int c=0;c<4;c++)v[c]+=scale*s.coeff[c][k];
        }
        v[0]+=cx*v[1];v[2]+=cb*v[1];
        float sigma=v[3];
        if(std::abs(sigma)<1.e-6f)return;
        int radius=int(std::min(65536.f,std::abs(sigma)*6+1));
        int x0=std::max(0,int(a[0])-radius),x1=std::min(int(f.w),int(a[0])+radius+1);
        int y0=std::max(0,int(a[1])-radius),y1=std::min(int(f.h),int(a[1])+radius+1);
        if(x1<=x0||y1<=y0)return;
        auto work=u64(x1-x0)*(y1-y0);
        batch.budget+=work;
        require(batch.budget<=402653184,"JPEG XL stroke work limit");
        batch.work+=work;
        std::array<float,3> color;
        for(int c=0;c<3;c++)color[c]=v[c]*amount*sigma*.25f;
        batch.dots.push_back({a,x0,x1,y0,y1,sigma,color});
        if(batch.dots.size()==16384)batch.flush();
    };
    Point a=line.front();paint(a,0,1);
    if(length==0)return;
    size_t i=1;
    for(unsigned step=1;i<line.size();++step){
        float left=1;
        while(i<line.size()){
            float d=distance(a,line[i]);
            if(d>=left){a=lerp(a,line[i],left/d);left=0;break;}
            left-=d;a=line[i++];
        }
        require(step<=1048576,"JPEG XL spline traversal");
        if(left<1)paint(a,std::min(1.f,step/length),1-left);
    }
}
}
void readStrokes(Bits& b,Frame& f){
    Model model(b,6);Stream stream(b,model);
    unsigned count=stream.take(2)+1;
    require(count&&count<=8192,"JPEG XL spline count");
    f.strokes.resize(count);
    i64 x=0,y=0;
    auto push=[&](Stroke& stroke){
        require(std::abs(x)<8388608&&std::abs(y)<8388608,"JPEG XL spline extent");
        stroke.nodes.push_back({float(x),float(y)});
    };
    for(unsigned i=0;i<count;i++){
        auto a=stream.take(1),d=stream.take(1);
        x=i?x+sign(a):a;y=i?y+sign(d):d;
        push(f.strokes[i]);
    }
    float adj=sign(stream.take(0))*.125f;
    float unit=adj<0?1-adj:1/(1+adj);
    unsigned total=count;
    for(auto& s:f.strokes){
        auto n=stream.take(3);
        require(n<=262144-total,"JPEG XL control point limit");total+=n;
        x=i64(s.nodes[0][0]);y=i64(s.nodes[0][1]);
        i64 dx=0,dy=0;
        for(unsigned i=0;i<n;i++){
            dx+=sign(stream.take(4));dy+=sign(stream.take(4));x+=dx;y+=dy;push(s);
        }
        constexpr float weights[]={.0042f,.075f,.07f,.3333f};
        for(unsigned c=0;c<4;c++)for(unsigned i=0;i<32;i++){
            float v=weights[c]*unit*float(sign(stream.take(5)));
            require(std::abs(v)<=1048576,"JPEG XL spline coefficient");
            s.coeff[c][i]=i?v:v*.707106781f;
        }
    }
    stream.finish();
}
void effects(Grid& grid,unsigned pitch,const Frame& f,float cx,float cb){
    Dabs batch{{},grid,pitch};
    for(auto& stroke:f.strokes)draw(batch,f,stroke,cx,cb);
    batch.flush();
    if(f.noise)grain(grid,pitch,f,cx,cb);
}
}
