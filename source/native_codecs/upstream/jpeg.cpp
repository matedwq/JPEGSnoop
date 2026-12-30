#include "jpeg.hpp"
#include "jpeg_idct.hpp"
#include "jpeg_color.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>
#include <stdexcept>
#include <cstddef>

namespace cpv {
namespace {
using Byte=std::uint8_t;
using View=std::span<const Byte>;
constexpr std::size_t budget=256u*1024u*1024u;
[[noreturn]] void fail(const char* why){throw std::runtime_error(why);}
[[noreturn]] void invalid(const char* why){throw JpegDataError(why);}
constexpr std::array<unsigned,64> zigzag={
    0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,
    12,19,26,33,40,48,41,34,27,20,13,6,7,14,21,28,
    35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,
    58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63};
struct Cursor {
    View data;
    std::size_t p=0;
    unsigned byte(){if(p>=data.size())invalid("JPEG truncated");return data[p++];}
    unsigned word(){const auto hi=byte();return (hi<<8)|byte();}
    unsigned marker(){
        if(byte()!=255)invalid("JPEG expected marker");
        unsigned m;do{m=byte();}while(m==255);
        if(!m)invalid("JPEG invalid marker");
        return m;
    }
    View segment(){
        const auto n=word();
        if(n<2||n-2>data.size()-p)invalid("JPEG segment length");
        auto result=data.subspan(p,n-2);p+=n-2;return result;
    }
    bool done() const{return p==data.size();}
};
struct Bits {
    Cursor& c;
    std::uint64_t value=0;
    unsigned left=0;
    // Read only entropy bytes. Keep the cursor on the next marker, even
    // when a short Huffman code precedes a restart or the end of a scan.
    void fill(){
        while(left<24 && !c.done()){
            const auto* p=c.data.data()+c.p;
            if(c.data.size()-c.p>=4){
                const unsigned w=(unsigned(p[0])<<24)|(unsigned(p[1])<<16)|(unsigned(p[2])<<8)|p[3];
                if(!(((~w)-0x01010101u)&w&0x80808080u)){
                    value=(value<<32)|w;
                    left+=32;
                    c.p+=4;
                    return;
                }
            }
            if(*p==255){
                if(c.data.size()-c.p==1||p[1]!=0)break;
                ++c.p;
            }
            ++c.p;
            value=(value<<8)|*p;
            left+=8;
        }
    }
    unsigned peek(unsigned n) const{return unsigned(value>>(left-n))&((1u<<n)-1);}
    unsigned get(unsigned n){
        if(left<n){
            fill();
            if(left<n){
                if(c.data.size()-c.p<2)invalid("JPEG truncated");
                invalid("JPEG unexpected entropy marker");
            }
        }
        left-=n;
        return unsigned(value>>left)&((1u<<n)-1);
    }
    unsigned bit(){return get(1);}
    int receive(unsigned n){
        if(!n)return 0;
        auto v=get(n);
        return v<(1u<<(n-1))?int(v)-int((1u<<n)-1):int(v);
    }
    void align(){
        // Return complete unread bytes, including their stuffing, to the
        // marker parser. It must see unexpected tails exactly as supplied.
        while(left>=8){
            c.p-=(value&255u)==255u?2u:1u;
            value>>=8;
            left-=8;
        }
        if(left&&peek(left)!=(1u<<left)-1)invalid("JPEG entropy padding");
        left=0;
    }
};
struct Huffman {
    static constexpr unsigned look=10;
    struct Entry {Byte code,symbol;std::int16_t amplitude;};
    std::array<Entry,1u<<look> prefix{};
    std::array<unsigned,17> first{},count{},offset{};
    std::array<Byte,256> symbols{};
    bool ready=false;
    void read(Cursor& c){
        unsigned total=0,code=0;
        for(unsigned n=1;n<=16;++n){count[n]=c.byte();total+=count[n];}
        if(!total||total>256)invalid("JPEG Huffman size");
        unsigned index=0;
        for(unsigned n=1;n<=16;++n){
            code<<=1;first[n]=code;offset[n]=index;
            // JPEG reserves the all-ones code for entropy padding.
            if(code+count[n]>=(1u<<n)&&count[n])invalid("JPEG invalid Huffman tree");
            code+=count[n];index+=count[n];
        }
        for(unsigned i=0;i<total;++i)symbols[i]=static_cast<Byte>(c.byte());
        prefix.fill({});
        for(unsigned n=1;n<=look;++n)for(unsigned indexInLength=0;indexInLength<count[n];++indexInLength){
            const auto symbol=symbols[offset[n]+indexInLength];
            const unsigned bits=symbol&15, suffix=look-n;
            const unsigned start=(first[n]+indexInLength)<<suffix;
            for(unsigned k=0;k<(1u<<suffix);++k){
                int amplitude=0;
                if(bits && bits<=suffix){
                    const auto v=k>>(suffix-bits);
                    amplitude=v<(1u<<(bits-1))?int(v)-int((1u<<bits)-1):int(v);
                }
                prefix[start+k]={static_cast<Byte>(n),symbol,static_cast<std::int16_t>(amplitude)};
            }
        }
        ready=true;
    }
    unsigned slow(Bits& b) const{
        unsigned code=0;
        for(unsigned n=1;n<=16;++n){
            code=(code<<1)|b.bit();
            if(code>=first[n]&&code-first[n]<count[n])return symbols[offset[n]+code-first[n]];
        }
        invalid("JPEG invalid Huffman code");
    }
    unsigned decode(Bits& b) const{
        if(!ready)fail("JPEG missing Huffman table");
        if(b.left<look)b.fill();
        if(b.left>=look){
            const auto& e=prefix[b.peek(look)];
            if(e.code){b.left-=e.code;return e.symbol;}
        }
        return slow(b);
    }
};
using Block=std::array<int,64>;
using Samples=std::array<Byte,64>;
Samples idct(const Block& c){
    // At frequencies 0 and 4 each normalized basis value is exactly
    // +/-1/sqrt(2). Their products give signed eighths after scaling.
    // Avoid moving a true half-integer below the rounding boundary.
    if(c[4]||c[32]||c[36]){
        for(unsigned i=1;i<64;++i)
            if(c[i]&&i!=4&&i!=32&&i!=36)return jpeg_idct::transform(c);
        constexpr int sign[]{1,-1,-1,1,1,-1,-1,1};
        Samples out{};
        for(unsigned y=0;y<8;++y)for(unsigned x=0;x<8;++x){
            const int sum=c[0]+sign[x]*c[4]+sign[y]*(c[32]+sign[x]*c[36]);
            out[y*8+x]=static_cast<Byte>(std::clamp(sum+1028,0,2040)/8);
        }
        return out;
    }
    return jpeg_idct::transform(c);
}
struct Component {
    unsigned id=0,h=0,v=0,q=0,dc=0,ac=0;
    int predictor=0;
    unsigned sw=0,sh=0;
    std::vector<Byte> plane;
    unsigned bw=0,bh=0;
    std::vector<Block> coefficients;
    std::array<int,64> approximation{};
    std::array<unsigned,64> progressiveQuant{};
    bool quantLocked=false,quantRedefined=false,sequentialDone=false;
};
struct Decoder {
    Cursor c;
    std::array<std::array<unsigned,64>,4> quant{};
    std::array<bool,4> haveQuant{},wideQuant{};
    std::array<Huffman,4> dc{},ac{};
    std::array<Component,4> comp{};
    std::array<unsigned,4> order{};
    unsigned width=0,height=0,ncomp=0,maxh=0,maxv=0,restart=0;
    int adobe=-1;
    bool shortAdobe=false,conflictingAdobe=false;
    bool jfif=false,progressive=false,extended=false;
    // Tables may precede SOF. Check their destinations once the coding
    // process is known, and on each subsequent redefinition.
    bool nonBaselineTable=false,wideDefinition=false;
    bool baseline() const{return !tiff&&!progressive&&!extended;}
    bool checked=false;
    unsigned lines=0;
    void checkExtendedPrecision() const{
        if(!extended||!wideDefinition)return;
        if(ncomp==4)invalid("JPEG four-component 16-bit quantization table");
        // Keep the raw IDCT compatibility tests independent of the
        // application's 8-bit precision admission rule (T.81 B.2.4.1).
        if(checked)invalid("JPEG extended 16-bit quantization table");
    }
    void checkAdobe() const{
        if(shortAdobe)invalid("JPEG truncated Adobe APP14");
        if(conflictingAdobe)invalid("JPEG conflicting Adobe transforms");
        if(ncomp==3&&jfif&&adobe==0)
            throw JpegProfileError("JPEG ambiguous JFIF and Adobe RGB");
        if(ncomp==1&&adobe>0)
            throw JpegProfileError("JPEG unsupported grayscale transform");
        if(ncomp!=4)return;
        const bool named=comp[0].id=='C'&&comp[1].id=='M'&&comp[2].id=='Y'&&comp[3].id=='K';
        if(adobe!=0&&adobe!=2&&!(adobe==-1&&named))
            throw JpegProfileError("JPEG unsupported four-component color layout");
    }
    void app14(View p){
        if(p.size()<5||p[0]!='A'||p[1]!='d'||p[2]!='o'||p[3]!='b'||p[4]!='e')return;
        // APP14 may precede SOF. Remember damage even if a later marker
        // supplies a plausible transform. Never reinterpret earlier scans.
        if(p.size()<12)shortAdobe=true;
        else{
            if((ncomp==4||checked)&&scans&&adobe==-1)
                throw JpegProfileError("JPEG late Adobe transform");
            if(adobe!=-1&&adobe!=p[11])conflictingAdobe=true;
            adobe=p[11];
        }
        if((ncomp==4||checked)&&scans)checkAdobe();
    }
    void extendedTable(){
        nonBaselineTable=true;
        if(ncomp&&baseline())invalid("JPEG non-baseline table definition");
    }
    unsigned scans=0;
    bool tiff=false,loadingTables=false;
    unsigned tiffWidth=0,tiffHeight=0,tiffPhoto=0,tiffH=1,tiffV=1;
    unsigned globalQ=0,globalDC=0,globalAC=0;
    explicit Decoder(View b):c{b}{}
    void dqt(View payload){
        Cursor s{payload};if(s.done())invalid("JPEG empty DQT");
        while(!s.done()){
            const auto spec=s.byte(),precision=spec>>4,id=spec&15;
            if(precision>1||id>3)invalid("JPEG unsupported quantization table");
            if(precision){
                extendedTable();
                // T.81 B.2.4.1 requires Pq=0 at 8-bit sample precision,
                // even if this destination is overwritten before use.
                wideDefinition=true;
                if(progressive)invalid("JPEG progressive 16-bit quantization table");
                checkExtendedPrecision();
            }
            if(tiff){
                if(precision||(!loadingTables&&(globalQ&(1u<<id))))fail("TIFF JPEG quantization table");
                if(loadingTables)globalQ|=1u<<id;
            }
            for(auto index:zigzag){
                const auto v=precision?s.word():s.byte();
                if(!v)invalid("JPEG zero quantizer");
                quant[id][index]=v;
            }
            wideQuant[id]=precision!=0;haveQuant[id]=true;
            // T.81 B.2.2: reusing a destination is legal after the last
            // scan of a component. Remember writes even if later undone.
            if(progressive)for(auto& p:comp)
                if(p.quantLocked&&p.q==id)p.quantRedefined=true;
        }
    }
    void dht(View payload){
        Cursor s{payload};if(s.done())invalid("JPEG empty DHT");
        while(!s.done()){
            auto spec=s.byte();if((spec&0xef)>3)invalid("JPEG Huffman selector");
            if((spec&15)>1)extendedTable();
            if(tiff){
                auto& mask=(spec&16)?globalAC:globalDC;
                const auto bit=1u<<(spec&3);
                if(!loadingTables&&(mask&bit))fail("TIFF JPEG global Huffman redefinition");
                if(loadingTables)mask|=bit;
            }
            auto& h=(spec&16)?ac[spec&3]:dc[spec&3];
            h.read(s);
        }
    }
    void frame(View payload){
        if(ncomp)invalid("JPEG duplicate SOF");
        if(baseline()&&nonBaselineTable)invalid("JPEG non-baseline table definition");
        if(progressive&&wideDefinition)invalid("JPEG progressive 16-bit quantization table");
        Cursor s{payload};
        if(s.byte()!=8)fail("JPEG sample precision");
        height=s.word();width=s.word();ncomp=s.byte();
        checkExtendedPrecision();
        if(lines)height=lines;
        if(!width||!height||std::uint64_t(width)*height>budget/4||(ncomp!=1&&ncomp!=3&&ncomp!=4))
            fail("JPEG frame dimensions or components");
        unsigned blocks=0;
        for(unsigned i=0;i<ncomp;++i){
            auto& p=comp[i];p.id=s.byte();auto hv=s.byte();p.h=hv>>4;p.v=hv&15;p.q=s.byte();
            if(!p.h||p.h>4||!p.v||p.v>4||p.q>3)invalid("JPEG sampling or quant selector");
            for(unsigned j=0;j<i;++j)if(comp[j].id==p.id)invalid("JPEG duplicate component");
            if(progressive)p.approximation.fill(-1);
            maxh=std::max(maxh,p.h);maxv=std::max(maxv,p.v);blocks+=p.h*p.v;
        }
        // T.81 B.2.3 limits blocks in an interleaved MCU. A separate
        // component scan always carries one block per MCU.
        if(!s.done()||(tiff&&blocks>10))invalid("JPEG frame layout");
        if(tiff){
            const unsigned expectedComponents=tiffPhoto==5?4:tiffPhoto==2||tiffPhoto==6?3:1;
            if(width!=tiffWidth||height!=tiffHeight||ncomp!=expectedComponents)fail("TIFF JPEG frame mismatch");
            for(unsigned i=0;i<ncomp;++i){
                if(comp[i].h!=(i==0?tiffH:1)||comp[i].v!=(i==0?tiffV:1))fail("TIFF JPEG sampling mismatch");
            }
        }
        // Noninterleaved grayscale MCU is one block regardless of frame sampling.
        if(ncomp==1){comp[0].h=comp[0].v=maxh=maxv=1;}
    }
    void readBlock(Bits& b,Component& p,Samples& out){
        Block block{};
        auto n=dc[p.dc].decode(b);if(n>11)invalid("JPEG DC category");
        p.predictor+=b.receive(n);
        // Bound predictor on corrupt input before multiplication.
        const int limit=tiff?2048:1024;
        if(p.predictor< -limit||p.predictor>=limit)invalid("JPEG DC predictor range");
        block[0]=p.predictor*int(quant[p.q][0]);
        const auto& table=ac[p.ac];
        const auto& factors=quant[p.q];
        unsigned k=1;
        while(k<64){
            // All AC values have nonzero magnitude. When code and magnitude
            // both fit in the prefix, consume them in one bounded step.
            if(b.left<Huffman::look)b.fill();
            if(b.left>=Huffman::look){
                const auto e=table.prefix[b.peek(Huffman::look)];
                if(e.amplitude){
                    k+=e.symbol>>4;
                    if(k>=64)invalid("JPEG invalid AC run");
                    b.left-=e.code+(e.symbol&15u);
                    const auto pos=zigzag[k++];
                    block[pos]=int(e.amplitude)*int(factors[pos]);
                    continue;
                }
            }
            auto sym=table.decode(b);
            if(!sym)break;
            auto run=sym>>4,size=sym&15;
            if(!size){
                if(run!=15||k+16>64)invalid("JPEG invalid zero run");
                k+=16;continue;
            }
            if(size>10||k+run>=64)invalid("JPEG invalid AC run");
            k+=run;auto pos=zigzag[k++];
            block[pos]=b.receive(size)*int(quant[p.q][pos]);
        }
        out=idct(block);
    }
    void store(Component& p,const Samples& block,unsigned bx,unsigned by){
        if(bx*8>=p.sw||by*8>=p.sh)return;
        const auto n=std::min(8u,p.sw-bx*8);
        for(unsigned y=0;y<8&&by*8+y<p.sh;++y)
            std::copy_n(block.data()+y*8,n,p.plane.data()+std::size_t(by*8+y)*p.sw+bx*8);
    }
    static void halfSizeRow(const Component& p,unsigned x,unsigned y,unsigned count,Byte* dst){
        // Exact centered 2:1 interpolation with edge replication and a
        // single rounding after both axes. Each chunk starts at an even x.
        const unsigned row=y/2;
        const unsigned other=y%2?std::min(row+1,p.sh-1):(row?row-1:0);
        const auto* a=p.plane.data()+std::size_t(row)*p.sw;
        const auto* b=p.plane.data()+std::size_t(other)*p.sw;
        auto column=[&](unsigned j){return 3u*a[j]+b[j];};
        unsigned col=x/2;
        auto previous=column(col?col-1:0);
        auto current=column(col);
        for(unsigned i=0;i<count;i+=2,++col){
            const auto next=column(std::min(col+1,p.sw-1));
            const auto center=3u*current+8;
            dst[i]=static_cast<Byte>((center+previous)>>4);
            if(i+1<count)dst[i+1]=static_cast<Byte>((center+next)>>4);
            previous=current;
            current=next;
        }
    }
    struct Axis{unsigned a,b,weight,den;};
    static Axis axis(unsigned pos,unsigned factor,unsigned maximum,unsigned size){
        // Sample centers: (pos + 0.5)*factor/maximum - 0.5.
        // Clamp to valid, unpadded sample extents, including odd edges.
        const int numerator=int((2*pos+1)*factor)-int(maximum);
        const unsigned den=2*maximum;
        if(numerator<=0)return {0,0,0,den};
        const auto n=static_cast<unsigned>(numerator);
        const unsigned a=n/den;
        if(a>=size-1)return {size-1,size-1,0,den};
        return {a,a+1,n%den,den};
    }
    Byte at(const Component& p,unsigned x,unsigned y) const{
        if(p.h==maxh&&p.v==maxv)return p.plane[std::size_t(y)*p.sw+x];
        auto ax=axis(x,p.h,maxh,p.sw),ay=axis(y,p.v,maxv,p.sh);
        auto s=[&](unsigned xx,unsigned yy){return unsigned(p.plane[std::size_t(yy)*p.sw+xx]);};
        const auto top=s(ax.a,ay.a)*(ax.den-ax.weight)+s(ax.b,ay.a)*ax.weight;
        const auto bottom=s(ax.a,ay.b)*(ax.den-ax.weight)+s(ax.b,ay.b)*ax.weight;
        const auto den=ax.den*ay.den;
        return static_cast<Byte>((top*(ay.den-ay.weight)+bottom*ay.weight+den/2)/den);
    }
    void prepareProgressive(){
        std::uint64_t total=std::uint64_t(width)*height*4;
        const unsigned cols=(width+maxh*8-1)/(maxh*8),rows=(height+maxv*8-1)/(maxv*8);
        for(unsigned i=0;i<ncomp;++i){
            auto& p=comp[i];
            p.sw=(width*p.h+maxh-1)/maxh;p.sh=(height*p.v+maxv-1)/maxv;
            p.bw=cols*p.h;p.bh=rows*p.v;
            total+=std::uint64_t(p.sw)*p.sh+std::uint64_t(p.bw)*p.bh*sizeof(Block);
        }
        if(total>budget)throw JpegLimitError("JPEG progressive combined budget");
        for(unsigned i=0;i<ncomp;++i){
            auto& p=comp[i];p.coefficients.resize(std::size_t(p.bw)*p.bh);
            p.plane.resize(std::size_t(p.sw)*p.sh);
        }
    }
    static int dcValue(int value,int step){
        // T.81 A.4 and F.1.1.4. With an arithmetic right shift an
        // 11-bit negative DC may start at -step for Al greater than 10.
        if(value < -std::max(1024,step)||value>1023)invalid("JPEG progressive DC range");
        return value;
    }
    static int acValue(int value){
        if(value < -1024||value>1023)invalid("JPEG progressive AC range");
        return value;
    }
    static void refine(Bits& bits,int& coefficient,int step){
        if(bits.bit()&&(std::abs(coefficient)&step)==0){
            coefficient=acValue(coefficient+(coefficient<0?-step:step));
        }
    }
    void progressiveBlock(Bits& bits,Component& p,Block& block,
                          unsigned ss,unsigned se,unsigned ah,unsigned al,unsigned& eob){
        const int step=1<<al;
        if(!ss){
            if(!ah){
                auto n=dc[p.dc].decode(bits);if(n>11)invalid("JPEG progressive DC category");
                p.predictor+=bits.receive(n);
                // The prior predictor fits 11 signed bits, the difference
                // is at most 2047 and the largest scale is 8192.
                block[0]=dcValue(p.predictor*step,step);
            }else{
                // DC uses the signed coefficient's next binary bit (towards +infinity).
                block[0]=dcValue(block[0]|(bits.bit()?step:0),step);
            }
            return;
        }
        unsigned k=ss;
        if(!ah){
            if(eob){--eob;return;}
            while(k<=se){
                const auto symbol=ac[p.ac].decode(bits);
                const unsigned run=symbol>>4,size=symbol&15;
                if(!size){
                    if(run==15){if(k+16>se+1)invalid("JPEG progressive ZRL");k+=16;continue;}
                    eob=(1u<<run)+bits.get(run)-1;return;
                }
                if(size>10||k+run>se)invalid("JPEG progressive AC run");
                k+=run;block[zigzag[k++]]=acValue(bits.receive(size)*step);
            }
            return;
        }
        if(!eob){
            while(k<=se){
                const auto symbol=ac[p.ac].decode(bits);
                unsigned run=symbol>>4,size=symbol&15;
                int fresh=0;
                if(size){
                    if(size!=1)invalid("JPEG AC refinement size");
                    fresh=acValue(bits.bit()?step:-step);
                }else if(run!=15){
                    eob=(1u<<run)+bits.get(run);break;
                }else run=16;
                // Consume correction bits for existing nonzeros, counting only
                // zero coefficients towards the encoded run.
                while(k<=se){
                    auto& value=block[zigzag[k]];
                    if(value){refine(bits,value,step);++k;}
                    else if(run){--run;++k;if(!run&&!fresh)break;}
                    else break;
                }
                if(run)invalid("JPEG AC refinement zero run");
                if(fresh){
                    if(k>se||block[zigzag[k]])invalid("JPEG AC refinement placement");
                    block[zigzag[k++]]=fresh;
                }
            }
        }
        if(eob){
            for(;k<=se;++k)if(auto& value=block[zigzag[k]];value)refine(bits,value,step);
            --eob;
        }
    }
    void progressiveScan(View payload){
        if(!ncomp)invalid("JPEG progressive scan before frame");
        if(++scans>512)throw JpegLimitError("JPEG progressive scan limit");
        Cursor s{payload};const auto ns=s.byte();
        if(!ns||ns>ncomp)invalid("JPEG progressive scan components");
        unsigned blocks=0;
        for(unsigned i=0;i<ns;++i){
            auto id=s.byte(),selector=s.byte();unsigned j=0;
            while(j<ncomp&&comp[j].id!=id)++j;
            if(j==ncomp||(selector>>4)>3||(selector&15)>3)invalid("JPEG progressive selector");
            if(i&&j<=order[i-1])invalid("JPEG progressive scan component order");
            blocks+=comp[j].h*comp[j].v;
            if(ns>1&&blocks>10)invalid("JPEG progressive interleaved MCU exceeds ten blocks");
            order[i]=j;comp[j].dc=selector>>4;comp[j].ac=selector&15;
        }
        const auto ss=s.byte(),se=s.byte(),approx=s.byte(),ah=approx>>4,al=approx&15;
        if(!s.done()||ss>se||se>63||(!ss&&se)||(ss&&ns!=1)||al>13||ah>13||(ah&&ah!=al+1))
            invalid("JPEG progressive scan parameters");
        for(unsigned i=0;i<ns;++i){
            auto& p=comp[order[i]];
            if(!haveQuant[p.q]||(!ss&&!ah&&!dc[p.dc].ready)||(ss&&!ac[p.ac].ready))
                throw JpegProfileError("JPEG progressive missing table");
            if(!p.quantLocked){p.progressiveQuant=quant[p.q];p.quantLocked=true;}
            else if(p.quantRedefined||p.progressiveQuant!=quant[p.q])invalid("JPEG progressive quant changed");
            if(ss&&p.approximation[0]<0)invalid("JPEG AC before DC");
            for(unsigned k=ss;k<=se;++k){
                if(p.approximation[k]!=(ah?static_cast<int>(ah):-1))invalid("JPEG progressive scan order");
                p.approximation[k]=static_cast<int>(al);
            }
            p.predictor=0;
        }
        if(scans==1)prepareProgressive();
        const bool interleaved=ns>1;
        const auto& single=comp[order[0]];
        const unsigned cols=interleaved?(width+maxh*8-1)/(maxh*8):(single.sw+7)/8;
        const unsigned rows=interleaved?(height+maxv*8-1)/(maxv*8):(single.sh+7)/8;
        Bits bits{c};unsigned mcu=0,rst=0,eob=0;
        for(unsigned my=0;my<rows;++my)for(unsigned mx=0;mx<cols;++mx,++mcu){
            if(restart&&mcu&&mcu%restart==0){
                if(eob)invalid("JPEG EOB run crosses restart");
                bits.align();if(c.marker()!=0xd0+rst)invalid("JPEG progressive restart sequence");
                rst=(rst+1)&7;for(auto& p:comp)p.predictor=0;
            }
            for(unsigned i=0;i<ns;++i){
                auto& p=comp[order[i]];
                const unsigned h=interleaved?p.h:1,v=interleaved?p.v:1;
                for(unsigned by=0;by<v;++by)for(unsigned bx=0;bx<h;++bx){
                    auto& block=p.coefficients[std::size_t(my*v+by)*p.bw+mx*h+bx];
                    progressiveBlock(bits,p,block,ss,se,ah,al,eob);
                }
            }
        }
        if(eob)invalid("JPEG EOB run exceeds scan");
        bits.align();
    }
    Image finishProgressive(){
        if(!scans)invalid("JPEG missing progressive scans");
        for(unsigned i=0;i<ncomp;++i)
            if(comp[i].approximation[0]<0||!comp[i].quantLocked)invalid("JPEG missing progressive DC");
        for(unsigned i=0;i<ncomp;++i){
            auto& p=comp[i];
            for(unsigned by=0;by<(p.sh+7)/8;++by)for(unsigned bx=0;bx<(p.sw+7)/8;++bx){
                Block dequant=p.coefficients[std::size_t(by)*p.bw+bx];
                for(unsigned k=0;k<64;++k)dequant[k]*=static_cast<int>(p.progressiveQuant[k]);
                store(p,idct(dequant),bx,by);
            }
            std::vector<Block>().swap(p.coefficients);
        }
        return render();
    }
    bool rgbColor() const{
        if(tiff)return tiffPhoto==2;
        bool rgb=false;
        if(ncomp==3){
            const bool rgbIds=comp[0].id=='R'&&comp[1].id=='G'&&comp[2].id=='B';
            const bool yccIds=comp[0].id==1&&comp[1].id==2&&comp[2].id==3;
            if(adobe==0)rgb=true;
            else if(adobe==1)rgb=false;
            else if(adobe!=-1)throw JpegProfileError("JPEG unsupported Adobe transform");
            else if(jfif||yccIds)rgb=false;
            else if(rgbIds)rgb=true;
            else throw JpegProfileError("JPEG unknown color component layout");
        }
        return rgb;
    }
    void prepareSequential(){
        std::uint64_t total=std::uint64_t(width)*height*4;
        for(unsigned i=0;i<ncomp;++i){
            auto& p=comp[i];
            p.sw=(width*p.h+maxh-1)/maxh;p.sh=(height*p.v+maxv-1)/maxv;
            total+=std::uint64_t(p.sw)*p.sh;
        }
        if(total>budget)throw JpegLimitError("JPEG combined pixel budget");
        for(unsigned i=0;i<ncomp;++i)comp[i].plane.resize(std::size_t(comp[i].sw)*comp[i].sh);
    }
    void sequentialScan(View payload){
        if(!ncomp||++scans>ncomp)invalid("JPEG sequential scan count");
        Cursor s{payload};const auto ns=s.byte();
        if(!ns||ns>ncomp)invalid("JPEG sequential scan components");
        std::array<bool,4> seen{};
        unsigned blocks=0;
        for(unsigned i=0;i<ns;++i){
            auto id=s.byte();auto selector=s.byte();unsigned j=0;
            while(j<ncomp&&comp[j].id!=id)++j;
            if(j==ncomp||seen[j]||(selector>>4)>3||(selector&15)>3)invalid("JPEG scan selector");
            if(!tiff){
                if(baseline()&&(selector&0xee))invalid("JPEG baseline Huffman selector");
                if(i&&j<=order[i-1])invalid("JPEG scan component order");
                blocks+=comp[j].h*comp[j].v;
                if(ns>1&&blocks>10)invalid("JPEG interleaved MCU exceeds ten blocks");
            }
            seen[j]=true;order[i]=j;auto& p=comp[j];
            if(p.sequentialDone)invalid("JPEG duplicate sequential component");
            p.dc=selector>>4;p.ac=selector&15;p.predictor=0;
            if(!haveQuant[p.q]||!dc[p.dc].ready||!ac[p.ac].ready)throw JpegProfileError("JPEG missing table");
            if(wideQuant[p.q]&&!extended)fail("JPEG 16-bit quantization requires supported extended sequential mode");
        }
        if(s.byte()!=0||s.byte()!=63||s.byte()!=0||!s.done())invalid("JPEG non-sequential scan parameters");
        if(scans==1)prepareSequential();
        const bool interleaved=ns>1;
        const auto& single=comp[order[0]];
        const unsigned cols=interleaved?(width+maxh*8-1)/(maxh*8):(single.sw+7)/8;
        const unsigned rows=interleaved?(height+maxv*8-1)/(maxv*8):(single.sh+7)/8;
        Bits bits{c};unsigned mcu=0,rst=0;
        for(unsigned my=0;my<rows;++my)for(unsigned mx=0;mx<cols;++mx,++mcu){
            if(restart&&mcu&&mcu%restart==0){
                bits.align();if(c.marker()!=0xd0+rst)invalid("JPEG restart sequence");
                rst=(rst+1)&7;
                for(unsigned i=0;i<ns;++i)comp[order[i]].predictor=0;
            }
            for(unsigned i=0;i<ns;++i){
                auto& p=comp[order[i]];
                const unsigned h=interleaved?p.h:1,v=interleaved?p.v:1;
                for(unsigned by=0;by<v;++by)for(unsigned bx=0;bx<h;++bx){
                    Samples block{};readBlock(bits,p,block);
                    store(p,block,mx*h+bx,my*v+by);
                }
            }
        }
        bits.align();
        for(unsigned i=0;i<ns;++i)comp[order[i]].sequentialDone=true;
    }
    Image finishSequential(){
        if(!scans)invalid("JPEG missing sequential scans");
        for(unsigned i=0;i<ncomp;++i)
            if(!comp[i].sequentialDone)invalid("JPEG missing sequential component");
        return render();
    }
    static Byte multiply(Byte a,Byte b){
        return static_cast<Byte>((unsigned(a)*b+127)/255);
    }
    static Byte ycckChannel(Byte y,int offset,Byte k){
        // Match the 16.16 YCbCr conversion used by libjpeg. Round once
        // after both chroma terms, clamp the ink, then apply inverted K.
        const int ink=std::clamp(int(y)+((offset+32768)>>16),0,255);
        return multiply(static_cast<Byte>(255-ink),k);
    }
    Image render(){
        const bool rgb=rgbColor();
        Image out{width,height,std::vector<Byte>(std::size_t(width)*height*4)};
        if(ncomp==3&&!rgb){
            // Full-resolution planes are converted directly. Subsampled
            // planes use the existing centered interpolation in small
            // chunks, without adding full-frame allocation.
            constexpr unsigned chunk=256;
            std::array<std::array<Byte,chunk>,3> scratch{};
            for(unsigned y=0;y<height;++y)for(unsigned x=0;x<width;){
                const unsigned count=std::min(chunk,width-x);
                std::array<const Byte*,3> input{};
                for(unsigned i=0;i<3;++i){
                    const auto& p=comp[i];
                    if(p.h==maxh&&p.v==maxv)input[i]=p.plane.data()+std::size_t(y)*p.sw+x;
                    else{
                        if(p.h*2==maxh&&p.v*2==maxv)
                            halfSizeRow(p,x,y,count,scratch[i].data());
                        else
                            for(unsigned j=0;j<count;++j)scratch[i][j]=at(p,x+j,y);
                        input[i]=scratch[i].data();
                    }
                }
                jpeg_color::convert(input[0],input[1],input[2],out.pixels.data()+(std::size_t(y)*width+x)*4,count);
                x+=count;
            }
            return out;
        }
        for(unsigned y=0;y<height;++y)for(unsigned x=0;x<width;++x){
                    auto* d=out.pixels.data()+(std::size_t(y)*width+x)*4;
                    auto a=at(comp[0],x,y);
                    if(ncomp==1)d[0]=d[1]=d[2]=a;
                    else if(ncomp==4){
                        auto b=at(comp[1],x,y),z=at(comp[2],x,y),k=at(comp[3],x,y);
                        if(!tiff&&adobe==2){
                            // Adobe YCCK: YCbCr reconstructs non-inverted
                            // CMY; K is stored inverted.
                            const int cb=int(b)-128,cr=int(z)-128;
                            d[2]=ycckChannel(a,91881*cr,k);
                            d[1]=ycckChannel(a,-22554*cb-46802*cr,k);
                            d[0]=ycckChannel(a,116130*cb,k);
                        }else if(!tiff&&adobe==0){
                            d[2]=multiply(a,k);d[1]=multiply(b,k);d[0]=multiply(z,k);
                        }else{
                            // Named CMYK and TIFF Separated use normal ink
                            // amounts. TIFF ignores embedded APP markers.
                            const auto black=static_cast<Byte>(255-k);
                            d[2]=multiply(static_cast<Byte>(255-a),black);
                            d[1]=multiply(static_cast<Byte>(255-b),black);
                            d[0]=multiply(static_cast<Byte>(255-z),black);
                        }
                    }else{
                        auto b=at(comp[1],x,y),z=at(comp[2],x,y);
                        d[0]=z;d[1]=b;d[2]=a; // RGB, YCbCr handled above
                    }
                    d[3]=255;
        }
        return out;
    }
    void loadTiffTables(View data){
        if(data.empty())return;
        Cursor t{data};
        if(t.marker()!=0xd8)fail("TIFF JPEG tables SOI");
        loadingTables=true;
        while(!t.done()){
            const auto m=t.marker();
            if(m==0xd9){
                if(!t.done())fail("TIFF JPEG trailing table data");
                loadingTables=false;return;
            }
            auto p=t.segment();
            if(m==0xdb)dqt(p);
            else if(m==0xc4)dht(p);
            else if(m==0xdd||m==0xcc||(m>=0xe0&&m<=0xef)||m==0xfe){}
            else fail("TIFF JPEG invalid tables marker");
        }
        fail("TIFF JPEG missing tables EOI");
    }
    Image run(){
        if(c.marker()!=0xd8)fail("JPEG missing SOI");
        while(!c.done()){
            auto m=c.marker();
            if(lines&&scans==1&&m!=0xdc)invalid("JPEG missing DNL after first scan");
            if(m==0xd9){
                if(tiff&&!c.done())fail("TIFF JPEG trailing segment data");
                return progressive?finishProgressive():finishSequential();
            }
            if(m==0xd8||(m>=0xd0&&m<=0xd7)||m==1)invalid("JPEG unexpected marker");
            auto p=c.segment();
            if(tiff&&((m>=0xe0&&m<=0xef)||m==0xfe))continue;
            if(tiff&&(m==0xc1||m==0xc2))fail("TIFF JPEG nonbaseline frame");
            switch(m){
                case 0xdb:dqt(p);break;
                case 0xc4:dht(p);break;
                case 0xc0:frame(p);break;
                case 0xc1:extended=true;frame(p);break;
                case 0xc2:progressive=true;frame(p);break;
                case 0xdc:
                    if(!lines||scans!=1||p.size()!=2||256u*p[0]+p[1]!=lines)invalid("JPEG invalid DNL");
                    lines=0;
                    break;
                case 0xdd:{Cursor s{p};restart=s.word();if(!s.done())invalid("JPEG DRI length");break;}
                case 0xda:
                    if(!tiff&&(ncomp==4||checked)&&!scans)checkAdobe();
                    if(progressive)progressiveScan(p);else sequentialScan(p);break;
                case 0xe0:
                    if(p.size()>=5&&p[0]=='J'&&p[1]=='F'&&p[2]=='I'&&p[3]=='F'&&p[4]==0){
                        if(checked&&scans&&!jfif&&ncomp==3)throw JpegProfileError("JPEG late JFIF color");
                        jfif=true;
                    }
                    break;
                case 0xee:app14(p);break;
                default:if(!(m>=0xe0&&m<=0xef)&&m!=0xfe)throw JpegProfileError("JPEG unsupported marker or coding mode");
            }
        }
        fail("JPEG missing scan");
    }
};
}
Image decode_jpeg(std::span<const std::uint8_t> bytes){
    if(bytes.size()<4||bytes.size()>budget||bytes[0]!=255||bytes[1]!=0xd8)fail("JPEG input");
    return Decoder(bytes).run();
}
Image decode_checked_jpeg(std::span<const std::uint8_t> bytes,unsigned lines){
    if(bytes.size()<4||bytes.size()>budget||bytes[0]!=255||bytes[1]!=0xd8||lines>65535)fail("JPEG input");
    Decoder d(bytes);d.checked=true;d.lines=lines;
    return d.run();
}
Image decode_jpeg_tiff(std::span<const std::uint8_t> bytes,std::span<const std::uint8_t> tables,
                       unsigned width,unsigned height,unsigned photo,unsigned hsub,unsigned vsub){
    if(bytes.size()<4||bytes.size()>budget||tables.size()>1024u*1024u)fail("TIFF JPEG input");
    Decoder d(bytes);d.tiff=true;d.tiffWidth=width;d.tiffHeight=height;d.tiffPhoto=photo;
    d.tiffH=hsub;d.tiffV=vsub;d.loadTiffTables(tables);
    return d.run();
}
}
