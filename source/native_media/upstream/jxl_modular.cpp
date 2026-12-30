#include "jxl_internal.hpp"
#include "decode_policy.hpp"
namespace cpv::jxl {
Tree::Tree(Bits& b){
    Model header(b,6);
    Stream fields(b,header);
    unsigned leaves=0;
    for(unsigned i=0,end=1;i<end;i++){
        require(end<=65535,"JPEG XL MA tree size");
        Node node;
        unsigned test=fields.take(1);
        require(test<=4096,"Invalid JPEG XL MA property");
        if(test){
            node.property=int(test)-1;
            node.split=sign(fields.take(0));
            node.next=end;end+=2;
            weighted|=test==16;
        }else{
            node.context=leaves++;
            node.predictor=fields.take(2);
            node.bias=sign(fields.take(3));
            unsigned shift=fields.take(4),v=fields.take(5);
            require(node.predictor<14&&shift<=30&&v<(0x7fffffffu>>shift),"Invalid JPEG XL MA leaf");
            node.multiplier=(v+1)<<shift;
            weighted|=node.predictor==6;
        }
        nodes.push_back(node);
    }
    fields.finish();
    model=std::make_unique<Model>(b,leaves);
}
namespace {
int narrow(i64 x){
    // Modular residuals may carry all 32 IEEE bits. Addition wraps modulo 2^32.
    return std::bit_cast<int>(unsigned(x));
}
struct Around {
    i64 n,w,nw,ne,ww,nn,nee;
    Around(const Plane& p,unsigned x,unsigned y){
        const int* s=p.data.data()+size_t(y)*p.w+x;
        auto up=y?s-p.w:s;
        w=x?s[-1]:(y?*up:0);n=y?*up:w;
        nw=(x&&y)?up[-1]:n;
        ne=(y&&x+1<p.w)?up[1]:n;
        ww=x>=2?s[-2]:w;
        nn=y>=2?*(up-p.w):n;
        nee=(y&&x+2<p.w)?up[2]:ne;
    }
    i64 gradient()const{return std::clamp(n+w-nw,std::min(n,w),std::max(n,w));}
    i64 predict(unsigned code,i64 wp)const{
        switch(code){
        case 0:return 0;case 1:return w;case 2:return n;case 3:return (n+w)/2;
        case 4:return std::abs(n-nw)<std::abs(w-nw)?w:n;
        case 5:return gradient();case 6:return (wp+3)>>3;
        case 7:return ne;case 8:return nw;case 9:return ww;case 10:return (w+nw)/2;
        case 11:return (n+nw)/2;case 12:return (n+ne)/2;
        default:return (6*n-2*nn+7*w+ww+nee+3*ne+8)/16;
        }
    }
};
// The predictor normalises a sum to at most six bits. Precompute
// exactly the integer divisions, including truncation, used by the weighted predictor.
constexpr auto reciprocal=[]{
    std::array<unsigned,65> a{};
    for(unsigned i=1;i<a.size();++i)a[i]=(1u<<24)/i;
    return a;
}();
struct Adaptive {
    using Errors=std::array<unsigned,4>;
    struct State {i64 residual{};Errors costs{};};
    const std::array<int,11>& params;
    List<State> top,row;
    i64 output{},largest{},est[4]{};
    explicit Adaptive(const std::array<int,11>& v,unsigned w):params(v),top(w),row(w){}
    void prepare(unsigned x,const Around& a){
        if(!x)row.swap(top);
        const auto& up=top[x];const auto& ul=top[x?x-1:0];const auto& ur=top[std::min<size_t>(x+1,top.size()-1)];
        i64 w=x?row[x-1].residual:0,n=up.residual,l=ul.residual,r=ur.residual;
        largest=w;
        for(i64 v:{n,l,r})if(std::abs(v)>std::abs(largest))largest=v;
        auto& p=params;
        est[0]=8*(a.w+a.ne-a.n);
        est[1]=8*a.n-(((w+n+r)*p[0])>>5);
        est[2]=8*a.w-(((w+n+l)*p[1])>>5);
        est[3]=8*a.n-((l*p[2]+n*p[3]+r*p[4]+8*((a.nn-a.n)*p[5]+(a.nw-a.w)*p[6]))>>5);
        unsigned weight[4],sum=0;
        for(unsigned i=0;i<4;i++){
            unsigned e=ul.costs[i]+up.costs[i]+ur.costs[i];
            if(x)e+=row[x-1].costs[i];
            if(x>=2)e+=row[x-2].costs[i];
            if(x&&x+1==row.size())e+=row[x-1].costs[i];
            int s=std::max(0,int(std::bit_width(u64(e)+1))-6);
            weight[i]=4+((unsigned(p[7+i])*reciprocal[(e>>s)+1])>>s);
            sum+=weight[i];
        }
        int shift=int(std::bit_width(sum))-5;
        i64 dot=0;sum=0;
        for(int i=0;i<4;i++){weight[i]>>=shift;sum+=weight[i];dot+=est[i]*weight[i];}
        dot+=int(sum/2)-1;
        output=(dot*reciprocal[sum])>>24;
        if(((n^w)|(n^l))<=0)output=std::clamp(output,8*std::min({a.n,a.w,a.ne}),8*std::max({a.n,a.w,a.ne}));
    }
    void record(unsigned x,i64 value){
        auto& t=row[x];t.residual=narrow(output-8*value);
        for(int i=0;i<4;i++)t.costs[i]=unsigned((std::abs(est[i]-8*value)+3)>>3);
    }
};
// For a single prefix-coded leaf, a short Huffman code and its hybrid
// integer suffix fit in the same window. Build this small table only for
// substantial planes. LZ and ANS streams keep their stateful reader.
bool prefixPlane(Plane& dst,const Node& leaf,Stream& in){
    const auto& model=in.model;
    if(!model.prefix||model.minimum||dst.data.size()<2048)return false;
    const auto& code=model.codes.at(model.map.at(leaf.context));
    const auto size=code.prefixTable.size();
    if(!size||size>256||leaf.multiplier!=1||leaf.bias)return false;
    const auto [split,hi,lo]=code.cfg;
    if(lo)return false;
    struct Entry {unsigned base,mask,shift,used;};
    std::array<Entry,256> table;
    for(size_t k=0;k<size;k++){
        const auto hit=code.prefixTable[k];
        if(!hit)return false;
        const unsigned t=hit>>4,n=hit&15;
        if(t<(1u<<split))table[k]={t,0,0,n};
        else{
            const unsigned extra=split-hi+((t-(1u<<split))>>hi);
            if(extra+hi>=32||extra+n>32)return false;
            table[k]={((1u<<hi)|(t&((1u<<hi)-1)))<<extra,(1u<<extra)-1,n,n+extra};
        }
    }
    const auto data=in.b.data;
    auto pos=in.b.pos;
    const bool west=leaf.predictor==1;
    const bool zeroRun=table[0].used==1&&!table[0].base&&!table[0].mask;
    for(unsigned y=0;y<dst.h;++y){
        auto* row=dst.data.data()+size_t(y)*dst.w;
        int prior=west&&y?*(row-dst.w):0;
        unsigned x=0;
        // At least 57 bits remain, a token consumes at most 8 + 31.
        for(;x<dst.w&&pos/8+8<=data.size();++x){
            u64 word;
            std::memcpy(&word,data.data()+pos/8,8);
            const unsigned bits=unsigned(word>>(pos&7));
            // For West and Zero the predictor is invariant along a row
            // of zero residuals. Never consume padding past the row end.
            if(zeroRun&&!(bits&15)){
                unsigned count=std::min(unsigned(std::countr_zero(bits)),dst.w-x);
                std::fill_n(row+x,count,prior);
                pos+=count;x+=count-1;
                continue;
            }
            const auto& e=table[bits&(size-1)];
            pos+=e.used;
            unsigned value=e.base|((bits>>e.shift)&e.mask);
            row[x]=narrow(i64(prior)+sign(value));
            if(west)prior=row[x];
        }
        if(x!=dst.w){
            in.b.pos=pos;
            for(;x<dst.w;++x){
                row[x]=narrow(i64(prior)+sign(in.take(leaf.context)));
                if(west)prior=row[x];
            }
            pos=in.b.pos;
        }
    }
    in.b.pos=pos;
    return true;
}
void samples(Planes& p,unsigned c,unsigned sid,const Tree& tree,Stream& input,unsigned width,const std::array<int,11>& weights){
    auto& dst=p[c];dst.allocate();
    const bool fast=!decode_policy.scalar;
    const bool plain=fast&&!input.model.prefix&&!input.model.minimum;
    auto residual=[&](unsigned context){
        return sign(plain?input.plain(context):input.take(context,width));
    };
    // Channel and stream tests have the same outcome over the entire
    // plane. Preserve their depth contribution for the general traversal.
    unsigned root=0,depth=0;
    if(fast)while(tree.nodes[root].property==0||tree.nodes[root].property==1){
        require(++depth<=128,"JPEG XL MA tree depth");
        const auto& node=tree.nodes[root];
        root=node.next+(narrow(node.property?sid:c)<=node.split);
    }
    const auto& fixed=tree.nodes[root];
    // A leaf-only MA tree with zero or west prediction has no dependency
    // on the adaptive predictor, other channels or the property vector.
    // West starts each row at the first reconstructed value of the last row.
    if(fast&&fixed.property<0&&fixed.predictor<=1&&dst.w){
        const auto& leaf=fixed;
        if(prefixPlane(dst,leaf,input))return;
        const bool west=leaf.predictor==1;
        for(unsigned y=0;y<dst.h;++y){
            auto* row=dst.data.data()+size_t(y)*dst.w;
            i64 last=west&&y?*(row-dst.w):0;
            for(unsigned x=0;x<dst.w;++x){
                const i64 v=residual(leaf.context);
                row[x]=narrow(leaf.bias+v*leaf.multiplier+last);
                if(west)last=row[x];
            }
        }
        return;
    }
    if(fast&&fixed.property<0&&fixed.predictor!=6){
        for(unsigned y=0;y<dst.h;++y){
            auto* row=dst.data.data()+size_t(y)*dst.w;
            for(unsigned x=0;x<dst.w;++x){
                i64 prediction;
                if(fixed.predictor==5&&x&&y){
                    const int* up=row+x-dst.w;
                    const i64 w=row[x-1],n=*up;
                    prediction=std::clamp(n+w-up[-1],std::min(n,w),std::max(n,w));
                }else prediction=Around(dst,x,y).predict(fixed.predictor,0);
                row[x]=narrow(prediction+fixed.bias+i64(residual(fixed.context))*fixed.multiplier);
            }
        }
        return;
    }
    List<const Plane*> refs;
    for(unsigned i=c;i>0;i--)if(p[i-1].w==dst.w&&p[i-1].h==dst.h&&p[i-1].sx==dst.sx&&p[i-1].sy==dst.sy)refs.push_back(&p[i-1]);
    Adaptive wp(weights,tree.weighted?dst.w:0);
    for(unsigned y=0;y<dst.h;y++){
        i64 previous=0;
        for(unsigned x=0;x<dst.w;x++){
            Around a(dst,x,y);
            if(tree.weighted)wp.prepare(x,a);
            i64 prop[]={c,sid,y,x,std::abs(a.n),std::abs(a.w),a.n,a.w,a.w-previous,
                a.w+a.n-a.nw,a.w-a.nw,a.nw-a.n,a.n-a.ne,a.n-a.nn,a.w-a.ww,wp.largest};
            previous=prop[9];
            auto property=[&](int id)->i64{
                if(id<16)return prop[id];
                unsigned index=unsigned(id-16)/4;
                if(index>=refs.size())return 0;
                const auto& ref=*refs[index];
                i64 v=ref.data[size_t(y)*ref.w+x];
                if(id&2)v-=Around(ref,x,y).gradient();
                return (id&1)?v:std::abs(v);
            };
            const auto* leaf=tree.nodes.data()+root;
            for(unsigned step=depth;leaf->property>=0;++step){
                require(step<128,"JPEG XL MA tree depth");
                // MA properties are signed 32-bit samples, even across the
                // sign transition of a floating-point bit pattern.
                leaf=&tree.nodes[leaf->next+(narrow(property(leaf->property))<=leaf->split)];
            }
            i64 v=residual(leaf->context);
            v=leaf->bias+v*leaf->multiplier+a.predict(leaf->predictor,wp.output);
            const int stored=narrow(v);
            dst.data[size_t(y)*dst.w+x]=stored;
            if(tree.weighted)wp.record(x,stored);
        }
    }
}
void reverseColor(Planes& p,unsigned pos,unsigned type){
    auto& a=p.at(pos);auto& b=p.at(pos+1);auto& c=p.at(pos+2);
    require(a.w==b.w&&a.w==c.w&&a.h==b.h&&a.h==c.h,"JPEG XL colour transform dimensions");
    auto kind=type%7;
    for(size_t j=0;j<a.data.size();j++){
        i64 x=a.data[j],y=b.data[j],z=c.data[j];
        if(kind==6){
            i64 midpoint=x-(z>>1),blue=midpoint-(y>>1);
            x=blue+y;y=midpoint+z;z=blue;
        }else{
            if(kind&1)z+=x;
            if(kind/2==1)y+=x;
            if(kind/2==2)y+=(x+z)>>1;
        }
        a.data[j]=narrow(x);b.data[j]=narrow(y);c.data[j]=narrow(z);
    }
    switch(type/7){
    case 1:std::swap(a,b);std::swap(a,c);break;
    case 2:std::swap(a,b);std::swap(b,c);break;
    case 3:std::swap(b,c);break;case 4:std::swap(a,b);break;case 5:std::swap(a,c);break;
    }
}
}
void Modular::squeeze(Bits& b,Planes& p){
    auto split=[&](bool horizontal,bool inplace,unsigned first,unsigned count){
        unsigned end=first+count;
        require(end<=p.size()&&p.size()+count<=192&&transforms.size()<128,"JPEG XL squeeze channel limit");
        if(first<meta){
            require(inplace&&end<=meta,"Invalid JPEG XL meta squeeze");
            meta+=count;
        }
        Planes residual;
        for(unsigned c=first;c<end;++c){
            auto& main=p[c];
            require(main.w&&main.h&&main.sx<16&&main.sy<16,"JPEG XL squeeze dimensions");
            if(horizontal)++main.sx;else ++main.sy;
            Plane side=main;
            if(horizontal){main.w=(main.w+1)/2;side.w/=2;}
            else{main.h=(main.h+1)/2;side.h/=2;}
            residual.push_back(std::move(side));
        }
        unsigned offset=inplace?end:unsigned(p.size());
        p.insert(p.begin()+offset,residual.begin(),residual.end());
        transforms.push_back({2,first,count,offset,unsigned(horizontal)});
    };
    unsigned n=b.choice(0,{1,4},{9,6},{41,8});
    if(n){
        while(n--){
            bool horizontal=b.get()!=0,inplace=b.get()!=0;
            unsigned first=b.choice({0,3},{8,6},{72,10},{1096,13});
            split(horizontal,inplace,first,b.choice(1,2,3,{4,4}));
        }
        return;
    }
    require(p.size()>meta,"Empty JPEG XL squeeze");
    unsigned m=unsigned(p.size())-meta;
    if(m>=3&&p[meta].w==p[meta+1].w&&p[meta].h==p[meta+1].h){
        split(true,false,meta+1,2);split(false,false,meta+1,2);
    }
    if(p[meta].h>=p[meta].w&&p[meta].h>8)split(false,true,meta,m);
    while(p[meta].w>8||p[meta].h>8){
        if(p[meta].w>8)split(true,true,meta,m);
        if(p[meta].h>8)split(false,true,meta,m);
    }
}
namespace {
i64 trend(i64 left,i64 mean,i64 right){
    i64 x=left-mean,y=mean-right;
    if((x<0&&y>0)||(x>0&&y<0))return 0;
    i64 sign=left<right?-1:1;x=std::abs(x);y=std::abs(y);
    return sign*std::min({(4*x+3*y+6)/12,2*x+1,2*y});
}
void combine(Plane& low,const Plane& high,bool horizontal){
    require(horizontal?(low.sx&&low.h==high.h&&low.w>=high.w&&low.w-high.w<=1):
                       (low.sy&&low.w==high.w&&low.h>=high.h&&low.h-high.h<=1),"JPEG XL inverse squeeze shape");
    Plane out{low.w+(horizontal?high.w:0),low.h+(horizontal?0:high.h),{},low.sx-horizontal,low.sy-!horizontal};
    out.allocate();
    unsigned lines=horizontal?low.h:low.w,pairs=horizontal?high.w:high.h,n=horizontal?low.w:low.h;
    for(unsigned j=0;j<lines;j++){
        auto index=[&](const Plane& ch,unsigned i){return horizontal?j*ch.w+i:i*ch.w+j;};
        i64 left=low.data.at(index(low,0));
        for(unsigned i=0;i<pairs;i++){
            i64 mean=low.data.at(index(low,i)),right=low.data.at(index(low,std::min(n-1,i+1)));
            i64 d=high.data.at(index(high,i))+trend(left,mean,right);
            out.data[index(out,2*i)]=narrow(mean+d/2);left=mean+d/2-d;
            out.data[index(out,2*i+1)]=narrow(left);
        }
        if(n!=pairs)out.data[index(out,pairs*2)]=low.data.at(index(low,n-1));
    }
    low=std::move(out);
}
}
void Modular::read(Bits& b,Planes& p,const Tree* tree,unsigned sid,unsigned group){
    if(p.empty())return;
    bool use=b.get()!=0;
    if(!b.get())for(unsigned i=0;i<11;++i)weights[i]=int(b.get(i<7?5:4));
    unsigned n=b.choice(0,1,{2,4},{18,8});
    require(n<=64,"JPEG XL transform count limit");
    for(unsigned i=0;i<n;++i){
        unsigned kind=b.get(2);require(kind<=2,"Unknown JPEG XL transform");
        if(kind==2){squeeze(b,p);continue;}
        unsigned pos=b.choice({0,3},{8,6},{72,10},{1096,13});
        Transform t{kind,pos};
        if(!kind){
            t.n=b.choice(6,{0,2},{2,4},{10,6});
            require(t.n<42&&pos+3<=p.size(),"JPEG XL reversible colour index");
        }else{
            t.n=b.choice(1,3,4,{1,13});
            t.colors=b.choice({0,8},{256,10},{1280,12},{5376,16});
            t.delta=b.choice(0,{1,8},{257,10},{1281,16});t.pred=b.get(4);
            require(pos>=meta&&pos+t.n<=p.size()&&t.n<=16&&t.pred<14&&t.delta<=t.colors,"JPEG XL palette shape");
            p.erase(p.begin()+pos+1,p.begin()+pos+t.n);p.insert(p.begin(),Plane{t.colors,t.n,{}});++meta;
        }
        transforms.push_back(t);
    }
    std::unique_ptr<Tree> local;
    if(!use){local=std::make_unique<Tree>(b);tree=local.get();}
    require(tree!=nullptr,"JPEG XL global tree missing");
    unsigned end=0,width=0;
    u64 samplesTotal=0;
    for(const auto& ch:p)samplesTotal+=u64(ch.w)*ch.h;
    require(samplesTotal<=201326592,"JPEG XL Modular sample budget");
    while(end<p.size()&&(!group||end<meta||(p[end].w<=group&&p[end].h<=group))){
        width=std::max(width,p[end].w);++end;
    }
    decoded=end;
    Stream input(b,*tree->model);
    for(unsigned i=0;i<end;++i)if(p[i].w&&p[i].h)samples(p,i,sid,*tree,input,width,weights);
    input.finish();
}
void Modular::group(Bits& bits,Planes& p,const Tree* tree,const Frame& f,unsigned index,bool lf,unsigned depth,unsigned pass,Image* packed){
    unsigned side=lf?f.group*8:f.group,cols=lf?f.lx:f.gx;
    struct Part {unsigned c,x,y;};
    List<Part> regions;
    Planes tile;
    for(unsigned c=decoded;c<p.size();++c){
        auto& v=p[c];
        auto shift=std::min(v.sx,v.sy);
        if((shift>=3)!=lf||(!lf&&f.band[shift]!=pass))continue;
        unsigned tw=side>>v.sx,th=side>>v.sy;
        require(tw&&th,"Invalid JPEG XL group dimensions");
        if(!packed&&v.data.empty())v.allocate();
        unsigned x=tw*(index%cols),y=th*(index/cols);
        if(x>=v.w||y>=v.h)continue;
        regions.push_back({c,x,y});tile.push_back({std::min(tw,v.w-x),std::min(th,v.h-y),{},v.sx,v.sy});
    }
    if(packed)require(tile.size()==3,"JPEG XL packed RGB group");
    if(tile.empty())return;
    Modular m;
    m.read(bits,tile,tree,lf?1+f.lfCount()+index:18+3*f.lfCount()+index+pass*f.count());
    m.invert(tile,depth);
    require(tile.size()==regions.size(),"JPEG XL group channel count");
    if(packed){
        const auto x=regions[0].x,y=regions[0].y;
        const unsigned w=std::min(side,f.w-x),h=std::min(side,f.h-y);
        for(const auto& src:tile)
            require(src.w==w&&src.h==h&&src.data.size()==size_t(w)*h,"JPEG XL packed group coverage");
        for(unsigned row=0;row<h;++row){
            auto* dst=packed->pixels.data()+4*(size_t(y+row)*f.w+x);
            const int *r=&tile[0].at(0,row),*g=&tile[1].at(0,row),*b=&tile[2].at(0,row);
            for(unsigned j=0;j<w;++j,dst+=4){
                dst[0]=uint8_t(std::clamp(b[j],0,255));dst[1]=uint8_t(std::clamp(g[j],0,255));
                dst[2]=uint8_t(std::clamp(r[j],0,255));dst[3]=255;
            }
        }
        return;
    }
    for(unsigned i=0;i<regions.size();i++){
        auto [c,x,y]=regions[i];auto& src=tile[i];auto& dst=p[c];
        require(src.w<=dst.w-x&&src.h<=dst.h-y&&src.data.size()==size_t(src.w)*src.h,"JPEG XL group coverage");
        for(unsigned j=0;j<src.h;j++)std::copy_n(&src.at(0,j),src.w,&dst.at(x,y+j));
    }
}
void Modular::invert(Planes& p,unsigned depth){
    for(auto it=transforms.rbegin();it!=transforms.rend();++it){
        auto t=*it;
        if(t.type==2){
            for(unsigned i=0;i<t.n;++i)combine(p.at(t.begin+i),p.at(t.colors+i),t.delta!=0);
            p.erase(p.begin()+t.colors,p.begin()+t.colors+t.n);continue;
        }
        if(!t.type){reverseColor(p,t.begin,t.n);continue;}
        auto table=std::move(p.front());p.erase(p.begin());
        auto indices=std::move(p.at(t.begin));
        p.insert(p.begin()+t.begin,t.n-1,Plane{});
        for(unsigned c=0;c<t.n;++c){
            auto& out=p.at(t.begin+c);out={indices.w,indices.h,{},indices.sx,indices.sy};out.allocate();
            Adaptive wp(weights,t.pred==6?out.w:0);
            for(unsigned y=0;y<out.h;++y)for(unsigned x=0;x<out.w;++x){
                int index=indices.at(x,y);
                int v=0;
                if(index<0){
                    require(depth<=24,"JPEG XL delta palette precision");
                    // ISO/IEC 18181-1 delta palette in component-major order.
                    static constexpr int delta[3][72]={
                        {0,4,11,0,0,-10,-18,-27,-18,0,-32,-37,0,24,50,-45,-24,0,-34,-24,-45,64,-32,0,-32,-24,45,24,-45,80,64,0,0,-24,96,64,45,34,112,24,45,0,24,0,45,24,-24,0,96,128,64,144,96,-36,45,45,0,0,0,45,-128,24,-45,64,64,96,45,24,64,128,0,-24},
                        {0,4,0,0,-12,-10,-18,-27,-18,0,0,-37,-32,24,50,-24,-45,-24,-34,0,-45,64,0,-32,0,-45,24,-24,-24,80,0,0,-64,-24,96,64,-24,-34,112,-45,45,-32,-24,96,-24,-45,-45,-64,0,128,0,144,96,-36,-24,-45,0,128,96,24,0,-45,24,0,-64,0,-45,45,64,128,0,45},
                        {0,4,0,-13,0,-10,-18,-27,0,-32,0,-37,-32,45,50,-24,-45,-24,0,-24,-24,64,-32,0,32,-24,45,-45,24,80,0,-64,-64,45,96,0,-24,0,112,-45,-24,32,45,96,24,-24,24,0,0,128,64,144,0,36,-45,-24,-96,128,0,-45,0,24,-45,-64,-64,96,24,-45,-64,0,-128,-45}
                    };
                    unsigned code=unsigned(-1-index)%143;
                    if(c<3)v=delta[c][(code+1)/2]*(code%2?1:-1)*(1<<std::max(0,int(depth)-8));
                }else if(unsigned(index)<t.colors)v=table.at(unsigned(index),c);
                else{
                    require(depth<=24,"JPEG XL palette precision");
                    unsigned k=unsigned(index)-t.colors;
                    if(k<64)v=int(((k>>(2*c))&3)*((1u<<depth)-1)/4+(1u<<(depth>3?depth-3:0)));
                    else{k-=64;for(unsigned j=0;j<c;++j)k/=5;v=int((k%5)*((1u<<depth)-1)/4);}
                }
                Around a(out,x,y);if(t.pred==6)wp.prepare(x,a);
                if(index<int(t.delta))v=narrow(v+a.predict(t.pred,wp.output));
                out.at(x,y)=v;if(t.pred==6)wp.record(x,v);
            }
        }
    }
}
}
