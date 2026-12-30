#include "av1_restoration.hpp"
#include <algorithm>
#include <bit>
namespace cpv {
namespace {
unsigned ns(Av1RangeDecoder& d,unsigned n){
    if(!n||n>128)throw std::runtime_error("AV1 restoration ns range");
    const auto w=static_cast<unsigned>(std::bit_width(n)),m=(1u<<w)-n,v=d.literal(w-1);
    return v<m?v:2*v-m+d.boolean();
}
unsigned subexp(Av1RangeDecoder& d,unsigned n,unsigned k){
    unsigned offset=0;
    for(unsigned i=0;i<8;++i){
        const unsigned bits=i?k+i-1:k,a=1u<<bits;
        if(n<=offset+3*a)return offset+ns(d,n-offset);
        if(!d.boolean())return offset+d.literal(bits);
        offset+=a;
    }
    throw std::runtime_error("AV1 restoration subexp bounds");
}
unsigned recenter(unsigned r,unsigned v){return v>2*r?v:v&1?r-(v+1)/2:r+v/2;}
int signed_ref(Av1RangeDecoder& d,int lo,int hi,unsigned k,int ref){
    if(ref<lo||ref>=hi)throw std::runtime_error("AV1 restoration reference bounds");
    const unsigned n=static_cast<unsigned>(hi-lo),r=static_cast<unsigned>(ref-lo),v=subexp(d,n,k);
    const unsigned x=2*r<=n?recenter(r,v):n-1-recenter(n-1-r,v);
    if(x>=n)throw std::runtime_error("AV1 restoration coefficient bounds");
    return lo+static_cast<int>(x);
}
unsigned ceildiv(unsigned x,unsigned y){return (x+y-1)/y;}
}
Av1RestorationStripes av1_restoration_stripes(const Av1Sequence& s,const Av1FramePrefix& f,
    const Av1FilterHeader& h,std::span<const Av1RestorationUnit> units){
    if(s.mono>1||s.sx>1||s.sy>s.sx||s.sb128>1||!f.width||!f.height||
       f.width>65536||f.height>65536||f.upscaled_width>65536||
       (f.use_superres?(!s.superres||f.superres_denom<9||f.superres_denom>16||
           f.upscaled_width<=f.width||f.width!=(f.upscaled_width*8+f.superres_denom/2)/f.superres_denom):
           f.upscaled_width!=f.width))
        throw std::runtime_error("AV1 restoration stripe geometry");
    struct Plane {unsigned w{},h{},size{},cols{},rows{};std::vector<const Av1RestorationUnit*> grid;};
    std::array<Plane,3> planes{};
    const unsigned count=s.mono?1:3;
    for(unsigned p=0;p<3;++p){
        const unsigned wire=h.restoration_type[p],size=h.restoration_size[p];
        if(wire>3||(wire&&(p>=count||f.intrabc||(size!=32&&size!=64&&size!=128&&size!=256))))
            throw std::runtime_error("AV1 restoration plane context");
        if(!wire)continue;
        auto& a=planes[p];const unsigned sx=p?s.sx:0,sy=p?s.sy:0;
        a.w=(f.upscaled_width+sx)>>sx;a.h=(f.height+sy)>>sy;a.size=size;
        a.cols=std::max(1u,(a.w+size/2)/size);a.rows=std::max(1u,(a.h+size/2)/size);
        if(std::uint64_t(a.cols)*a.rows>4ull*1024*1024)throw std::runtime_error("AV1 restoration map budget");
        a.grid.resize(std::size_t(a.cols)*a.rows);
    }
    for(const auto& u:units){
        if(u.plane>=count||u.type>2)throw std::runtime_error("AV1 restoration unit type");
        auto& a=planes[u.plane];const unsigned wire=h.restoration_type[u.plane];
        if(!wire||u.row>=a.rows||u.col>=a.cols||(wire==2&&u.type==2)||(wire==3&&u.type==1))
            throw std::runtime_error("AV1 restoration unit position/type");
        auto& slot=a.grid[std::size_t(u.row)*a.cols+u.col];
        if(slot)throw std::runtime_error("AV1 restoration duplicate unit");
        if(u.type==1){
            constexpr int lo[3]={-5,-23,-17},hi[3]={10,8,46};
            for(unsigned j=0;j<6;++j)if(u.wiener[j]<lo[j%3]||u.wiener[j]>hi[j%3]||
                    (u.plane&&j%3==0&&u.wiener[j]))
                throw std::runtime_error("AV1 restoration Wiener coefficient");
        }
        if(u.type==2){
            if(u.sgr_set>=16||u.sgr[0]<-96||u.sgr[0]>31||u.sgr[1]<-32||u.sgr[1]>95||
               (u.sgr_set>=10&&u.sgr_set<14&&u.sgr[0]!=0)||(u.sgr_set>=14&&u.sgr[1]!=95))
                throw std::runtime_error("AV1 restoration SGR parameters");
        }
        slot=&u;
    }
    Av1RestorationStripes out;
    for(unsigned p=0;p<count;++p){
        const auto& a=planes[p];if(!a.size)continue;
        if(std::any_of(a.grid.begin(),a.grid.end(),[](auto u){return u==nullptr;}))
            throw std::runtime_error("AV1 restoration missing unit");
        const unsigned sy=p?s.sy:0,step=64u>>sy,offset=8u>>sy;
        // Stripe starts 0, step-offset, 2*step-offset, ... . The
        // nominal unit row is evaluated before subtracting the offset.
        for(unsigned y=0;y<a.h;){
            const unsigned nominal=y?y+offset:0;
            const unsigned row=std::min(a.rows-1,nominal/a.size);
            const unsigned height=std::min(a.h-y,y?step:step-offset);
            for(unsigned col=0;col<a.cols;++col){
                const auto& u=*a.grid[std::size_t(row)*a.cols+col];if(!u.type)continue;
                const unsigned x=col*a.size,width=col+1==a.cols?a.w-x:a.size;
                const unsigned edges=(x?1u:0u)|(x+width<a.w?2u:0u)|(y?4u:0u)|(y+height<a.h?8u:0u);
                if(out.wiener.size()+out.sgr.size()>=8ull*1024*1024)throw std::runtime_error("AV1 restoration stripe budget");
                if(u.type==1)out.wiener.push_back({p,x,y,width,height,edges,u.wiener});
                else out.sgr.push_back({p,x,y,width,height,edges,u.sgr_set,u.sgr});
            }
            y+=height;
        }
    }
    return out;
}
std::vector<Av1WienerStripe> av1_wiener_stripes(const Av1Sequence& s,const Av1FramePrefix& f,
    const Av1FilterHeader& h,std::span<const Av1RestorationUnit> units){
    return av1_restoration_stripes(s,f,h,units).wiener;
}
Av1RestorationState::Av1RestorationState(){
    for(auto& p:ref_wiener_)p={3,-7,15,3,-7,15};
    for(auto& p:ref_sgr_)p={-32,31};
}
Av1RestorationUnit Av1RestorationState::read_unit(Av1RangeDecoder& d,unsigned wire,unsigned plane,unsigned row,unsigned col){
    if(plane>2||wire<1||wire>3||row>2048||col>2048)throw std::runtime_error("AV1 restoration unit context");
    Av1RestorationUnit u;u.plane=plane;u.row=row;u.col=col;
    u.type=wire==1?d.symbol(switchable_):wire==2?d.symbol(wiener_):2*d.symbol(sgr_);
    if(u.type==1){
        constexpr int lo[]{-5,-23,-17},hi[]{11,9,47};
        for(unsigned pass=0;pass<2;++pass)for(unsigned j=plane?1:0;j<3;++j){
            const auto index=pass*3+j;
            u.wiener[index]=ref_wiener_[plane][index]=signed_ref(d,lo[j],hi[j],j+1,ref_wiener_[plane][index]);
        }
    }else if(u.type==2){
        u.sgr_set=d.literal(4);
        constexpr int lo[]{-96,-32},hi[]{32,96};
        for(unsigned i=0;i<2;++i){
            const bool active=i?u.sgr_set<14:u.sgr_set<10||u.sgr_set>=14;
            const int v=active?signed_ref(d,lo[i],hi[i],4,ref_sgr_[plane][i]):
                i?std::clamp(128-ref_sgr_[plane][0],lo[i],hi[i]-1):0;
            u.sgr[i]=ref_sgr_[plane][i]=v;
        }
    }
    return u;
}
std::vector<Av1RestorationUnit> read_av1_restoration(Av1RangeDecoder& d,Av1RestorationState& state,const Av1Sequence& s,const Av1FramePrefix& f,const Av1FilterHeader& h,unsigned r,unsigned c){
    if(s.sb128>1||s.mono>1||s.sx>1||s.sy>1||!f.height||!f.upscaled_width||
       f.height>65536||f.upscaled_width>65536||!f.mi_rows||!f.mi_cols||
       r>=f.mi_rows||c>=f.mi_cols||f.mi_rows>16384||f.mi_cols>16384||
       f.superres_denom<8||f.superres_denom>16)throw std::runtime_error("AV1 restoration geometry");
    const unsigned sb=s.sb128?32:16;
    if(r%sb||c%sb)throw std::runtime_error("AV1 restoration SB alignment");
    std::vector<Av1RestorationUnit> out;
    if(f.intrabc)return out;
    for(unsigned plane=0;plane<(s.mono?1u:3u);++plane){
        const unsigned wire=h.restoration_type[plane],unit=h.restoration_size[plane];
        if(!wire)continue;
        if(wire>3||(unit!=32&&unit!=64&&unit!=128&&unit!=256))throw std::runtime_error("AV1 restoration unit size");
        const unsigned sx=plane?s.sx:0,sy=plane?s.sy:0;
        const unsigned w=(f.upscaled_width+sx)>>sx,ht=(f.height+sy)>>sy;
        const unsigned ur=std::max(1u,(ht+unit/2)/unit),uc=std::max(1u,(w+unit/2)/unit);
        const unsigned step_y=4u>>sy,step_x=(4u>>sx)*(f.use_superres?f.superres_denom:8),den=unit*8;
        for(unsigned y=ceildiv(r*step_y,unit);y<std::min(ur,ceildiv((r+sb)*step_y,unit));++y)
            for(unsigned x=ceildiv(c*step_x,den);x<std::min(uc,ceildiv((c+sb)*step_x,den));++x){
                if(out.size()>=96)throw std::runtime_error("AV1 restoration SB unit budget");
                out.push_back(state.read_unit(d,wire,plane,y,x));
            }
    }
    return out;
}
}
