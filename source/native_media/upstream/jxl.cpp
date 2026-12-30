#include "jxl_transform.hpp"
#include <numeric>
#include <future>
#include "heif_parallel.hpp"
namespace cpv {
namespace {
constexpr uint8_t magic[]={0,0,0,12,74,88,76,32,13,10,135,10};
}
bool has_jxl_signature(std::span<const uint8_t> b)noexcept{
    return (b.size()>=2&&b[0]==255&&b[1]==10)||(b.size()>=12&&std::equal(std::begin(magic),std::end(magic),b.begin()));
}
namespace jxl {
namespace {
u64 big(Bytes b,unsigned n=4){
    require(b.size()>=n,"JPEG XL box truncated");
    u64 x=0;for(unsigned i=0;i<n;++i)x=256*x+b[i];return x;
}
Bytes unpack(Bytes b,List<uint8_t>& joined){
    require(b.size()<=512ull*1024*1024&&has_jxl_signature(b),"Invalid JPEG XL signature or size");
    if(b[0]==255)return b;
    b=b.subspan(12);
    bool brand=false,complete=false;
    Bytes raw;
    unsigned next=0,count=0;
    while(!b.empty()){
        require(++count<65536&&b.size()>=8,"Invalid JPEG XL box list");
        u64 size=big(b),type=big(b.subspan(4)),head=8;
        if(size==1){size=big(b.subspan(8),8);head=16;}
        else if(!size)size=b.size();
        require(size>=head&&size<=b.size(),"JPEG XL box outside file");
        auto part=b.subspan(head,size-head);b=b.subspan(size);
        if(type==0x66747970){
            require(!brand&&count==1&&part.size()>=12&&part.size()%4==0&&big(part)==0x6a786c20&&big(part.subspan(4))==0,"Invalid JPEG XL brand");
            for(size_t i=8;i<part.size();i+=4)brand|=big(part.subspan(i))==0x6a786c20;
        }else if(type==0x6a786c63){
            require(brand&&!complete&&!next&&!part.empty(),"Invalid JPEG XL codestream box");
            raw=part;complete=true;
        }else if(type==0x6a786c70){
            unsigned seq=unsigned(big(part));
            require(brand&&!complete&&(seq&0x7fffffff)==next&&part.size()>4,"Invalid JPEG XL fragment order");
            ++next;complete=(seq>>31)!=0;
            // A single final fragment is already a contiguous codestream.
            if(next==1&&complete)raw=part.subspan(4);
            else joined.insert(joined.end(),part.begin()+4,part.end());
        }else if(type==0x6a786c6c){
            require(!next&&!complete&&part.size()==1&&(part[0]==5||part[0]==10),"Invalid JPEG XL level");
        }else require(brand&&type!=0x4a584c20,"Invalid JPEG XL signature box");
    }
    // Some encoders omit the final flag. Section lengths and the last
    // frame still have to consume the complete concatenated codestream.
    require(complete||next,"Incomplete JPEG XL container");
    return next&&!raw.data()?Bytes(joined):raw;
}
std::pair<unsigned,unsigned> dimensions(Bits& b){
    bool compact=b.get()!=0;
    auto side=[&]{return compact?8*(b.get(5)+1):b.choice({1,9},{1,13},{1,18},{1,30});};
    unsigned h=side(),ratio=b.get(3);
    constexpr unsigned a[]={0,1,6,4,3,16,5,2},d[]={1,1,5,3,2,9,4,1};
    unsigned w=ratio?unsigned(u64(h)*a[ratio]/d[ratio]):side();
    require(w&&h&&w<=262144&&h<=262144&&u64(w)*h<=67108864,"JPEG XL image size limit");
    return {w,h};
}
unsigned depth(Bits& b,unsigned& exponent){
    if(b.get()){
        auto n=b.choice(32,16,24,{1,6});
        exponent=b.get(4)+1;
        require(n<=32&&exponent>=2&&exponent<=8&&n>exponent+1&&n-exponent<=24,"JPEG XL floating point range");
        return n;
    }
    auto n=b.choice(8,10,12,{1,6});require(n<=24,"JPEG XL precision limit");return n;
}
void previewSize(Bits& b,JxlInfo& j){
    const bool blocks=b.get()!=0;
    auto side=[&]{return blocks?8*b.choice(16,32,{1,5},{33,9}):b.choice({1,6},{65,8},{321,10},{1345,12});};
    unsigned h=side(),ratio=b.get(3);
    constexpr unsigned a[]={0,1,6,4,3,16,5,2},d[]={1,1,5,3,2,9,4,1};
    j.previewW=ratio?h*a[ratio]/d[ratio]:side();j.previewH=h;
    require(j.previewW<=4096&&j.previewH<=4096,"JPEG XL preview limit");
}
}
Reader::Reader(Bytes src):bits{unpack(src,assembled)}{
    auto& b=bits;bool useIcc=false;
    require(b.get(16)==0xaff,"JPEG XL signature missing");
    auto [w,h]=dimensions(b);info.width=w;info.height=h;
    if(!b.get()){
        bool extra=b.get()!=0;
        if(extra){
            info.orientation=b.get(3)+1;
            if(b.get())dimensions(b);
            if(b.get())previewSize(b,info);
            if((info.animated=b.get()!=0)){
                info.tps=b.choice(100,1000,{1,10},{1,30});
                info.den=b.choice(1,1001,{1,8},{1,10});
                info.loops=b.choice(0,{0,3},{0,16},{0,32});info.timecodes=b.get()!=0;
            }
        }
        info.depth=depth(b,info.exponent);b.get();
        info.extras=b.choice(0,1,{2,4},{1,12});
        require(info.extras<=8,"JPEG XL extra channel limit");
        for(unsigned i=0;i<info.extras;++i){
            unsigned type=0,n=8,exponent=0;bool associated=false;
            if(!b.get()){
                type=b.enumeration();
                n=depth(b,exponent);info.dimShift[i]=b.choice(0,3,4,{1,3});
                require(info.dimShift[i]<=3,"JPEG XL extra-channel sampling ratio");
                b.name();
                if(!type)associated=b.get()!=0;
                else if(type==2){
                    auto c=info.spots++;
                    info.spotIndex[c]=i;info.spotDepth[c]=n;info.spotExponent[c]=exponent;
                    for(auto& v:info.spot[c])v=b.half();
                }
                else if(type==5)b.choice(1,{0,2},{3,4},{19,8});
                else require(type==1||type==3||type==4||type==6||type==15||type==16,"JPEG XL channel type");
            }
            if(type==4)info.blackIndex=i;
            info.premultiplied[i]=associated;
            info.extraDepth[i]=n;info.extraExponent[i]=exponent;
            if(!type&&!info.alpha){
                info.alpha=n;info.alphaExponent=exponent;info.associated=associated;info.alphaIndex=i;
            }
        }
        info.xyb=b.get()!=0;
        if(!b.get()){
            useIcc=b.get()!=0;
            unsigned color=b.enumeration();require(color<=1,"Unsupported JPEG XL colour space");
            info.gray=color==1;
            if(!useIcc){
                require(b.enumeration()==1,"JPEG XL white point");
                if(!info.gray)info.primaries=b.enumeration();
                require(info.primaries==1||info.primaries==9||info.primaries==11,"JPEG XL primaries");
                if(b.get()){
                    info.gamma=b.get(24)*1e-7f;require(info.gamma>0&&info.gamma<=1,"JPEG XL gamma");
                }else info.transfer=b.enumeration();
                require(b.enumeration()<=3,"JPEG XL rendering intent");
            }
        }
        if(extra&&!b.get()){
            float peak=b.half(),black=b.half();b.get();float knee=b.half();
            require(peak>0&&black>=0&&black<=peak&&knee>=0,"JPEG XL tone mapping");
        }
        b.extensions();
    }
    if(!b.get()){
        if(info.xyb&&!b.get()){
            info.customMatrix=true;
            for(auto& v:info.matrix)v=b.half();
            for(auto& v:info.bias)v=b.half();
            for(auto& v:info.quant)v=b.half();
        }
        info.customWeights=b.get(3);
        for(unsigned i=0;i<280;i++)if(info.customWeights&(i<15?1:i<70?2:4))info.weights[i]=b.half();
    }
    if(useIcc){icc=profile(b);info.icc=true;}
    b.align();
    if(info.previewW){
        auto saved=info;
        info.width=info.previewW;info.height=info.previewH;info.animated=false;
        auto preview=frame();
        require(preview.last&&!preview.reference&&!preview.level,"JPEG XL preview frame");
        previewFrame=std::make_unique<Frame>(std::move(preview));
        info=saved;area=0;
    }
}
void Reader::finish(){
    // A few bare animations append their frame index outside a container.
    bits.align();
    auto tail=bits.data.subspan(bits.pos/8);
    if(info.animated&&tail.size()>=9&&big(tail)==tail.size()&&big(tail.subspan(4))==0x6a786c69)
        bits.pos=bits.data.size()*8;
    bits.end(false);
}
Frame Reader::frame(){
    Frame f;f.sources=&refs;
    auto& b=bits;f.w=info.width;f.h=info.height;
    for(unsigned i=0;i<info.extras;++i)f.extraShift[i]=info.dimShift[i];
    if(!b.get()){
        auto type=b.get(2);f.reference=type==2;

        f.modular=b.get()!=0;
        auto flags=b.wide();f.patches=(flags&2)!=0;require(!(flags&~u64(179)),"JPEG XL auxiliary frame tools");
        f.useLF=flags&32;f.noise=flags&1;f.splines=flags&16;
        f.skipSmooth=(flags&128)!=0;
        if(!f.useLF&&!info.xyb&&(f.ycbcr=b.get()!=0)){
            unsigned cb=b.get(2),y=b.get(2),cr=b.get(2);
            require(!cb&&!cr&&!f.modular&&!info.alpha,"Unsupported JPEG XL sampling");
            f.subX=y==1||y==2;f.subY=y==1||y==3;
        }
        if(!f.useLF){
            f.scale=1u<<b.get(2);
            for(unsigned c=0;c<info.extras;c++){
                f.extraShift[c]+=b.get(2);
                require(f.extraShift[c]<=3&&(1u<<f.extraShift[c])>=f.scale,"JPEG XL channel scale");
            }
        }
        if(f.modular)f.group=128u<<b.get(2);
        else if(info.xyb){f.xScale=b.get(3);f.bScale=b.get(3);}
        if(!f.reference)f.passes=b.choice(1,2,3,{4,3});
        if(f.passes>1){
            unsigned levels=b.choice(0,1,2,{3,1});
            require(levels<f.passes,"JPEG XL progressive levels");
            for(unsigned i=0;i+1<f.passes;i++)f.shifts[i]=b.get(2);
            unsigned shift[4]{};
            for(unsigned i=0;i<levels;i++)shift[i]=b.get(2);
            for(unsigned i=0;i<levels;i++){
                auto pass=b.choice(0,1,2,{0,3});require(pass<f.passes,"Invalid JPEG XL pass index");
                for(unsigned k=shift[i];k<3;k++)f.band[k]=std::min(f.band[k],pass);
            }
        }
        for(auto& band:f.band)band=std::min(band,f.passes-1);
        if(type==1){
            f.level=1+b.get(2);
            auto skip=1u<<(3*f.level);
            f.w=(f.w+skip-1)/skip;f.h=(f.h+skip-1)/skip;
            f.lowOut=&low[f.level];
        }else if(b.get()){
            auto side=[&]{return b.choice({0,8},{256,11},{2304,14},{18688,30});};
            if(!f.reference){f.x=sign(side());f.y=sign(side());}
            f.w=side();f.h=side();
            require(f.w&&f.h&&f.w<=262144&&f.h<=262144&&u64(f.w)*f.h<=67108864,"JPEG XL frame size");
        }
        if(f.useLF){
            require(f.level<4&&!f.modular,"JPEG XL low frequency dependency");
            f.lowIn=&low[f.level+1];
            f.lowStride=((f.w+63)/64)*8;
        }
        const bool partial=f.x>0||f.y>0||i64(f.x)+f.w<info.width||i64(f.y)+f.h<info.height;
        if(!f.reference&&!f.level){
            auto blend=[&]{
                Blend v;v.mode=b.choice(0,1,2,{3,2});
                require(v.mode<=4,"JPEG XL blend mode");
                bool alpha=v.mode==2||v.mode==3;
                if(alpha&&info.extras>0)require(b.choice(0,1,2,{3,3})==info.alphaIndex,"JPEG XL blend channel");
                if((alpha&&info.extras)||v.mode==4)v.clamp=b.get()!=0;
                if(v.mode||partial)v.source=b.get(2);
                return v;
            };
            f.color=blend();
            for(unsigned c=0;c<info.extras;c++){
                auto v=blend();if(c==info.alphaIndex)f.opacity=v;
                if(c==info.blackIndex)f.black=v;
            }
            if(info.animated){f.duration=b.choice(0,1,{0,8},{0,32});if(info.timecodes)b.get(32);}
            f.last=b.get()!=0;
        }else f.last=false;
        if(!f.last&&!f.level){
            f.slot=b.get(2);
            if(f.reference||((!f.duration||f.slot)&&!partial&&!f.color.mode))f.encoded=b.get()!=0;
            // Converted references go through the normal colour pipeline
            // and are retained by compose(), separate from patch planes.
            if(f.reference&&!f.encoded&&info.xyb)
                require(f.scale==1&&f.w==info.width&&f.h==info.height,
                        "JPEG XL converted reference");
        }
        b.name();
        if(!b.get()){
            f.gab=b.get()!=0;
            if(f.gab)require(!b.get(),"JPEG XL custom smoothing");
            f.epf=b.get(2);
            if(f.epf){
                require((f.modular||!b.get())&&!b.get()&&!b.get(),"JPEG XL custom filtering");
                if(f.modular){f.sigma=b.half();require(f.sigma>0,"JPEG XL modular sigma");}
            }
            b.extensions();
        }
        b.extensions();
    }
    area+=std::max(u64(f.w)*f.h,f.reference||f.level?u64(0):u64(info.width)*info.height);
    const u64 pixels=u64(f.w)*f.h;
    const bool simple=f.modular&&f.last&&!f.reference&&!f.level&&!info.animated&&!info.xyb&&
                      !f.patches&&!f.gab&&!f.epf&&!f.noise&&!f.splines&&!info.icc&&
                      !info.exponent&&info.transfer==13&&info.primaries==1&&!info.gamma;
    require(pixels<=33554432||simple,"JPEG XL large frame tools");
    require(pixels*((info.gray&&!info.xyb?1:3)+info.extras)<=(simple?201326592ull:136314880ull),"JPEG XL channel budget");
    require(area<=67108864,"JPEG XL frame work limit");
    if(!f.reference&&!f.level&&!info.frames){info.modular=f.modular;info.ycbcr=f.ycbcr;}
    if(!f.reference&&!f.level&&(f.duration||f.last))++info.frames;
    f.seed=u64(info.frames)<<32;info.work=area;++info.sections;
    f.outputW=f.w;f.outputH=f.h;
    if(f.scale>1){
        const bool direct=f.modular&&!f.ycbcr&&!f.patches&&!info.extras&&!info.icc&&!info.exponent&&
                          info.depth<=16&&!info.gamma&&info.transfer==13&&info.primaries==1;
        require((info.xyb||direct)&&!f.level&&!f.reference&&!f.noise&&!f.splines,"JPEG XL resampled frame tools");
        f.w=(f.w+f.scale-1)/f.scale;f.h=(f.h+f.scale-1)/f.scale;
    }
    f.gx=(f.w+f.group-1)/f.group;f.gy=(f.h+f.group-1)/f.group;
    f.lx=(f.gx+7)/8;f.ly=(f.gy+7)/8;
    unsigned entries=f.count()*f.passes==1?1:2+f.count()*f.passes+f.lfCount();
    List<unsigned> order;
    if(b.get()){
        Model m(b,8);Stream reader(b,m);
        unsigned n=reader.take(std::min<unsigned>(std::bit_width(entries),7));
        require(n<=entries&&entries<=8192,"JPEG XL directory permutation size");
        List<unsigned> available(entries);std::iota(available.begin(),available.end(),0u);
        unsigned index=0;
        for(unsigned i=0;i<n;++i){
            index=reader.take(std::min<unsigned>(std::bit_width(index),7));
            require(index<available.size(),"Invalid JPEG XL directory index");
            order.push_back(available[index]);available.erase(available.begin()+index);
        }
        order.insert(order.end(),available.begin(),available.end());
        reader.finish();
    }
    b.align();
    List<unsigned> lengths(entries);
    for(auto& n:lengths)n=b.choice({0,10},{1024,14},{17408,22},{4211712,30});
    b.align();
    for(auto n:lengths){
        require(n<=b.data.size()-b.pos/8,"Truncated JPEG XL section");
        f.sections.push_back(b.data.subspan(b.pos/8,n));b.pos+=size_t(n)*8;
    }
    if(!order.empty()){
        auto sections=f.sections;
        for(unsigned i=0;i<entries;i++)f.sections[i]=sections[order[i]];
    }
    require(!f.sections.front().empty(),"Missing JPEG XL global data");
    return f;
}
namespace {
uint8_t normalized(int v,unsigned depth){
    auto max=(1<<depth)-1;
    return uint8_t((u64(std::clamp(v,0,max))*255+max/2)/max);
}
}
void readPatches(Bits& b,Frame& f,const JxlInfo& j){
    Model model(b,10);Stream in(b,model);
    unsigned sets=in.take(0);
    require(sets<=65536,"JPEG XL patch set limit");
    u64 pixels=0;
    while(sets--){
        unsigned id=in.take(1);require(id<4,"JPEG XL reference index");
        const auto& ref=f.sources->at(id).planes;
        require(!ref.empty(),"Missing JPEG XL reference");
        auto sx=in.take(3),sy=in.take(3),w=in.take(2)+1,h=in.take(2)+1;
        require(w&&h&&u64(sx)+w<=ref[0].w&&u64(sy)+h<=ref[0].h,"JPEG XL patch outside source");
        unsigned n=in.take(7)+1;
        require(n&&n<=262144-f.copies.size(),"JPEG XL patch count");
        pixels+=u64(w)*h*n;require(pixels<=16777216+u64(f.w)*f.h*8,"JPEG XL patch work limit");
        i64 x=0,y=0;
        for(unsigned i=0;i<n;i++){
            if(!i){x=in.take(4);y=in.take(4);}
            else{x+=sign(in.take(6));y+=sign(in.take(6));}
            require(x>=0&&y>=0&&x+w<=f.w&&y+h<=f.h,"JPEG XL patch outside frame");
            Patch patch{id,sx,sy,w,h,int(x),int(y)};
            for(unsigned c=0;c<=j.extras;c++){
                auto& op=patch.ops[c];
                unsigned mode=in.take(5);
                require(mode<=7,"Unknown JPEG XL patch operation");
                op.mode=uint8_t(mode);
                if(mode>=4){
                    unsigned a=j.extras>1?in.take(8):0;
                    require(a<j.extras,"JPEG XL patch alpha index");
                    op.channel=uint8_t(a);
                }
                if(mode>=3)op.clamp=in.take(9)!=0;
                if(mode>2)require(j.blackIndex>=j.extras&&!j.spots&&
                                  (j.xyb||(f.modular&&((j.depth==32&&j.exponent==8)||(!j.exponent&&j.depth<=16)))),
                                  "Unsupported JPEG XL patch blend");
            }
            f.copies.push_back(patch);
        }
    }
    in.finish();
}
Image Reader::image(Frame& f,Planes* sensor){
    Bits b{f.sections[0]};
    if(f.patches)readPatches(b,f,info);
    if(f.splines)readStrokes(b,f);
    if(f.noise)for(auto& n:f.noiseLut)n=float(b.get(10))/1024;
    std::array<float,3> dq{1.f/32,1.f/4,1.f/2};
    if(!b.get())for(auto& v:dq){v=b.half();require(v>0,"JPEG XL dequant scale");}
    require(!f.reference||f.modular||info.xyb,"JPEG XL encoded VarDCT reference");
    if(info.blackIndex<info.extras)require(f.modular&&!f.reference&&!info.xyb,"JPEG XL CMYK frame type");
    if(!f.modular)return vardct(f,info,b,dq);
    require(!f.useLF,"JPEG XL modular LF prediction");

    std::unique_ptr<Tree> tree;
    if(b.get())tree=std::make_unique<Tree>(b);
    unsigned colors=info.gray&&!info.xyb?1:3,channels=colors+info.extras;
    Planes p(channels,Plane{f.w,f.h,{}});
    sizeExtras(p,colors,f,info);
    Modular main;
    main.read(b,p,tree.get(),0,f.group);b.end();
    if(f.count()*f.passes>1){
        for(unsigned i=0;i<f.lfCount();++i){
            Bits lf{f.sections[1+i]};main.group(lf,p,tree.get(),f,i,true,info.depth);lf.end();
        }
        require(f.sections[1+f.lfCount()].empty(),"Unexpected JPEG XL HF section");
        // With no cross-group transform or colour conversion, each group
        // can finish its own BGRA rectangle while its planes are still hot.
        // Keep the plane path for the scalar reference and all layered data.
        if(!decode_policy.scalar&&!sensor&&f.passes==1&&!f.band[0]&&!main.decoded&&
           main.transforms.empty()&&!info.gray&&!info.xyb&&!info.animated&&!info.extras&&
           !info.exponent&&info.depth==8&&info.transfer==13&&info.primaries==1&&!info.gamma&&
           icc.empty()&&f.last&&!f.reference&&f.copies.empty()&&f.scale==1&&
           !f.gab&&!f.epf&&!f.noise&&!f.splines){
            Image packed{f.w,f.h,{}};
            packed.pixels.resize(size_t(f.w)*f.h*4);
            heif_parallel_for(0,f.count(),f.count()>=4?4:1,[&](size_t group){
                Bits part{f.sections.at(2+f.lfCount()+group)};
                main.group(part,p,tree.get(),f,unsigned(group),false,8,0,&packed);
                part.end();
            });
            return packed;
        }
        // All groups write disjoint rectangles. Allocate before starting workers.
        for(unsigned c=main.decoded;c<p.size();c++)if(p[c].data.empty())p[c].allocate();
        for(unsigned pass=0;pass<f.passes;++pass)heif_parallel_for(0,f.count(),f.count()>=4?4:1,[&](size_t group){
            unsigned i=unsigned(group);
            Bits part{f.sections.at(2+f.lfCount()+i+pass*f.count())};main.group(part,p,tree.get(),f,i,false,info.depth,pass);part.end();
        });
    }
    main.invert(p,info.depth);
    require(p.size()==channels,"Invalid JPEG XL color channels");
    for(unsigned i=0;i<colors;++i)require(p[i].w==f.w&&p[i].h==f.h&&p[i].data.size()==size_t(f.w)*f.h,"JPEG XL plane length");
    expandExtras(p,colors,f,info);
    if(sensor){*sensor=std::move(p);return {};}
    if(info.xyb){
        unsigned stride=(f.w+7)&~7u;
        require(size_t(stride)*((f.h+7)&~7u)<=33554432,"JPEG XL padded scene size");
        Grid pixels(size_t(stride)*((f.h+7)&~7u));
        for(unsigned y=0;y<f.h;++y)for(unsigned x=0;x<f.w;++x){
            auto i=y*f.w+x;
            pixels[y*stride+x]={p[1].data[i]*dq[0]/128,p[0].data[i]*dq[1]/128,(i64(p[2].data[i])+p[0].data[i])*dq[2]/128};
        }
        return display(pixels,f,info,info.alpha?&p[colors+info.alphaIndex]:nullptr,
                       f.epf?List<float>((stride/8)*((f.h+7)/8),f.sigma):List<float>{},
                       0,1,std::span<const Plane>(p).subspan(colors));
    }
    const bool blended=std::ranges::any_of(f.copies,[&](const Patch& patch){
        if(refs[patch.ref].floating)return true;
        for(unsigned i=0;i<=info.extras;i++)if(patch.ops[i].mode>2)return true;
        return false;
    });
    const bool floatPatches=!f.copies.empty()&&(info.exponent||info.alphaExponent||blended);
    auto patchSample=[&](int v,unsigned c){
        if(c<colors)return unbounded(v,info.depth,info.exponent);
        return unbounded(v,info.extraDepth[c-colors],info.extraExponent[c-colors]);
    };
    if(floatPatches){
        // Accumulate overlapping patches in FP32, without clipping the
        // source or rounding each blend back to its original precision.
        for(unsigned c=0;c<channels;c++)
            for(int& v:p[c].data)v=std::bit_cast<int>(patchSample(v,c));
    }
    for(const auto& patch:f.copies){
        auto& q=refs[patch.ref].planes;
        require(q.size()==p.size(),"JPEG XL reference channels");
        if(floatPatches){
            // Read all sources first. An extra channel may itself be a mask
            // for another operation within this pixel.
            for(unsigned y=0;y<patch.h;++y)for(unsigned x=0;x<patch.w;++x){
                PatchPixel top{},bottom{};
                for(unsigned c=0;c<channels;c++){
                    const auto code=q[c].at(patch.sx+x,patch.sy+y);
                    top[c]=refs[patch.ref].floating?std::bit_cast<float>(code):patchSample(code,c);
                    bottom[c]=std::bit_cast<float>(p[c].at(patch.dx+x,patch.dy+y));
                    require(std::isfinite(top[c])&&std::isfinite(bottom[c]),"JPEG XL patch float");
                }
                blendPatch(patch,info,colors,top,bottom);
                for(unsigned c=0;c<channels;c++)
                    p[c].at(patch.dx+x,patch.dy+y)=std::bit_cast<int>(bottom[c]);
            }
            continue;
        }
        for(unsigned c=0;c<channels;++c){
            auto mode=patch.ops[c<colors?0:1+c-colors].mode;
            if(!mode)continue;
            for(unsigned y=0;y<patch.h;++y)for(unsigned x=0;x<patch.w;++x){
                auto& dst=p[c].at(patch.dx+x,patch.dy+y);
                auto v=q[c].at(patch.sx+x,patch.sy+y);
                i64 sum=mode==1?v:i64(dst)+v;
                require(sum>=-0x3fffffff&&sum<=0x3fffffff,"JPEG XL patch sample range");
                dst=int(sum);
            }
        }
    }
    if(f.reference&&f.encoded){
        // Replace the slot only after every nested source has been read.
        require(!f.gab&&!f.epf&&!f.noise&&!f.splines,"JPEG XL filtered modular reference");
        refs[f.slot]={std::move(p),dq,false,floatPatches};
        return {};
    }
    const bool ink=info.blackIndex<info.extras;
    // Signed modular samples may lie outside the display gamut. Retain the
    // original channels when flattening high-depth RGB layers as well.
    bool deep=!floatPatches&&!info.animated&&!info.gray&&info.extras==1&&info.depth==info.alpha&&
              !info.associated&&!info.alphaExponent&&!info.exponent&&info.depth>8&&info.depth<=16;
    bool saved=deep&&(!channelCanvas[f.color.source].empty()||!channelCanvas[f.opacity.source].empty());
    if(ink||saved||(deep&&!f.last&&!f.reference&&!f.color.mode&&!f.opacity.mode&&
                     !f.gab&&!f.epf&&!f.noise&&!f.splines)){
        f.composited=true;
        require(!f.gab&&!f.epf&&!f.noise&&!f.splines,"JPEG XL layered filters");
        return composeChannels(f,std::move(p));
    }
    if(f.scale>1||f.gab||f.epf||f.noise||f.splines){
        require(!floatPatches&&!info.exponent&&info.depth<=16,"JPEG XL modular filter precision");
        unsigned stride=(f.w+7)&~7u;
        Grid pixels(size_t(stride)*((f.h+7)&~7u));
        for(unsigned y=0;y<f.h;++y)for(unsigned x=0;x<f.w;++x)for(unsigned c=0;c<3;c++)
            pixels[y*stride+x][c]=sample(p[info.gray?0:c].data[y*f.w+x],info.depth,0);
        return display(pixels,f,info,info.alpha?&p[colors+info.alphaIndex]:nullptr,
                       f.epf?List<float>((stride/8)*((f.h+7)/8),f.sigma):List<float>{},0,1);
    }
    if(info.alpha&&colors+info.alphaIndex!=p.size()-1)std::swap(p.back(),p[colors+info.alphaIndex]);
    if(floatPatches||info.transfer!=13||info.primaries!=1||info.gamma||info.exponent||info.alphaExponent||!icc.empty()){
        auto local=info;local.width=f.w;local.height=f.h;
        if(floatPatches){
            local.depth=32;local.exponent=8;
            if(local.alpha){local.alpha=32;local.alphaExponent=8;}
        }
        return colorDisplay(local,p,icc);
    }
    Image im{f.w,f.h,{}};im.pixels.resize(size_t(f.w)*f.h*4);
    if(info.depth==8&&(!info.alpha||(info.alpha==8&&!info.associated))&&!info.spots){
        // The dominant lossless path needs only clamping and interleaving.
        // Work on disjoint rows and retain saturation for out-of-gamut inputs.
        heif_parallel_for(0,f.h,u64(f.w)*f.h>=262144?4:1,[&](size_t y){
            auto at=y*f.w;
            auto dst=im.pixels.data()+at*4;
            auto r=p[0].data.data()+at,g=p[info.gray?0:1].data.data()+at,b=p[info.gray?0:2].data.data()+at;
            const int* alpha=info.alpha?p.back().data.data()+at:nullptr;
            for(unsigned x=0;x<f.w;++x,dst+=4){
                dst[0]=uint8_t(std::clamp(b[x],0,255));dst[1]=uint8_t(std::clamp(g[x],0,255));
                dst[2]=uint8_t(std::clamp(r[x],0,255));dst[3]=alpha?uint8_t(std::clamp(alpha[x],0,255)):255;
            }
        });
        return im;
    }
    for(size_t i=0;i<p[0].data.size();++i){
        uint8_t a=info.alpha?normalized(p.back().data[i],info.alpha):255;
        im.pixels[i*4+3]=a;
        for(unsigned c=0;c<3;++c){
            unsigned v=normalized(p[info.gray?0:2-c].data[i],info.depth);
            if(info.associated&&a)v=std::min(255u,(v*255+a/2)/a);
            im.pixels[i*4+c]=uint8_t(v);
        }
    }
    for(unsigned k=0;k<info.spots;k++){
        auto index=colors+info.spotIndex[k];
        if(info.alpha&&index==p.size()-1)index=colors+info.alphaIndex;
        auto& plane=p[index];
        auto& rgb=info.spot[k];
        for(size_t i=0;i<plane.data.size();i++){
            auto coverage=sample(plane.data[i],info.spotDepth[k],info.spotExponent[k])*rgb[3];
            for(unsigned c=0;c<3;c++){
                auto& v=im.pixels[4*i+2-c];
                v=uint8_t(std::clamp(std::lerp(float(v),rgb[c]*255,coverage)+.5f,0.f,255.f));
            }
        }
    }
    return im;
}
// Ink layers must be blended in the printer space. Converting each layer
// to sRGB first changes both the black separation and antialiased edges.
Image Reader::composeChannels(const Frame& f,Planes p){
    const bool ink=info.blackIndex<info.extras;
    if(ink)require(!info.gray&&!info.exponent&&info.depth==8&&!info.associated&&
            info.extras==(info.alpha?2u:1u)&&(!info.alpha||info.alpha==8),
            "JPEG XL CMYK samples");
    const unsigned w=info.width,h=info.height;
    const int max=(1<<info.depth)-1;
    if(!ink){
        // Modular RGB layers can exceed the nominal code range between an
        // add and a multiply. Keep normalised float planes through all five
        // blend modes, including separate colour and alpha source slots.
        require(p.size()==4&&info.alpha&&info.alpha==info.depth,"JPEG XL deep channels");
        const auto& rgb=channelCanvas[f.color.source];
        const auto& mask=channelCanvas[f.opacity.source];
        Planes dst(4,Plane{w,h,{}});
        for(unsigned c=0;c<4;++c){
            const auto& prior=c==3?mask:rgb;
            if(prior.empty())dst[c].allocate();
            else dst[c]=prior.at(c);
        }
        auto blend=[](Blend op,float x,float y,float a,float b,bool alpha){
            const float weight=op.clamp?std::clamp(a,0.f,1.f):a;
            if(op.mode==1)return x+y;
            if(op.mode==2){
                const float back=b*(1-weight),sum=weight+back;
                if(alpha)return sum;
                return sum>0?(x*weight+y*back)/sum:0.f;
            }
            if(op.mode==3)return alpha?y:y+weight*x;
            if(op.mode==4)return y*(op.clamp?std::clamp(x,0.f,1.f):x);
            return x;
        };
        const float unit=1.f/max;
        heif_parallel_for(0,f.h,u64(f.w)*f.h>=262144?4:1,[&](size_t row){
            const int y=f.y+int(row);
            if(y<0||unsigned(y)>=h)return;
            for(int x=std::max(f.x,0);x<std::min(int(w),f.x+int(f.w));++x){
                const size_t i=size_t(y)*w+x,k=row*f.w+x-f.x;
                const float a=p[3].data[k]*unit,b=std::bit_cast<float>(dst[3].data[i]);
                for(unsigned c=0;c<4;++c){
                    auto& out=dst[c].data[i];
                    const float v=blend(c==3?f.opacity:f.color,p[c].data[k]*unit,
                                        std::bit_cast<float>(out),a,b,c==3);
                    require(std::isfinite(v),"JPEG XL layer range");
                    out=std::bit_cast<int>(v);
                }
            }
        });
        if(!f.last&&(!f.duration||f.slot)){
            if(!f.duration){channelCanvas[f.slot]=std::move(dst);return {};}
            channelCanvas[f.slot]=dst;
        }
        auto local=info;
        local.depth=local.alpha=32;
        local.exponent=local.alphaExponent=8;
        return colorDisplay(local,dst,icc);
    }
    const unsigned colors=4;
    require((f.black.mode==f.color.mode&&f.black.source==f.color.source)&&
            (!info.alpha||(f.opacity.mode==f.color.mode&&f.opacity.source==f.color.source))&&
            (f.color.mode==0||(info.alpha&&f.color.mode==2)),"JPEG XL channel blend");
    if(info.alpha&&info.alphaIndex==0)std::swap(p[3],p[4]);
    if(f.color.mode||f.x||f.y||f.w!=w||f.h!=h){
        auto& bg=channelCanvas[f.color.source];
        Planes dst=bg;
        if(dst.empty()){
            dst.resize(p.size(),Plane{w,h,{}});
            for(auto& channel:dst)channel.allocate();
        }
        for(int y=std::max(f.y,0);y<std::min(int(h),f.y+int(f.h));y++){
            for(int x=std::max(f.x,0);x<std::min(int(w),f.x+int(f.w));x++){
                auto i=size_t(y)*w+x,k=size_t(y-f.y)*f.w+x-f.x;
                i64 a=f.color.mode?std::clamp(p[colors].data[k],0,max):max;
                i64 back=f.color.mode?std::clamp(dst[colors].data[i],0,max)*(max-a):0;
                i64 sum=max*a+back;
                for(unsigned c=0;c<colors;c++){
                    i64 v=p[c].data[k],b=dst[c].data[i];
                    i64 value=v*a*max+b*back;
                    dst[c].data[i]=sum?int((value+(value<0?-sum:sum)/2)/sum):0;
                }
                if(info.alpha)dst[colors].data[i]=f.color.mode?int((sum+max/2)/max):p[colors].data[k];
            }
        }
        p=std::move(dst);
    }
    if(!f.last&&(!f.duration||f.slot)){
        if(!f.duration){channelCanvas[f.slot]=std::move(p);return {};}
        channelCanvas[f.slot]=p;
    }
    auto local=info;
    local.blackIndex=0;local.alphaIndex=1;
    return colorDisplay(local,p,icc);
}
Image Reader::compose(const Frame& f,Image image){
    if(f.composited)return image;
    const auto w=info.width,h=info.height;
    if(f.reference){canvas[f.slot]=std::move(image);return {};}
    if(f.color.mode||f.opacity.mode||f.x||f.y||image.width!=w||image.height!=h){
        Image dst{w,h,{}};dst.pixels.resize(size_t(w)*h*4);
        auto& bg=canvas[f.color.source];auto& mask=canvas[f.opacity.source];
        require((bg.pixels.empty()||(bg.width==w&&bg.height==h))&&
                (mask.pixels.empty()||(mask.width==w&&mask.height==h)),"JPEG XL reference geometry");
        if(!bg.pixels.empty())dst.pixels=bg.pixels;
        if(info.alpha && &mask!=&bg)for(size_t i=3;i<dst.pixels.size();i+=4)
            dst.pixels[i]=mask.pixels.empty()?0:mask.pixels[i];
        for(int y=std::max(0,f.y);y<std::min(int(h),f.y+int(image.height));++y){
            for(int x=std::max(0,f.x);x<std::min(int(w),f.x+int(image.width));++x){
                auto p=dst.pixels.data()+4*(y*w+x);
                auto q=image.pixels.data()+4*((y-f.y)*image.width+x-f.x);
                unsigned a=q[3],back=p[3]*(255-a),sum=a*255+back;
                for(unsigned c=0;c<4;++c){
                    unsigned v=q[c],b=p[c];
                    switch(c==3?f.opacity.mode:f.color.mode){
                    case 1:v+=b;break;
                    case 2:v=c==3?(sum+127)/255:sum?(v*a*255+b*back+sum/2)/sum:0;break;
                    case 3:v=c==3?b:b+(v*a+127)/255;break;
                    case 4:v=(b*v+127)/255;break;
                    }
                    p[c]=uint8_t(std::min(255u,v));
                }
            }
        }
        if(!info.alpha)for(size_t i=3;i<dst.pixels.size();i+=4)dst.pixels[i]=255;
        image=std::move(dst);
    }
    if(!f.last&&(!f.duration||f.slot)){
        if(!f.duration){canvas[f.slot]=std::move(image);return {};}
        canvas[f.slot]=image;
    }
    return image;
}
}
JxlInfo jxl_info(std::span<const uint8_t> b){
    jxl::Reader r(b);
    for(unsigned n=0;n<512;++n){
        auto f=r.frame();
        jxl::require(f.reference||f.level||!f.duration||r.info.animated||f.last,"JPEG XL unexpected intermediate frame");
        if(f.last){r.finish();return r.info;}
    }
    throw std::runtime_error("Too many JPEG XL frames");
}
namespace {
Image oriented(Image src,unsigned o){
    if(o==1)return src;
    Image dst{src.width,src.height,{}};dst.pixels.resize(src.pixels.size());
    if(o>=5)std::swap(dst.width,dst.height);
    for(unsigned y=0;y<src.height;y++)for(unsigned x=0;x<src.width;x++){
        unsigned u=o>=5?y:x,v=o>=5?x:y;
        if(o==2||o==3||o==6||o==7)u=dst.width-1-u;
        if(o==3||o==4||o==7||o==8)v=dst.height-1-v;
        std::copy_n(src.pixels.data()+4*(y*src.width+x),4,dst.pixels.data()+4*(v*dst.width+u));
    }
    return dst;
}
}
Image jxl_thumbnail(std::span<const uint8_t> bytes,unsigned edge,unsigned maxAxis,
                    std::uint64_t pixels,unsigned frames,JxlInfo& info,bool& preview,
                    std::vector<int>& gray,std::uint64_t grayLimit){
    jxl::Reader r(bytes);
    info=r.info;preview=false;
    auto accepts=[&](unsigned w,unsigned h){
        auto a=std::uint64_t(w)*info.height,b=std::uint64_t(h)*info.width;
        return w<=maxAxis&&h<=maxAxis&&std::max(w,h)>=edge&&std::uint64_t(w)*h<=pixels&&
            std::max(a,b)-std::min(a,b)<=std::max(info.width,info.height);
    };
    if(info.blackIndex>=info.extras&&r.previewFrame&&accepts(info.previewW,info.previewH)&&!info.alpha){
        auto& f=*r.previewFrame;
        if(!f.x&&!f.y&&f.outputW==info.previewW&&f.outputH==info.previewH&&!f.patches){
            info.work=std::uint64_t(f.w)*f.h;preview=true;
            return oriented(r.image(f),info.orientation);
        }
    }
    for(unsigned i=0;i<std::min(512u,frames);i++){
        auto f=r.frame();
        // Large, single-channel sRGB pictures can be reduced directly
        // from the integer plane, without another full-size BGRA raster.
        if(!i&&r.area>pixels&&r.area<=grayLimit&&info.width<=maxAxis&&info.height<=maxAxis&&
           info.gray&&!info.xyb&&!info.extras&&!info.icc&&!info.animated&&info.orientation==1&&
           info.transfer==13&&info.depth==8&&!info.exponent&&f.modular&&f.last&&!f.reference&&
           !f.level&&!f.ycbcr&&!f.patches&&!f.gab&&!f.epf&&!f.noise&&!f.splines&&f.scale==1&&
           !f.x&&!f.y&&f.w==info.width&&f.h==info.height){
            r.finish();
            jxl::Planes channels;
            r.image(f,&channels);
            jxl::require(channels.size()==1,"JPEG XL grayscale channels");
            gray=std::move(channels.front().data);
            info.work=r.area;
            return {};
        }
        jxl::require(f.outputW<=maxAxis&&f.outputH<=maxAxis&&r.area<=pixels,"JPEG XL thumbnail work limit");
        if(f.level==1&&!info.alpha&&info.xyb&&accepts(f.w,f.h)){
            f.lowOut=nullptr;info.work=r.area;preview=true;
            return oriented(r.image(f),info.orientation);
        }
        jxl::require(f.level||f.reference||(info.width<=maxAxis&&info.height<=maxAxis),"JPEG XL thumbnail dimensions");
        auto im=r.image(f);
        if(f.level||(f.encoded&&f.reference))continue;
        im=r.compose(f,std::move(im));
        if(!f.reference&&(f.duration||f.last)){
            info.work=r.area;
            return oriented(std::move(im),info.orientation);
        }
    }
    throw std::runtime_error("JPEG XL thumbnail frame limit");
}
struct JxlPlayback::Stream {
    std::vector<uint8_t> input;
    std::unique_ptr<jxl::Reader> reader;
    std::future<Image> pending; // joined before the reader and input are destroyed
    Stream(std::span<const uint8_t> bytes,std::vector<uint8_t>* owned){
        if(owned)input.swap(*owned);
        else input.assign(bytes.begin(),bytes.end());
    }
    Image next(bool rewind){
        if(rewind||!reader){
            reader.reset();
            reader=std::make_unique<jxl::Reader>(input);
        }
        auto& r=*reader;
        for(unsigned i=0;i<512;++i){
            auto f=r.frame();
            auto im=r.image(f);
            if(f.level||(f.reference&&f.encoded))continue;
            im=r.compose(f,std::move(im));
            if(f.reference||(!f.duration&&!f.last))continue;
            if(f.last)r.finish();
            return oriented(std::move(im),r.info.orientation);
        }
        throw std::runtime_error("JPEG XL presentation limit");
    }
};
JxlPlayback::~JxlPlayback()=default;
JxlPlayback::JxlPlayback(JxlPlayback&&) noexcept=default;
JxlPlayback& JxlPlayback::operator=(JxlPlayback&&) noexcept=default;
JxlPlayback::JxlPlayback(std::span<const uint8_t> bytes,bool poster,bool progressive)
    :JxlPlayback(bytes,poster,progressive,nullptr){}
JxlPlayback::JxlPlayback(std::vector<uint8_t>&& bytes,bool poster,bool progressive)
    :JxlPlayback(bytes,poster,progressive,&bytes){}
JxlPlayback::JxlPlayback(std::span<const uint8_t> bytes,bool poster,bool progressive,std::vector<uint8_t>* owned){
    jxl::Reader r(bytes);
    const auto& j=r.info;loops_=j.loops;
    jxl::require(j.tps&&j.den,"Invalid JPEG XL timebase");
    double remainder=0;
    for(unsigned frame=0;;++frame){
        jxl::require(frame<512,"JPEG XL animation work limit");
        auto f=r.frame();
        const bool visible=!f.reference&&!f.level&&(f.duration||f.last);
        if(visible){
            jxl::require(j.animated||f.last,"JPEG XL unexpected intermediate frame");
            const double ms=std::clamp(1000.*f.duration*j.den/j.tps,10.,3600000.)+remainder;
            const auto delay=uint32_t(ms+.5);
            remainder=ms-delay;
            delays_.push_back(delay);
        }
        if(!j.animated||poster||(visible&&f.last&&frame==0)){
            const auto area=std::uint64_t(j.width)*j.height;
            // A preceding LF or patch reference is safe here. Stream::next
            // rebuilds that dependency chain from byte zero for the final pass.
            // Extra channels must all have arrived with the first colour pass.
            const bool completeMask=!j.extras||(!f.band[0]&&!f.band[1]&&!f.band[2]);
            refining_=progressive&&!decode_policy.serial&&!poster&&!j.animated&&visible&&f.last&&
                !f.modular&&f.passes>1&&j.xyb&&completeMask&&!f.noise&&!f.splines&&
                area>=(1u<<18)&&area<=(16u<<20)&&bytes.size()<=(32u<<20);
            f.firstPassOnly=refining_;
            auto im=r.image(f);
            if(!f.level&&!(f.reference&&f.encoded)){
                im=r.compose(f,std::move(im));
                if(visible){
                    frame_=oriented(std::move(im),j.orientation);
                    if(poster){if(f.last)r.finish();done_=true;return;}
                }
            }
        }
        if(f.last)break;
    }
    r.finish();
    jxl::require(!delays_.empty(),"Missing JPEG XL display frame");
    done_=delays_.size()==1&&!refining_;
    if((j.animated&&!frame_.width)||refining_){
        jxl::require(bytes.size()<=(256u<<20),"JPEG XL playback input limit");
        // Only a live stream needs ownership. Leave single-frame input
        // available to the viewer for photo views and its recent cache.
        stream_=std::make_unique<Stream>(bytes,owned);
        if(!refining_)frame_=stream_->next(true);
        if(done_)stream_.reset();
        else prepare();
    }
}
void JxlPlayback::prepare(){
    if(decode_policy.serial||delay_ms()>=1000||(!refining_&&frame_.pixels.size()>(32u<<20)))return;
    bool rewind=current_+1==count();
    if(rewind&&!refining_&&loops_&&plays_+1>=loops_)return;
    auto* state=stream_.get();
    try{
        state->pending=std::async(std::launch::async,[state,rewind,policy=decode_policy]{
            ScopedDecodePolicy scope(policy);
            return state->next(rewind);
        });
    }catch(const std::system_error&){}
}
bool JxlPlayback::advance(){
    if(done_)return false;
    const bool rewind=current_+1==count();
    if(rewind&&!refining_){
        ++plays_;
        if(loops_&&plays_>=loops_){done_=true;return false;}
    }
    try{
        frame_=stream_->pending.valid()?stream_->pending.get():stream_->next(rewind);
        if(refining_){done_=true;refining_=false;stream_.reset();return true;}
        current_=rewind?0:current_+1;
        prepare();
        return true;
    }catch(...){done_=true;throw;}
}
std::vector<uint16_t> jxl_sensor(std::span<const uint8_t> bytes,unsigned w,unsigned h,
                                 unsigned channels,unsigned depth){
    jxl::Reader r(bytes);
    const auto& i=r.info;
    jxl::require(i.width==w&&i.height==h&&uint64_t(w)*h<=16u*1024*1024&&
                 !i.animated&&i.orientation==1&&channels==(i.gray?1u:3u)&&!i.xyb&&!i.extras&&!i.icc&&
                 i.transfer==8&&i.depth==depth&&depth>=8&&depth<=16&&!i.exponent,"DNG linear JPEG XL header");
    auto f=r.frame();
    jxl::require(f.modular&&f.last&&!f.reference&&!f.level&&!f.ycbcr&&!f.patches&&
                 !f.gab&&!f.epf&&!f.noise&&!f.splines&&f.scale==1&&!f.x&&!f.y&&
                 f.w==w&&f.h==h,"DNG linear JPEG XL frame");
    r.finish();
    jxl::Planes planes;
    r.image(f,&planes);
    jxl::require(planes.size()==channels,"DNG linear JPEG XL channels");
    const unsigned limit=1u<<depth;
    std::vector<uint16_t> result(size_t(w)*h*channels);
    for(size_t j=0;j<size_t(w)*h;++j)for(unsigned c=0;c<channels;++c){
        const auto value=unsigned(planes[c].data[j]);
        jxl::require(value<limit,"DNG linear JPEG XL sample");
        result[channels*j+c]=uint16_t(value);
    }
    return result;
}
Image decode_jxl(std::span<const uint8_t> b){
    return JxlPlayback(b,true).release_image();
}
}
