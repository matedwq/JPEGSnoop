#include "hevc_deblock.hpp"
#include <algorithm>
#include <cstdlib>
#include <stdexcept>
namespace cpv {
namespace {
int shift_floor(int v,int s){
    const int d=1<<s;
    return v>=0?v/d:-((-v+d-1)/d);
}
struct EdgeLine {
    std::array<int,4> p,q; // nearest first
    explicit EdgeLine(const int* s):p{s[3],s[2],s[1],s[0]},q{s[4],s[5],s[6],s[7]}{}
    int curvature(bool right) const {
        const auto& v=right?q:p;
        return std::abs(v[0]+v[2]-2*v[1]);
    }
    bool smooth(int beta,int tc) const {
        return 2*(curvature(false)+curvature(true))<beta/4 &&
            std::abs(p[3]-p[0])+std::abs(q[3]-q[0])<beta/8 &&
            std::abs(p[0]-q[0])<(5*tc+1)/2;
    }
};
// Normative strong filter expressed symmetrically as three weighted means.
std::array<int,3> strong_side(const std::array<int,4>& s,const std::array<int,4>& other,int tc){
    std::array<int,3> means{
        (2*(s[0]+s[1]+other[0])+s[2]+other[1]+4)/8,
        (s[0]+s[1]+s[2]+other[0]+2)/4,
        (s[0]+s[1]+3*s[2]+2*s[3]+other[0]+4)/8
    };
    for(unsigned i=0;i<3;++i)means[i]=std::clamp(means[i],s[i]-2*tc,s[i]+2*tc);
    return means;
}
}
HevcDeblockPatch hevc_deblock_edge(const HevcDeblockPatch& in,const HevcDeblockConfig& cfg){
    if((cfg.bit_depth!=8&&cfg.bit_depth!=10&&cfg.bit_depth!=12)||cfg.component>2||cfg.beta>64||
       cfg.tc[0]>24||cfg.tc[1]>24)throw std::runtime_error("HEVC deblock thresholds");
    int max=(1<<cfg.bit_depth)-1,scale=1<<(cfg.bit_depth-8);
    if(std::any_of(in.begin(),in.end(),[&](int v){return v<0||v>max;}))
        throw std::runtime_error("HEVC deblock sample range");
    HevcDeblockPatch out=in;
    const int beta=int(cfg.beta)*scale;
    for(unsigned g=0;g<2;++g){
        int tc=int(cfg.tc[g])*scale;
        if(!tc||(cfg.protect_p[g]&&cfg.protect_q[g]))continue;
        EdgeLine first(in.data()+32*g),last(in.data()+32*g+24);
        int dp=first.curvature(false)+last.curvature(false);
        int dq=first.curvature(true)+last.curvature(true);
        if(!cfg.component&&dp+dq>=beta)continue;
        bool strong=!cfg.component&&first.smooth(beta,tc)&&last.smooth(beta,tc);
        int second_limit=(beta+beta/2)/8;
        for(unsigned row=4*g;row<4*g+4;++row){
            EdgeLine l(in.data()+8*row);
            auto* dst=out.data()+8*row;
            auto write=[&](bool right,unsigned k,int v){
                if(!(right?cfg.protect_q[g]:cfg.protect_p[g]))
                    dst[right?4+k:3-k]=std::clamp(v,0,max);
            };
            if(strong){
                auto p=strong_side(l.p,l.q,tc),q=strong_side(l.q,l.p,tc);
                for(unsigned k=0;k<3;++k){write(false,k,p[k]);write(true,k,q[k]);}
                continue;
            }
            int gap=l.q[0]-l.p[0],far=l.q[1]-l.p[1];
            int delta=cfg.component?shift_floor(4*gap-far+4,3):shift_floor(9*gap-3*far+8,4);
            if(!cfg.component&&std::abs(delta)>=10*tc)continue;
            delta=std::clamp(delta,-tc,tc);
            write(false,0,l.p[0]+delta);write(true,0,l.q[0]-delta);
            if(cfg.component)continue;
            for(unsigned side=0;side<2;++side){
                if((side?dq:dp)>=second_limit)continue;
                const auto& v=side?l.q:l.p;
                int correction=shift_floor((v[0]+v[2]+1)/2-v[1]+(side?-delta:delta),1);
                write(side!=0,1,v[1]+std::clamp(correction,-tc/2,tc/2));
            }
        }
    }
    return out;
}
unsigned hevc_intra_edge_strength(unsigned w,unsigned h,unsigned x,unsigned y,
    bool vertical,bool edge,bool disabled){
    if(!w||!h||w>30000||h>30000||w%4||h%4||x>w||y>h||x%4||y%4)
        throw std::runtime_error("HEVC deblock edge geometry");
    unsigned normal=vertical?x:y,along=vertical?y:x;
    unsigned limit=vertical?w:h,span=vertical?h:w;
    if(along>=span||span-along<4)throw std::runtime_error("HEVC deblock segment extent");
    return edge&&!disabled&&normal>0&&normal<limit&&normal%8==0?2u:0u;
}
HevcDeblockThresholds hevc_deblock_thresholds(unsigned depth,unsigned component,
    int qp_p,int qp_q,unsigned strength,int beta_div2,int tc_div2,int chroma_offset,bool full_chroma){
    if((depth!=8&&depth!=10&&depth!=12)||component>2||strength>2||
       beta_div2< -6||beta_div2>6||tc_div2< -6||tc_div2>6||
       chroma_offset< -12||chroma_offset>12||(!component&&chroma_offset))
        throw std::runtime_error("HEVC deblock threshold configuration");
    const int lower=-6*(int(depth)-8);
    if(qp_p<lower||qp_p>51||qp_q<lower||qp_q>51)throw std::runtime_error("HEVC deblock QP range");
    if(!strength||(component&&strength!=2))return {};
    const int average=shift_floor(qp_p+qp_q+1,1);
    int q=average;
    if(component&&full_chroma)q=std::clamp(q+chroma_offset,0,51);
    else if(component){
        q=std::clamp(q+chroma_offset,0,57);
        constexpr int map[]={29,30,31,32,33,33,34,34,35,35,36,36,37,37};
        if(q>=30&&q<=43)q=map[q-30];else if(q>43)q-=6;
    }
    // H.265 numerical threshold table, nonzero suffix.
    constexpr unsigned tc[]={1,1,1,1,1,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,5,5,6,6,7,8,9,10,11,13,14,16,18,20,22,24};
    const int ti=std::clamp(q+2*(int(strength)-1)+2*tc_div2,0,53);
    const int bi=std::clamp(average+2*beta_div2,0,51);
    return {component||bi<16?0u:unsigned(bi<=28?bi-10:18+2*(bi-28)),ti<18?0u:tc[ti-18]};
}
} // namespace cpv
