#include "av1_inverse_transform.hpp"
#include "decode_policy.hpp"
#include <algorithm>
#include <stdexcept>
namespace cpv {
namespace {
using Vec=std::array<std::int64_t,4>;
enum class Axis {dct,adst,flip,identity,wht};
constexpr Axis D=Axis::dct,A=Axis::adst,F=Axis::flip,I=Axis::identity,W=Axis::wht;
constexpr Axis vertical[]={D,A,D,A,F,D,F,A,F,I,D,I,A,I,F,I};
constexpr Axis horizontal[]={D,D,A,A,D,F,F,F,A,I,I,D,I,A,I,F};
constexpr std::int64_t rnd(std::int64_t x,unsigned n){
    // C++23 signed right shift is arithmetic (floor), including negatives.
    return (x+(std::int64_t{1}<<(n-1)))>>n;
}
constexpr std::int64_t clamp_bits(std::int64_t x,unsigned n){
    const auto l=std::int64_t{1}<<(n-1);
    return std::clamp(x,-l,l-1);
}
// DCT_DCT with only a DC term has identical output at every position.
// Preserve both rotations, rectangular scaling, the row shift and each
// clipping point. The scalar policy retains the full transform as an oracle.
// Call only after validating coefficient precision and both spans.
std::int32_t rotate_dc(unsigned depth,bool rect2,unsigned shift,std::int64_t term){
    const unsigned cb=std::max(16u,depth+6);
    if(rect2)term=rnd(term*2896,12);
    term=clamp_bits(rnd(term*2896,12),depth+8);
    term=clamp_bits(shift?rnd(term,shift):term,cb);
    term=clamp_bits(rnd(term*2896,12),cb);
    return static_cast<std::int32_t>(rnd(term,4));
}
bool dc_block(unsigned depth,bool rect2,unsigned shift,std::span<const std::int32_t> c,
              std::span<std::int32_t> dst){
    if(decode_policy.scalar||std::any_of(c.begin()+1,c.end(),[](auto x){return x!=0;}))return false;
    std::fill(dst.begin(),dst.end(),rotate_dc(depth,rect2,shift,c.front()));
    return true;
}
// AV1 specification 7.13: staged integer rotations, not a floating DCT.
Vec apply(Vec v,Axis a,unsigned bits,unsigned shift){
    if(a==W){
        auto p=v[0]>>shift,q=v[1]>>shift,r=v[2]>>shift,s=v[3]>>shift;
        p+=q;r-=s;const auto e=(p-r)>>1;
        s=e-s;q=e-q;
        return {p-s,s,q,r+q};
    }
    if(a==I){
        for(auto& x:v)x=rnd(x*5793,12);
        return v;
    }
    if(a==D){
        const auto x=rnd((v[0]+v[2])*2896,12);
        const auto y=rnd((v[0]-v[2])*2896,12);
        const auto z=rnd(v[1]*1567-v[3]*3784,12);
        const auto w=rnd(v[1]*3784+v[3]*1567,12);
        return {clamp_bits(x+w,bits),clamp_bits(y+z,bits),
                clamp_bits(y-z,bits),clamp_bits(x-w,bits)};
    }
    const auto p=1321*v[0]+3803*v[2]+2482*v[3];
    const auto q=2482*v[0]-1321*v[2]-3803*v[3];
    const auto r=3344*v[1];
    Vec out{rnd(p+r,12),rnd(q+r,12),
            rnd(3344*(v[0]-v[2]+v[3]),12),rnd(p+q-r,12)};
    if(a==F)std::reverse(out.begin(),out.end());
    return out;
}
// Eight-point integer transforms, staged rotations and butterflies.
// Use wide intermediates for the normative fixed-point constants.
using Vec8=std::array<std::int64_t,8>;
Vec8 apply8(const Vec8& v,Axis a,unsigned bits){
    auto clip=[&](std::int64_t x){return clamp_bits(x,bits);};
    auto rot=[](std::int64_t x,std::int64_t y,int c,int d){
        return std::array<std::int64_t,2>{rnd(c*x+d*y,12),rnd(d*x-c*y,12)};
    };
    if(a==I){
        Vec8 out{};for(unsigned i=0;i<8;++i)out[i]=2*v[i];return out;
    }
    if(a==D){
        const auto e=apply({v[0],v[2],v[4],v[6]},D,bits,0);
        const auto x=rot(v[1],-v[7],799,4017);
        const auto y=rot(v[5],-v[3],3406,2276);
        const auto a0=clip(x[0]+y[0]),a1=clip(x[0]-y[0]);
        const auto a2=clip(x[1]-y[1]),a3=clip(x[1]+y[1]);
        const auto m0=rnd((a2-a1)*2896,12),m1=rnd((a2+a1)*2896,12);
        const Vec odd{a3,m1,m0,a0};
        Vec8 out{};
        for(unsigned i=0;i<4;++i){out[i]=clip(e[i]+odd[i]);out[7-i]=clip(e[i]-odd[i]);}
        return out;
    }
    // ADST first stage pairs opposite frequency indices.
    const auto p=rot(v[7],v[0],4076,401);
    const auto q=rot(v[5],v[2],3612,1931);
    const auto r=rot(v[3],v[4],2598,3166);
    const auto t=rot(v[1],v[6],1189,3920);
    const Vec8 x{p[0],p[1],q[0],q[1],r[0],r[1],t[0],t[1]};
    Vec8 u{};
    for(unsigned i=0;i<4;++i){u[i]=clip(x[i]+x[i+4]);u[i+4]=clip(x[i]-x[i+4]);}
    const auto f=rot(u[4],u[5],3784,1567);
    const auto g=rot(u[7],-u[6],3784,1567);
    const auto a0=clip(u[0]-u[2]),a1=clip(u[1]-u[3]);
    const auto b0=clip(f[0]-g[0]),b1=clip(f[1]-g[1]);
    Vec8 out{clip(u[0]+u[2]),-clip(f[0]+g[0]),
             rnd((b0+b1)*2896,12),-rnd((a0+a1)*2896,12),
             rnd((a0-a1)*2896,12),-rnd((b0-b1)*2896,12),
             clip(f[1]+g[1]),-clip(u[1]+u[3])};
    if(a==F)std::reverse(out.begin(),out.end());
    return out;
}
void small_axis(Vec8& v,unsigned n,Axis a,unsigned bits){
    if(n==8){v=apply8(v,a,bits);return;}
    const auto r=apply({v[0],v[1],v[2],v[3]},a,bits,0);
    std::copy(r.begin(),r.end(),v.begin());
}
// 16-point AV1 integer transform, split into even DCT and odd rotations,
// or staged ADST butterflies. All products are signed 64-bit.
using Vec16=std::array<std::int64_t,16>;
Vec16 apply16(const Vec16& v,Axis axis,unsigned bits){
    auto clip=[&](std::int64_t x){return clamp_bits(x,bits);};
    auto rot=[](std::int64_t x,std::int64_t y,int c,int d){
        return std::array<std::int64_t,2>{rnd(c*x+d*y,12),rnd(d*x-c*y,12)};
    };
    if(axis==I){
        Vec16 out{};
        for(unsigned i=0;i<16;++i)out[i]=rnd(v[i]*11586,12);
        return out;
    }
    if(axis==D){
        Vec8 ev{};for(unsigned i=0;i<8;++i)ev[i]=v[2*i];
        const auto even=apply8(ev,D,bits);
        const auto p=rot(v[1],-v[15],401,4076);
        const auto q=rot(v[9],-v[7],3166,2598);
        const auto r=rot(v[5],-v[11],1931,3612);
        const auto s=rot(v[13],-v[3],3920,1189);
        const Vec8 a{clip(p[0]+q[0]),clip(p[0]-q[0]),
                     clip(s[0]-r[0]),clip(s[0]+r[0]),
                     clip(s[1]+r[1]),clip(s[1]-r[1]),
                     clip(p[1]-q[1]),clip(p[1]+q[1])};
        const auto b=rot(a[6],-a[1],1567,3784);
        const auto c=rot(a[5],-a[2],-3784,1567);
        const Vec8 d{clip(a[0]+a[3]),clip(b[0]+c[0]),
                     clip(b[0]-c[0]),clip(a[0]-a[3]),
                     clip(a[7]-a[4]),clip(b[1]-c[1]),
                     clip(b[1]+c[1]),clip(a[7]+a[4])};
        const Vec8 odd{d[7],d[6],rnd((d[5]+d[2])*2896,12),
                       rnd((d[4]+d[3])*2896,12),rnd((d[4]-d[3])*2896,12),
                       rnd((d[5]-d[2])*2896,12),d[1],d[0]};
        Vec16 out{};
        for(unsigned i=0;i<8;++i){out[i]=clip(even[i]+odd[i]);out[15-i]=clip(even[i]-odd[i]);}
        return out;
    }
    constexpr int cs[8]={4091,3973,3703,3290,2751,2106,1380,601};
    constexpr int sn[8]={201,995,1751,2440,3035,3513,3857,4052};
    Vec16 x{};
    for(unsigned i=0;i<8;++i){
        const auto r=rot(v[15-2*i],v[2*i],cs[i],sn[i]);
        x[2*i]=r[0];x[2*i+1]=r[1];
    }
    auto butterfly=[&](unsigned base,unsigned n){
        for(unsigned i=base;i<base+n;++i){
            const auto a=x[i],b=x[i+n];
            x[i]=clip(a+b);x[i+n]=clip(a-b);
        }
    };
    auto pair=[&](unsigned i,bool swap,int c,int d){
        const auto r=swap?rot(x[i+1],-x[i],c,d):rot(x[i],x[i+1],c,d);
        x[i]=r[0];x[i+1]=r[1];
    };
    butterfly(0,8);
    pair(8,false,4017,799);pair(10,false,2276,3406);
    pair(12,true,4017,799);pair(14,true,2276,3406);
    butterfly(0,4);butterfly(8,4);
    for(unsigned b:{4u,12u}){pair(b,false,3784,1567);pair(b+2,true,3784,1567);}
    Vec16 out{};
    // Output order is the AV1 signed ADST permutation.
    constexpr unsigned order[4][4]={{0,15,7,8},{3,12,4,11},{1,14,6,9},{2,13,5,10}};
    constexpr int signs[4]={1,-1,-1,1};
    for(unsigned j=0;j<4;++j){
        const unsigned b=4*j;
        const auto a=clip(x[b]+x[b+2]),c=clip(x[b+1]+x[b+3]);
        const auto d=clip(x[b]-x[b+2]),e=clip(x[b+1]-x[b+3]);
        const int sign=signs[j];
        out[order[j][0]]=sign*a;
        out[order[j][1]]=-sign*c;
        out[order[j][2]]=-sign*rnd((d+e)*2896,12);
        out[order[j][3]]=sign*rnd((d-e)*2896,12);
    }
    if(axis==F)std::reverse(out.begin(),out.end());
    return out;
}
void medium_axis(Vec16& v,unsigned n,Axis a,unsigned bits){
    if(n==16){v=apply16(v,a,bits);return;}
    Vec8 x{};std::copy_n(v.begin(),n,x.begin());
    small_axis(x,n,a,bits);std::copy_n(x.begin(),n,v.begin());
}
// AV1 32-point inverse DCT: even-frequency recursion and an
// odd-frequency staged rotation network, with saturation at butterflies.
using Vec32=std::array<std::int64_t,32>;
Vec32 apply32(const Vec32& v,Axis axis,unsigned bits){
    if(axis==I){
        Vec32 out{};for(unsigned i=0;i<32;++i)out[i]=4*v[i];return out;
    }
    auto clip=[&](std::int64_t x){return clamp_bits(x,bits);};
    auto rot=[](std::int64_t x,std::int64_t y,int c,int d){
        return std::array<std::int64_t,2>{rnd(c*x+d*y,12),rnd(d*x-c*y,12)};
    };
    Vec16 ev{};for(unsigned i=0;i<16;++i)ev[i]=v[2*i];
    const auto even=apply16(ev,D,bits);
    constexpr unsigned left[8]={1,17,9,25,5,21,13,29};
    constexpr unsigned right[8]={31,15,23,7,27,11,19,3};
    constexpr int cs[8]={201,3035,1751,3857,995,3513,2440,4052};
    constexpr int sn[8]={4091,2751,3703,1380,3973,2106,3290,601};
    Vec16 odd{};
    for(unsigned i=0;i<8;++i){
        const auto p=rot(v[left[i]],-v[right[i]],cs[i],sn[i]);
        odd[i]=p[0];odd[15-i]=p[1];
    }
    // Alternating mirrored sum/difference stages. Separate arrays preserve
    // the inputs of each stage until all of its butterflies have completed.
    auto mix=[&](unsigned length){
        Vec16 next{};
        for(unsigned b=0;b<16;b+=length)for(unsigned i=0;i<length/2;++i){
            const unsigned l=b+i,r=b+length-1-i;
            const auto x=odd[l],y=odd[r];
            if((b/length)&1){next[l]=clip(y-x);next[r]=clip(y+x);}
            else{next[l]=clip(x+y);next[r]=clip(x-y);}
        }
        odd=next;
    };
    auto turn=[&](unsigned i,int c,int d){
        const auto p=rot(odd[15-i],-odd[i],c,d);
        odd[i]=p[0];odd[15-i]=p[1];
    };
    mix(2);
    turn(1,799,4017);turn(2,-4017,799);
    turn(5,3406,2276);turn(6,-2276,3406);
    mix(4);
    turn(2,1567,3784);turn(3,1567,3784);
    turn(4,-3784,1567);turn(5,-3784,1567);
    mix(8);
    for(unsigned i=4;i<8;++i){
        const auto p=rot(odd[15-i],-odd[i],2896,2896);
        odd[i]=p[0];odd[15-i]=p[1];
    }
    Vec32 out{};
    for(unsigned i=0;i<16;++i){
        out[i]=clip(even[i]+odd[15-i]);
        out[31-i]=clip(even[i]-odd[15-i]);
    }
    return out;
}
void large_axis(Vec32& v,unsigned n,Axis a,unsigned bits){
    if(n==32){v=apply32(v,a,bits);return;}
    Vec16 x{};std::copy_n(v.begin(),n,x.begin());
    medium_axis(x,n,a,bits);std::copy_n(x.begin(),n,v.begin());
}
// AV1 64-point inverse DCT has only 32 coded frequencies.
// The even branch is a zero-extended 32-point DCT; the odd branch
// uses the normative sparse initial rotations and staged butterflies.
using Vec64=std::array<std::int64_t,64>;
Vec64 apply64(const Vec64& v,unsigned bits){
    auto clip=[&](std::int64_t x){return clamp_bits(x,bits);};
    Vec32 ev{};for(unsigned i=0;i<16;++i)ev[i]=v[2*i];
    const auto even=apply32(ev,D,bits);
    constexpr unsigned index[16]={1,31,17,15,9,23,25,7,5,27,21,11,13,19,29,3};
    constexpr int low[16]={101,-2824,1660,-1474,897,-2191,2359,-700,
                           501,-2520,2019,-1092,1285,-1842,2675,-301};
    constexpr int high[16]={4095,2967,3745,3822,3996,3461,3349,4036,
                            4065,3229,3564,3948,3889,3659,3102,4085};
    Vec32 odd{};
    for(unsigned i=0;i<16;++i){
        odd[i]=rnd(v[index[i]]*low[i],12);
        odd[31-i]=rnd(v[index[i]]*high[i],12);
    }
    auto mix=[&](unsigned length){
        Vec32 next{};
        for(unsigned b=0;b<32;b+=length)for(unsigned i=0;i<length/2;++i){
            const unsigned l=b+i,r=b+length-1-i;
            const auto x=odd[l],y=odd[r];
            if((b/length)&1){next[l]=clip(y-x);next[r]=clip(y+x);}
            else{next[l]=clip(x+y);next[r]=clip(x-y);}
        }
        odd=next;
    };
    auto turn=[&](unsigned i,int c,int d){
        const auto x=odd[31-i],y=odd[i];
        odd[i]=rnd(c*x-d*y,12);odd[31-i]=rnd(d*x+c*y,12);
    };
    mix(2);
    turn(1,401,4076);turn(2,-4076,401);
    turn(5,3166,2598);turn(6,-2598,3166);
    turn(9,1931,3612);turn(10,-3612,1931);
    turn(13,3920,1189);turn(14,-1189,3920);
    mix(4);
    for(unsigned i:{2u,3u})turn(i,799,4017);
    for(unsigned i:{4u,5u})turn(i,-4017,799);
    for(unsigned i:{10u,11u})turn(i,3406,2276);
    for(unsigned i:{12u,13u})turn(i,-2276,3406);
    mix(8);
    for(unsigned i=4;i<8;++i)turn(i,1567,3784);
    for(unsigned i=8;i<12;++i)turn(i,-3784,1567);
    mix(16);
    for(unsigned i=8;i<16;++i)turn(i,2896,2896);
    Vec64 out{};
    for(unsigned i=0;i<32;++i){
        out[i]=clip(even[i]+odd[31-i]);
        out[63-i]=clip(even[i]-odd[31-i]);
    }
    return out;
}
void full_axis(Vec64& v,unsigned n,unsigned bits){
    if(n==64){v=apply64(v,bits);return;}
    Vec32 x{};std::copy_n(v.begin(),n,x.begin());
    large_axis(x,n,D,bits);std::copy_n(x.begin(),n,v.begin());
}
}
std::int32_t av1_inverse_dc(unsigned depth,unsigned w,unsigned h,std::int32_t value){
    const bool rect=w==2*h||h==2*w;
    const unsigned side=std::max(w,h);
    const unsigned shift=side<=8?(w==8&&h==8?1u:0u):side==16&&w!=h?1u:rect?1u:2u;
    return rotate_dc(depth,rect,shift,value);
}
std::array<std::int32_t,16> av1_inverse_transform4(
    unsigned depth,unsigned size,unsigned type,bool lossless,
    std::span<const std::int32_t> c){
    if((depth!=8&&depth!=10&&depth!=12)||size!=0||type>15||
       (lossless&&type!=0)||c.size()!=16)
        throw std::runtime_error("AV1 inverse 4x4 parameters");
    const auto lim=std::int64_t{1}<<(depth+7);
    for(auto x:c)if(x< -lim||x>=lim)throw std::runtime_error("AV1 inverse coefficient range");
    std::array<std::int32_t,16> dc;
    if(!type&&!lossless&&dc_block(depth,false,0,c,dc))return dc;
    const auto row_bits=depth+8,col_bits=std::max(depth+6,16u);
    std::array<Vec,4> rows{};
    for(unsigned y=0;y<4;++y){
        Vec v{};for(unsigned x=0;x<4;++x)v[x]=c[4*y+x];
        rows[y]=apply(v,lossless?W:horizontal[type],row_bits,lossless?2:0);
        for(auto& x:rows[y])x=clamp_bits(x,col_bits);
    }
    std::array<std::int32_t,16> out{};
    for(unsigned x=0;x<4;++x){
        Vec v{};for(unsigned y=0;y<4;++y)v[y]=rows[y][x];
        v=apply(v,lossless?W:vertical[type],col_bits,0);
        for(unsigned y=0;y<4;++y)
            out[4*y+x]=static_cast<std::int32_t>(lossless?v[y]:rnd(v[y],4));
    }
    return out;
}
void av1_inverse_transform8(unsigned depth,unsigned size,unsigned type,
                            std::span<const std::int32_t> c,
                            std::span<std::int32_t> out){
    if((depth!=8&&depth!=10&&depth!=12)||type>15||
       (size!=1&&size!=5&&size!=6))
        throw std::runtime_error("AV1 inverse small parameters");
    const unsigned w=size==5?4:8,h=size==6?4:8,n=w*h;
    if(c.size()!=n||out.size()!=n)throw std::runtime_error("AV1 inverse small extent");
    const auto lim=std::int64_t{1}<<(depth+7);
    for(auto x:c)if(x< -lim||x>=lim)throw std::runtime_error("AV1 inverse coefficient range");
    const auto rb=depth+8,cb=std::max(depth+6,16u);
    const bool rect=w!=h;
    if(!type&&dc_block(depth,rect,rect?0:1,c,out))return;
    std::array<Vec8,8> rows{};
    for(unsigned y=0;y<h;++y){
        Vec8 v{};
        for(unsigned x=0;x<w;++x)v[x]=rect?rnd(std::int64_t{c[y*w+x]}*2896,12):c[y*w+x];
        small_axis(v,w,horizontal[type],rb);
        for(unsigned x=0;x<w;++x)rows[y][x]=clamp_bits(rect?v[x]:rnd(v[x],1),cb);
    }
    for(unsigned x=0;x<w;++x){
        Vec8 v{};for(unsigned y=0;y<h;++y)v[y]=rows[y][x];
        small_axis(v,h,vertical[type],cb);
        for(unsigned y=0;y<h;++y)out[y*w+x]=static_cast<std::int32_t>(rnd(v[y],4));
    }
}
void av1_inverse_transform16(unsigned depth,unsigned size,unsigned type,
                             std::span<const std::int32_t> c,
                             std::span<std::int32_t> out){
    unsigned w=0,h=0;
    switch(size){
        case 2:w=h=16;break;
        case 7:w=8;h=16;break;
        case 8:w=16;h=8;break;
        case 13:w=4;h=16;break;
        case 14:w=16;h=4;break;
        default:throw std::runtime_error("AV1 inverse medium size");
    }
    if((depth!=8&&depth!=10&&depth!=12)||type>15||(size==2&&type>11))
        throw std::runtime_error("AV1 inverse medium parameters");
    if(c.size()!=w*h||out.size()!=w*h)throw std::runtime_error("AV1 inverse medium extent");
    const auto lim=std::int64_t{1}<<(depth+7);
    for(auto x:c)if(x< -lim||x>=lim)throw std::runtime_error("AV1 inverse coefficient range");
    const auto rb=depth+8,cb=std::max(depth+6,16u);
    const bool rect2=w==2*h||h==2*w;
    const unsigned shift=size==2?2:1;
    if(!type&&dc_block(depth,rect2,shift,c,out))return;
    std::array<Vec16,16> rows{};
    for(unsigned y=0;y<h;++y){
        Vec16 v{};
        for(unsigned x=0;x<w;++x)v[x]=rect2?rnd(std::int64_t{c[y*w+x]}*2896,12):c[y*w+x];
        medium_axis(v,w,horizontal[type],rb);
        for(unsigned x=0;x<w;++x)rows[y][x]=clamp_bits(rnd(v[x],shift),cb);
    }
    for(unsigned x=0;x<w;++x){
        Vec16 v{};for(unsigned y=0;y<h;++y)v[y]=rows[y][x];
        medium_axis(v,h,vertical[type],cb);
        for(unsigned y=0;y<h;++y)out[y*w+x]=static_cast<std::int32_t>(rnd(v[y],4));
    }
}
void av1_inverse_transform32(unsigned depth,unsigned size,unsigned type,
                             std::span<const std::int32_t> c,
                             std::span<std::int32_t> out){
    unsigned w=0,h=0;
    switch(size){
        case 3:w=h=32;break;
        case 9:w=16;h=32;break;
        case 10:w=32;h=16;break;
        case 15:w=8;h=32;break;
        case 16:w=32;h=8;break;
        default:throw std::runtime_error("AV1 inverse large size");
    }
    if((depth!=8&&depth!=10&&depth!=12)||(type!=0&&type!=9))
        throw std::runtime_error("AV1 inverse large parameters");
    if(c.size()!=w*h||out.size()!=w*h)throw std::runtime_error("AV1 inverse large extent");
    const auto lim=std::int64_t{1}<<(depth+7);
    for(auto x:c)if(x< -lim||x>=lim)throw std::runtime_error("AV1 inverse coefficient range");
    const auto rb=depth+8,cb=std::max(depth+6,16u);
    const bool rect2=w==2*h||h==2*w;
    const unsigned shift=rect2?1:2;
    if(!type&&dc_block(depth,rect2,shift,c,out))return;
    std::array<Vec32,32> rows{};
    const auto axis=type==0?D:I;
    for(unsigned y=0;y<h;++y){
        Vec32 v{};
        for(unsigned x=0;x<w;++x)v[x]=rect2?rnd(std::int64_t{c[y*w+x]}*2896,12):c[y*w+x];
        large_axis(v,w,axis,rb);
        for(unsigned x=0;x<w;++x)rows[y][x]=clamp_bits(rnd(v[x],shift),cb);
    }
    for(unsigned x=0;x<w;++x){
        Vec32 v{};for(unsigned y=0;y<h;++y)v[y]=rows[y][x];
        large_axis(v,h,axis,cb);
        for(unsigned y=0;y<h;++y)out[y*w+x]=static_cast<std::int32_t>(rnd(v[y],4));
    }
}
void av1_inverse_transform64(unsigned depth,unsigned size,unsigned type,
                             std::span<const std::int32_t> c,
                             std::span<std::int32_t> out){
    unsigned w=0,h=0;
    switch(size){
        case 4:w=h=64;break;
        case 11:w=32;h=64;break;
        case 12:w=64;h=32;break;
        case 17:w=16;h=64;break;
        case 18:w=64;h=16;break;
        default:throw std::runtime_error("AV1 inverse 64 size");
    }
    if((depth!=8&&depth!=10&&depth!=12)||type!=0)
        throw std::runtime_error("AV1 inverse 64 parameters");
    const unsigned cw=std::min(w,32u),ch=std::min(h,32u);
    if(c.size()!=cw*ch||out.size()!=w*h)throw std::runtime_error("AV1 inverse 64 extent");
    const auto lim=std::int64_t{1}<<(depth+7);
    for(auto x:c)if(x< -lim||x>=lim)throw std::runtime_error("AV1 inverse coefficient range");
    const auto rb=depth+8,cb=std::max(depth+6,16u);
    const bool rect2=w==2*h||h==2*w;
    const unsigned shift=rect2?1:2;
    if(!type&&dc_block(depth,rect2,shift,c,out))return;
    // Only the first ch rows contain frequency data; the other rows
    // are identically zero before the vertical transform.
    std::array<Vec64,32> rows{};
    for(unsigned y=0;y<ch;++y){
        Vec64 v{};
        for(unsigned x=0;x<cw;++x)v[x]=rect2?rnd(std::int64_t{c[y*cw+x]}*2896,12):c[y*cw+x];
        full_axis(v,w,rb);
        for(unsigned x=0;x<w;++x)rows[y][x]=clamp_bits(rnd(v[x],shift),cb);
    }
    for(unsigned x=0;x<w;++x){
        Vec64 v{};for(unsigned y=0;y<ch;++y)v[y]=rows[y][x];
        full_axis(v,h,cb);
        for(unsigned y=0;y<h;++y)out[y*w+x]=static_cast<std::int32_t>(rnd(v[y],4));
    }
}
}
