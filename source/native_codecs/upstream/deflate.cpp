#include "deflate.hpp"
#include <algorithm>
#include <cstring>
#include <array>
#include <queue>
#include <utility>
#include <functional>
#include <stdexcept>
#include <vector>
namespace cpv::deflate {
namespace {
[[noreturn]] void bad(){throw std::runtime_error("invalid or oversized zlib/DEFLATE stream");}
constexpr unsigned lb[]={3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258};
constexpr unsigned le[]={0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0};
constexpr unsigned db[]={1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577};
constexpr unsigned de[]={0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13};
constexpr unsigned order[]={16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15};
struct Reader{
    View b;std::size_t p=0;
    // Inputs are bounded by the codec before any bit offset is formed.
    unsigned peek(unsigned n) const {
        const auto i=p/8;
        unsigned v=b[i];
        if(i+1<b.size())v|=unsigned(b[i+1])<<8;
        if(n+p%8>16)v|=unsigned(b[i+2])<<16;
        return (v>>(p%8))&((1u<<n)-1);
    }
    unsigned get(unsigned n) {
        if(!n)return 0;
        if(n>16||p>b.size()*8||n>b.size()*8-p)bad();
        const auto v=peek(n);p+=n;return v;
    }
    void align(){p=(p+7)&~std::size_t(7);}
};
struct Writer{
    Bytes b;unsigned bit=0;
    void put(unsigned v,unsigned n){for(unsigned i=0;i<n;++i){if(!bit)b.push_back(0);b.back()|=static_cast<std::uint8_t>(((v>>i)&1u)<<bit);bit=(bit+1)%8;}}
    void code(unsigned v,unsigned n){for(unsigned i=n;i>0;--i)put((v>>(i-1))&1u,1);}
    void align(){bit=0;}
};
struct Tree{
    std::array<unsigned,16> count{},first{},offset{};
    std::vector<unsigned> symbols;
    static constexpr unsigned width=9;
    std::array<std::uint16_t,1u<<width> lookup{};
    unsigned max=0;
    explicit Tree(const std::vector<unsigned>& lengths,bool allowEmpty=false,bool allowSingle=true){
        for(auto n:lengths){if(n>15)bad();if(n){++count[n];max=std::max(max,n);}}
        if(!max){if(!allowEmpty)bad();return;}
        int left=1;unsigned code=0,off=0;
        for(unsigned n=1;n<=15;++n){left=left*2-static_cast<int>(count[n]);if(left<0)bad();code=(code+count[n-1])*2;first[n]=code;offset[n]=off;off+=count[n];}
        if(left && !(allowSingle&&max==1&&off==1))bad();
        symbols.resize(off);auto next=offset;
        for(unsigned s=0;s<lengths.size();++s)if(const auto n=lengths[s]){
            const auto slot=next[n]++;
            symbols[slot]=s;
            if(n>width)continue;
            const auto canonical=first[n]+slot-offset[n];
            unsigned key=0;
            for(unsigned i=0;i<n;++i)key=key*2+((canonical>>i)&1u);
            for(;key<lookup.size();key+=1u<<n)
                lookup[key]=static_cast<std::uint16_t>((s<<4)|n);
        }
    }
    unsigned read(Reader& r)const{
        if(r.p+width<=r.b.size()*8){
            const auto hit=lookup[r.peek(width)];
            if(hit){r.p+=hit&15;return hit>>4;}
        }
        unsigned code=0;
        for(unsigned n=1;n<=max;++n){code=(code<<1)|r.get(1);if(code>=first[n]&&code-first[n]<count[n])return symbols[offset[n]+code-first[n]];}
        bad();
    }
};
std::vector<unsigned> fixedLit(){std::vector<unsigned> n(288,8);for(unsigned i=144;i<256;++i)n[i]=9;for(unsigned i=256;i<280;++i)n[i]=7;return n;}
void fixedCode(Writer& w,unsigned s){
    if(s<144)w.code(48+s,8);else if(s<256)w.code(400+s-144,9);else if(s<280)w.code(s-256,7);else w.code(192+s-280,8);
}
std::uint32_t adler(View b){
    std::uint32_t a=1,s=0;
    while(!b.empty()){
        // 5552 is the maximum block before the 32-bit sum can overflow.
        const auto k=std::min<std::size_t>(5552,b.size());
        for(auto v:b.first(k)){a+=v;s+=a;}
        a%=65521;s%=65521;b=b.subspan(k);
    }
    return (s<<16)|a;
}
void decodeBlock(Reader& r,const Tree& lit,const Tree& dist,Bytes& out,std::size_t expected,unsigned window){
    for(;;){
        unsigned s=lit.read(r);
        if(s<256){if(out.size()==expected)bad();out.push_back(static_cast<std::uint8_t>(s));continue;}
        if(s==256)return;
        if(s>285)bad();
        unsigned n=lb[s-257]+r.get(le[s-257]);
        unsigned d=dist.read(r);if(d>=30)bad();
        d=db[d]+r.get(de[d]);
        if(d>window||d>out.size())bad();
        const auto start=out.size();
        const auto take=std::min<std::size_t>(n,expected-start);
        out.resize(start+take);
        // Every copy is nonoverlapping, even for self-referencing matches.
        auto* target=out.data()+start;
        if(d==1)std::memset(target,target[-1],take);
        else for(std::size_t pos=0;pos<take;){
            const auto k=std::min<std::size_t>(take-pos,d+pos);
            std::memcpy(target+pos,target-d,k);
            pos+=k;
        }
        if(take!=n)bad();
    }
}
void dynamicBlock(Reader& r,Bytes& out,std::size_t expected,unsigned window){
    unsigned nl=r.get(5)+257,nd=r.get(5)+1,nc=r.get(4)+4;
    if(nl>286||nd>32)bad();
    std::vector<unsigned> cl(19);for(unsigned i=0;i<nc;++i)cl[order[i]]=r.get(3);
    Tree codes(cl,false,false);std::vector<unsigned> all;all.reserve(nl+nd);
    while(all.size()<nl+nd){
        auto s=codes.read(r);if(s<16){all.push_back(s);continue;}
        unsigned n=0,v=0;
        if(s==16){if(all.empty())bad();v=all.back();n=r.get(2)+3;}
        else if(s==17)n=r.get(3)+3;else if(s==18)n=r.get(7)+11;else bad();
        if(n>nl+nd-all.size())bad();all.insert(all.end(),n,v);
    }
    if(!all[256])bad();
    Tree lit(std::vector<unsigned>(all.begin(),all.begin()+nl));
    Tree dist(std::vector<unsigned>(all.begin()+nl,all.end()),true);
    decodeBlock(r,lit,dist,out,expected,window);
}
Bytes stored(View b){
    Writer w;std::size_t p=0;
    do{unsigned n=static_cast<unsigned>(std::min<std::size_t>(65535,b.size()-p));
        w.put(p+n==b.size(),1);w.put(0,2);w.align();w.put(n,16);w.put(n^65535u,16);
        w.b.insert(w.b.end(),b.begin()+p,b.begin()+p+n);p+=n;
    }while(p<b.size());return std::move(w.b);
}
unsigned hash3(View b,std::size_t p){return ((unsigned(b[p])*251u+unsigned(b[p+1]))*251u+b[p+2])&65535u;}
struct Token {unsigned symbol, length=0, distance=0, dist_symbol=0;};
std::vector<Token> tokenize(View b,unsigned depth){
    std::vector<Token> tokens;
    std::vector<int> head(65536,-1),prev(b.size(),-1);
    auto insert=[&](std::size_t p){if(b.size()-p>=3){auto h=hash3(b,p);prev[p]=head[h];head[h]=static_cast<int>(p);}};
    for(std::size_t p=0;p<b.size();){
        std::size_t best=0,dist=0;
        if(b.size()-p>=3){int k=head[hash3(b,p)];unsigned tries=0;auto max=std::min<std::size_t>(258,b.size()-p);
            while(k>=0&&tries++<depth){auto q=static_cast<std::size_t>(k),d=p-q;if(d>32768)break;
                std::size_t n=0;while(n<max&&b[q+n]==b[p+n])++n;
                if(n>best){best=n;dist=d;if(n==max)break;}k=prev[q];
            }
        }
        if(best>=4){
            unsigned l=28;while(lb[l]>best)--l;
            unsigned d=29;while(db[d]>dist)--d;
            tokens.push_back({257+l,static_cast<unsigned>(best),static_cast<unsigned>(dist),d});
            for(std::size_t i=0;i<best;++i)insert(p+i);p+=best;
        }else{tokens.push_back({b[p]});insert(p++);}
    }
    tokens.push_back({256});return tokens;
}
Bytes fixed(const std::vector<Token>& tokens){
    Writer w;w.put(1,1);w.put(1,2);
    for(const auto& t:tokens){
        fixedCode(w,t.symbol);
        if(t.symbol>256){auto l=t.symbol-257,d=t.dist_symbol;w.put(t.length-lb[l],le[l]);w.code(d,5);w.put(t.distance-db[d],de[d]);}
    }
    return std::move(w.b);
}
// Build bounded, complete canonical lengths. Rescale weights only when a
// normal Huffman tree exceeds the RFC limit; equal weights ensure termination.
std::vector<unsigned> lengths(std::vector<std::uint64_t> freq,unsigned maxbits){
    std::size_t active=0;for(auto f:freq)if(f)++active;
    for(std::size_t i=0;active<2&&i<freq.size();++i)if(!freq[i]){freq[i]=1;++active;}
    if(active<2||active>(std::size_t(1)<<maxbits))bad();
    struct Node{int left,right,symbol;};
    for(;;){
        std::vector<Node> nodes;
        using Item=std::pair<std::uint64_t,int>;
        std::priority_queue<Item,std::vector<Item>,std::greater<Item>> q;
        for(unsigned i=0;i<freq.size();++i)if(freq[i]){
            q.emplace(freq[i],static_cast<int>(nodes.size()));nodes.push_back({-1,-1,static_cast<int>(i)});
        }
        while(q.size()>1){
            auto a=q.top();q.pop();auto b=q.top();q.pop();
            q.emplace(a.first+b.first,static_cast<int>(nodes.size()));nodes.push_back({a.second,b.second,-1});
        }
        std::vector<unsigned> result(freq.size());unsigned longest=0;
        auto walk=[&](auto&& self,int i,unsigned depth)->void{
            const auto& n=nodes[i];
            if(n.symbol>=0){result[n.symbol]=depth;longest=std::max(longest,depth);}
            else{self(self,n.left,depth+1);self(self,n.right,depth+1);}
        };
        walk(walk,q.top().second,0);
        if(longest<=maxbits)return result;
        for(auto& f:freq)if(f)f=(f+1)/2;
    }
}
struct Codes{
    std::vector<unsigned> len,code;
    explicit Codes(std::vector<unsigned> lengths):len(std::move(lengths)),code(len.size()){
        std::array<unsigned,16> count{},next{};
        for(auto n:len)if(n)++count[n];
        unsigned c=0;for(unsigned i=1;i<=15;++i){c=(c+count[i-1])*2;next[i]=c;}
        for(std::size_t i=0;i<len.size();++i)if(len[i])code[i]=next[len[i]]++;
    }
    void emit(Writer& w,unsigned symbol)const{if(symbol>=len.size()||!len[symbol])bad();w.code(code[symbol],len[symbol]);}
};
struct Repeat{unsigned symbol,extra,bits;};
std::vector<Repeat> encodeLengths(const std::vector<unsigned>& all){
    std::vector<Repeat> out;
    for(std::size_t p=0;p<all.size();){
        unsigned v=all[p];std::size_t end=p+1;while(end<all.size()&&all[end]==v)++end;
        auto n=end-p;
        if(!v){
            while(n>=11){unsigned k=static_cast<unsigned>(std::min<std::size_t>(138,n));out.push_back({18,k-11,7});n-=k;}
            if(n>=3){unsigned k=static_cast<unsigned>(std::min<std::size_t>(10,n));out.push_back({17,k-3,3});n-=k;}
        }else{
            out.push_back({v,0,0});--n;
            while(n>=3){unsigned k=static_cast<unsigned>(std::min<std::size_t>(6,n));out.push_back({16,k-3,2});n-=k;}
        }
        while(n){out.push_back({v,0,0});--n;}p=end;
    }
    return out;
}
Bytes dynamic(const std::vector<Token>& tokens){
    std::vector<std::uint64_t> lf(286),df(30);
    for(auto t:tokens){++lf[t.symbol];if(t.symbol>256)++df[t.dist_symbol];}
    auto ll=lengths(lf,15),dl=lengths(df,15);
    while(ll.size()>257&&!ll.back())ll.pop_back();
    while(dl.size()>1&&!dl.back())dl.pop_back();
    Codes lit(ll),dist(dl);
    std::vector<unsigned> all=ll;all.insert(all.end(),dl.begin(),dl.end());
    auto repeats=encodeLengths(all);
    std::vector<std::uint64_t> cf(19);for(auto r:repeats)++cf[r.symbol];
    Codes cl(lengths(cf,7));unsigned nc=19;while(nc>4&&!cl.len[order[nc-1]])--nc;
    Writer w;w.put(1,1);w.put(2,2);
    w.put(static_cast<unsigned>(ll.size()-257),5);w.put(static_cast<unsigned>(dl.size()-1),5);w.put(nc-4,4);
    for(unsigned i=0;i<nc;++i)w.put(cl.len[order[i]],3);
    for(auto r:repeats){cl.emit(w,r.symbol);w.put(r.extra,r.bits);}
    for(auto t:tokens){
        lit.emit(w,t.symbol);
        if(t.symbol>256){auto l=t.symbol-257,d=t.dist_symbol;w.put(t.length-lb[l],le[l]);dist.emit(w,d);w.put(t.distance-db[d],de[d]);}
    }
    return std::move(w.b);
}
void inflate(View input,std::size_t expected,Bytes& out,bool partial){
    if(input.size()<6||input.size()>pack::limit+pack::limit/4+65536||expected>pack::limit)bad();
    unsigned cmf=input[0],flg=input[1];
    if((cmf&15)!=8||(cmf>>4)>7||((cmf*256+flg)%31)||(flg&32))bad();
    unsigned window=1u<<((cmf>>4)+8);
    Reader r{partial ? input.subspan(2) : input.subspan(2,input.size()-6)};
    out.reserve(expected);
    bool final=false;
    while(!final){
        final=r.get(1)!=0;auto type=r.get(2);
        if(type==0){
            r.align();unsigned n=r.get(16),inv=r.get(16);
            if((n^65535u)!=inv)bad();
            const auto offset=r.p/8;
            if(offset>r.b.size())bad();
            const auto take=std::min<std::size_t>({n,r.b.size()-offset,expected-out.size()});
            const auto bytes=r.b.subspan(offset,take);
            out.insert(out.end(),bytes.begin(),bytes.end());
            if(take!=n)bad();
            r.p+=std::size_t(n)*8;
        }
        else if(type==1){Tree lit(fixedLit()),dist(std::vector<unsigned>(32,5));decodeBlock(r,lit,dist,out,expected,window);}
        else if(type==2)dynamicBlock(r,out,expected,window);
        else bad();
    }
    if(partial)return;
    if((r.p+7)/8!=r.b.size()||out.size()!=expected)bad();
    std::uint32_t checksum=0;for(auto v:input.last(4))checksum=(checksum<<8)|v;
    if(adler(out)!=checksum)bad();
}
}
Bytes inflate_zlib(View input,std::size_t expected){
    Bytes out;
    inflate(input,expected,out,false);
    return out;
}

// Only the damaged PNG inspector consumes this output. No successful
// stream status, missing bytes or synthetic end marker are supplied.
Bytes damaged_png_bytes(View input,std::size_t limit){
    Bytes out;
    try {inflate(input,limit,out,true);}
    catch(const std::runtime_error&) {}
    return out;
}
Bytes encode_zlib(View input,unsigned depth,BlockMode mode){
    if(input.size()>pack::limit||!depth||depth>4096)bad();
    Bytes best;
    if(mode==BlockMode::stored)best=stored(input);
    else{
        auto tokens=tokenize(input,depth);
        if(mode==BlockMode::fixed)best=fixed(tokens);
        else if(mode==BlockMode::dynamic)best=dynamic(tokens);
        else if(mode==BlockMode::adaptive){
            best=stored(input);
            auto a=fixed(tokens),b=dynamic(tokens);
            if(a.size()<best.size())best=std::move(a);
            if(b.size()<best.size())best=std::move(b);
        }else bad();
    }
    Bytes out{0x78,0x01};out.insert(out.end(),best.begin(),best.end());
    auto sum=adler(input);for(int shift=24;shift>=0;shift-=8)out.push_back(static_cast<std::uint8_t>(sum>>shift));return out;
}
}
