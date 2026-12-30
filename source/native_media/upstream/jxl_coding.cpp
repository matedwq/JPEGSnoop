#include "jxl_internal.hpp"
#include "decode_policy.hpp"
#include <numeric>
namespace cpv::jxl {
void Hybrid::read(Bits& b,unsigned log){
    split=b.get(std::bit_width(log));
    require(split<=log,"Invalid JPEG XL split");
    if(split<log){
        hi=b.get(std::bit_width(split));
        require(hi<=split,"Invalid JPEG XL high bits");
        lo=b.get(std::bit_width(split-hi));
        require(hi+lo<=split,"Invalid JPEG XL low bits");
    }
}
unsigned Hybrid::expand(Bits& b,unsigned t)const{
    if(t<(1u<<split))return t;
    unsigned n=split-hi-lo+((t-(1u<<split))>>(hi+lo));
    require(n+hi+lo<32,"JPEG XL integer overflow");
    unsigned high=(1u<<hi)|((t>>lo)&((1u<<hi)-1));
    return ((high<<n|b.get(n))<<lo)|(t&((1u<<lo)-1));
}
void Code::build(const List<unsigned>& lengths){
    for(auto n:lengths)if(n)++count.at(n);
    unsigned key=0;
    for(unsigned k=1;k<=15;k++){
        key*=2;
        first[k]=key;begin[k]=unsigned(values.size());
        key+=count[k];
        for(unsigned j=0;j<lengths.size();j++)if(lengths[j]==k)values.push_back(j);
    }
    if(values.size()==1)constant=int(values.front());
    else require(key==32768,"Incomplete JPEG XL prefix tree");
    if(!decode_policy.scalar&&values.size()>2){
        unsigned depth=8;
        while(depth&&!count[depth])--depth;
        if(!depth)return;
        prefixTable.resize(1u<<depth);
        for(unsigned n=1;n<=depth;++n)for(unsigned i=0;i<count[n];++i){
            unsigned code=first[n]+i,low=0;
            for(unsigned k=0;k<n;++k){low=2*low+(code&1);code>>=1;}
            const auto entry=(values[begin[n]+i]<<4)|n;
            for(unsigned k=low;k<prefixTable.size();k+=1u<<n)prefixTable[k]=entry;
        }
    }
}
unsigned Code::huff(Bits& b)const{
    if(constant>=0)return unsigned(constant);
    if(count[1]==2)return values[b.get()];
    if(!prefixTable.empty()&&b.pos/8+1<b.data.size()){
        const auto p=b.data.data()+b.pos/8;
        const unsigned look=(unsigned(p[0])|(unsigned(p[1])<<8))>>(b.pos&7);
        const unsigned hit=prefixTable[look&(prefixTable.size()-1)];
        if(hit){b.pos+=hit&15;return hit>>4;}
    }
    // A short tail or a long code uses the checked canonical reader.
    for(unsigned n=1,v=0;n<=15;++n){
        v=v*2+b.get();
        if(v-first[n]<count[n])return values[begin[n]+(v-first[n])];
    }
    throw std::runtime_error("Invalid JPEG XL prefix");
}
void Code::prefix(Bits& b,unsigned size){
    if(size==1){constant=0;return;}
    unsigned skip=b.get(2);
    List<unsigned> lengths(size);
    if(skip==1){
        unsigned n=b.get(2)+1;
        std::array<unsigned,4> ids{};
        for(unsigned i=0;i<n;i++){
            ids[i]=b.get(std::bit_width(size-1));
            require(ids[i]<size&&!lengths[ids[i]],"Invalid JPEG XL simple alphabet");
            lengths[ids[i]]=n<=2?1:2;
        }
        if(n==3)lengths[ids[0]]=1;
        if(n==4&&b.get()){lengths[ids[0]]=1;lengths[ids[2]]=lengths[ids[3]]=3;}
    }else{
        constexpr unsigned order[]={1,2,3,4,0,5,17,6,16,7,8,9,10,11,12,13,14,15};
        List<unsigned> alphabet(18);
        for(unsigned i=skip,space=32;i<18&&space;++i){
            unsigned k=b.choice(0,4,3,6);
            if(k==6)k=b.get()?(b.get()?5:1):2;
            alphabet[order[i]]=k;
            if(k){require((32u>>k)<=space,"JPEG XL oversubscribed lengths");space-=32u>>k;}
        }
        Code meta;meta.build(alphabet);
        unsigned last=8,prev=0,run=0,cap=32768;
        for(unsigned i=0;i<size&&cap;){
            unsigned c=meta.huff(b),n=1,v=c;
            if(c>=16){
                unsigned extra=c-14;
                if(prev!=c)run=0;
                n=3+b.get(extra);
                if(run)n+=((run-2)<<extra)-run;
                run+=n;v=c==16?last:0;
            }else if(c)last=c;
            prev=c;
            require(n<=size-i,"JPEG XL prefix run limit");
            if(v){
                unsigned cost=n*(32768u>>v);
                require(cost<=cap,"Oversubscribed JPEG XL alphabet");cap-=cost;
            }
            std::fill_n(lengths.begin()+i,n,v);i+=n;
        }
        require(!cap,"Incomplete JPEG XL alphabet");
    }
    build(lengths);
}
namespace {
unsigned frequencyLog(Bits& b){
    switch(b.get(3)){
        case 0:return 10;
        case 1:for(unsigned v:{4u,0u,11u,13u})if(b.get())return v;return 12;
        case 2:return 7;
        case 3:return b.get()?1:3;
        case 4:return 6;
        case 5:return 8;
        case 6:return 9;
        default:return b.get()?2:5;
    }
}
unsigned back(unsigned v,unsigned width){
    if(!width)return std::min(v,1048575u)+1;
    if(v>=120)return std::min(v-120,1048575u)+1;
    // The first 120 codes enumerate neighbors by squared distance.
    static const auto positions=[](){
        List<std::pair<int,int>> offsets;
        for(int y=0;y<8;++y)for(int x=y?-7:1;x<=8;++x)offsets.emplace_back(x,y);
        auto key=[](auto p){auto [x,y]=p;return (x*x+y*y)*256-y*20-x;};
        std::sort(offsets.begin(),offsets.end(),[&](auto a,auto d){return key(a)<key(d);});
        return offsets;
    }();
    auto [x,y]=positions[v];return unsigned(std::max<i64>(1,x+i64(width)*y));
}
}
void Code::ans(Bits& b,unsigned log){
    const unsigned n=1u<<log,unit=4096/n;
    List<unsigned> f(n);
    if(b.get()){
        bool pair=b.get()!=0;
        unsigned x=b.variable(3);require(x<n,"JPEG XL ANS symbol limit");
        if(pair){
            unsigned y=b.variable(3);require(y<n&&y!=x,"Invalid JPEG XL ANS pair");
            f[x]=b.get(12);f[y]=4096-f[x];
        }else f[x]=4096;
    }else if(b.get()){
        unsigned m=b.variable(3)+1;require(m<=n,"JPEG XL uniform histogram limit");
        for(unsigned i=0;i<m;i++)f[i]=4096/m+unsigned(i<4096%m);
    }else{
        unsigned k=0;while(k<3&&b.get())++k;
        int precision=int(b.get(k)+(1u<<k)-1);
        unsigned m=b.variable(3)+3;
        require(m<=n&&precision<=13,"Invalid JPEG XL histogram");
        unsigned skip=m;
        for(unsigned i=0;i<m;){
            unsigned v=frequencyLog(b);
            if(v==13){
                unsigned r=b.variable(3)+4;
                require(r<=m-i,"Invalid JPEG XL ANS run");
                std::fill_n(f.begin()+i,r,13u);i+=r;
            }else{
                if(skip==m||v>f[skip])skip=i;
                f[i++]=v;
            }
        }
        require(skip<m&&(skip+1==m||f[skip+1]!=13),"Missing JPEG XL ANS frequency");
        unsigned sum=0;
        for(unsigned i=0;i<m;++i){
            if(i==skip){f[i]=0;continue;}
            if(f[i]==13)f[i]=i?f[i-1]:0;
            else if(f[i]){
                int exponent=int(f[i]-1),p=std::clamp(precision-(12-exponent)/2,0,exponent);
                f[i]=(1u<<exponent)+(b.get(p)<<(exponent-p));
            }
            sum+=f[i];
        }
        require(sum<4096,"JPEG XL ANS sum");f[skip]=4096-sum;
    }
    for(unsigned i=0;i<n;++i)if(f[i]==4096){constant=int(i);return;}
    List<unsigned> low,high,remaining=f;
    lookup.resize(4096);
    auto enqueue=[&](unsigned i){
        if(remaining[i]<unit)low.push_back(i);
        if(remaining[i]>unit)high.push_back(i);
    };
    for(unsigned i=0;i<n;i++)enqueue(i);
    while(!low.empty()){
        require(!high.empty(),"Invalid JPEG XL alias buckets");
        unsigned dst=low.back(),src=high.back();low.pop_back();high.pop_back();
        remaining[src]-=unit-remaining[dst];
        for(unsigned j=remaining[dst];j<unit;j++)lookup[dst*unit+j]={src,f[src],remaining[src]+j-remaining[dst]};
        enqueue(src);
    }
    for(unsigned i=0;i<n;i++)for(unsigned j=0;j<remaining[i];j++)lookup.at(i*unit+j)={i,f[i],j};
}
List<unsigned> clusters(Bits& b,unsigned n,unsigned depth){
    require(n&&n<=1048576&&depth<4,"JPEG XL context limit");
    List<unsigned> result(n);
    if(n==1)return result;
    if(b.get()){
        auto k=b.get(2);for(auto& v:result)v=b.get(k);
    }else{
        bool mtf=b.get()!=0;
        Model model(b,1,depth+1);
        require(n>2||!model.minimum,"Invalid JPEG XL context recursion");
        Stream stream(b,model);
        std::array<unsigned,256> list{};std::iota(list.begin(),list.end(),0u);
        for(auto& v:result){
            unsigned id=stream.take(0);require(id<256,"JPEG XL cluster limit");
            v=list[id];if(mtf)std::rotate(list.begin(),list.begin()+id,list.begin()+id+1);
        }
        stream.finish();
    }
    std::array<bool,256> present{};for(auto x:result)present[x]=true;
    unsigned last=*std::max_element(result.begin(),result.end());
    for(unsigned i=0;i<=last;++i)require(present[i],"Sparse JPEG XL clusters");
    return result;
}
Model::Model(Bits& b,unsigned n,unsigned depth){
    if(b.get()){
        threshold=b.choice(224,512,4096,{8,15});
        minimum=b.choice(3,4,{5,2},{9,8});
        length.read(b,8);++n;
    }
    map=clusters(b,n,depth);
    prefix=b.get()!=0;
    unsigned log=prefix?15:b.get(2)+5;
    codes.resize(*std::max_element(map.begin(),map.end())+1);
    for(auto& code:codes)code.cfg.read(b,log);
    if(prefix){
        List<unsigned> sizes(codes.size());
        for(auto& s:sizes){s=1+b.variable(4);require(s<=32768,"JPEG XL prefix size limit");}
        for(size_t i=0;i<codes.size();++i)codes[i].prefix(b,sizes[i]);
    }else for(auto& c:codes)c.ans(b,log);
}
Stream::Stream(Bits& bits,const Model& m):b(bits),model(m){
    if(!m.prefix)state=b.get(32);
}
unsigned Stream::token(unsigned idx){
    const auto& c=model.codes[idx];
    if(c.constant>=0)return unsigned(c.constant);
    if(model.prefix)return c.huff(b);
    return c.lookup[state&4095].decode(state,b);
}
unsigned Stream::take(unsigned context,unsigned width){
    unsigned x=0;
    if(!left){
        unsigned id=model.map.at(context),t=token(id);
        if(t>=model.threshold){
            auto length=model.length.expand(b,t-model.threshold);
            require(length<=0x3fffffffu&&written,"JPEG XL LZ length");
            left=length+model.minimum;
            auto d=model.map.back();
            distance=std::min({written,1u<<20,back(model.codes[d].cfg.expand(b,token(d)),width)});
        }else x=model.codes[id].cfg.expand(b,t);
    }
    if(left){--left;x=history.at((written-distance)&1048575);}
    if(model.minimum){
        if(history.size()<1048576)history.push_back(x);else history[written&1048575]=x;
        ++written;
    }
    return x;
}
void Stream::finish()const{
    require(!left&&(model.prefix||state==0x130000),"JPEG XL entropy final state");
}
}
