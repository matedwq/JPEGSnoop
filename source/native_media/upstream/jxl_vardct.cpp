#include "jxl_transform.hpp"
#include "heif_parallel.hpp"
namespace cpv::jxl {
namespace {
unsigned ceilDiv(unsigned a,unsigned b){return (a+b-1)/b;}
struct Contexts {
    unsigned count=15,levels=1;
    List<unsigned> ids{0,1,2,2,3,3,4,5,6,6,6,6,6,7,8,9,9,10,11,12,13,14,14,14,14,14,7,8,9,9,10,11,12,13,14,14,14,14,14};
    std::array<List<int>,3> thresh;
    List<unsigned> quant;
    explicit Contexts(Bits& b){
        if(b.get())return;
        for(auto& t:thresh){
            t.resize(b.get(4));levels*=unsigned(t.size()+1);
            for(auto& v:t)v=sign(b.choice({0,4},{16,8},{272,16},{65808,32}));
        }
        quant.resize(b.get(4));
        for(auto& q:quant)q=b.choice({1,2},{5,3},{13,5},{45,8});
        require(levels*(quant.size()+1)<=1024,"JPEG XL block classes");
        ids=clusters(b,unsigned(39*levels*(quant.size()+1)));
        count=*std::max_element(ids.begin(),ids.end())+1;
    }
    unsigned category(Planes& p,unsigned x,unsigned y,unsigned q)const{
        unsigned value=0;
        for(auto v:quant)value+=q>v;
        for(unsigned c:{0u,2u,1u}){
            value*=unsigned(thresh[c].size()+1);
            for(int limit:thresh[c])value+=p[c<2?1-c:2].at(x>>p[c<2?1-c:2].sx,y>>p[c<2?1-c:2].sy)>limit;
        }
        return value;
    }
};
using Point=std::pair<unsigned,unsigned>;
using Scan=List<Point>;
struct Orders {
    std::array<std::array<Scan,3>,13> all;
    static Scan natural(unsigned w,unsigned h){
        Scan out;
        for(unsigned d=0;d<2*w-1;++d){
            unsigned start=d<w?0:d-w+1;
            for(unsigned i=start;i<=d-start;i++){
                unsigned x=d&1?d-i:i,y=d-x;
                if(y%(w/h)==0&&(x>=w/8||y>=w/8))out.emplace_back(x,y/(w/h));
            }
        }
        return out;
    }
    explicit Orders(Bits& b){
        unsigned mask=b.choice(95,19,0,{0,13});
        std::unique_ptr<Model> model;std::unique_ptr<Stream> perm;
        if(mask){model=std::make_unique<Model>(b,8);perm=std::make_unique<Stream>(b,*model);}
        for(unsigned idx=0;idx<13;++idx){
            auto shape=std::find_if(std::begin(shapes),std::end(shapes),[&](auto x){return x.order==idx;});
            unsigned w=8*std::max(shape->h,shape->w),h=8*std::min(shape->h,shape->w);
            if(!(mask&(1u<<idx)))continue;
            auto raw=natural(w,h);
            for(auto& seq:all[idx]){
                auto available=raw;
                unsigned limit=perm->take(std::min<unsigned>(7u,std::bit_width(w*h)));
                require(limit<=raw.size(),"Invalid JPEG XL order length");
                unsigned prev=0;
                for(unsigned i=0;i<limit;++i){
                    prev=perm->take(std::min<unsigned>(7u,std::bit_width(prev)));
                    require(prev<available.size(),"JPEG XL permutation index");
                    seq.push_back(available[prev]);
                    available.erase(available.begin()+prev);
                }
                seq.insert(seq.end(),available.begin(),available.end());
            }
        }
        if(perm)perm->finish();
    }
    const Scan& get(Shape shape,unsigned c){
        auto& a=all[shape.order][c];
        if(a.empty())a=natural(8*std::max(shape.w,shape.h),8*std::min(shape.w,shape.h));
        return a;
    }
};
struct Block {unsigned type=27,q=0,category=0;float cx{},cb{};};
unsigned freq(unsigned n){return n<15?n:n<31?15+(n-15)/2:23+(n-31)/4;}
unsigned remaining(unsigned count){
    return count==0?0:count==1?31:count<4?62:count<8?93:count<12?123:count<20?152:count<32?180:206;
}
void smooth(Grid& low,unsigned w,unsigned h,Pixel scale){
    Grid src=low;
    for(unsigned y=1;y+1<h;++y)for(unsigned x=1;x+1<w;++x){
        auto i=y*w+x;
        Pixel delta{};float amount=1;
        for(unsigned c=0;c<3;c++){
            float mid=src[i][c],cross=src[i-w][c]+src[i+w][c]+src[i-1][c]+src[i+1][c];
            float diag=src[i-w-1][c]+src[i-w+1][c]+src[i+w-1][c]+src[i+w+1][c];
            delta[c]=.052262735f*mid+.2034514f*cross+.03348292f*diag-mid;
            amount=std::min(amount,3-4*std::abs(delta[c])/scale[c]);
        }
        if(amount>0)for(unsigned c=0;c<3;c++)low[i][c]+=amount*delta[c];
    }
}
void modular(Bits& b,Planes& channels,const Tree* tree,unsigned sid,unsigned depth){
    Modular m;m.read(b,channels,tree,sid);m.invert(channels,depth);
}
}
Image vardct(const Frame& f,const JxlInfo& info,Bits& global,const Pixel& dq){
    const bool subsampled=f.subX||f.subY;
    require(info.xyb||(f.ycbcr&&!f.gab&&!f.epf&&!f.patches&&f.skipSmooth),"JPEG XL non-XYB VarDCT profile");
    const unsigned bw=ceilDiv(f.w,8u<<f.subX)<<f.subX,bh=ceilDiv(f.h,8u<<f.subY)<<f.subY;
    require(u64(bw)*bh<=524288,"JPEG XL padded size");
    const bool single=f.count()*f.passes==1;
    unsigned scale=global.choice({1,11},{2049,11},{4097,12},{8193,16});
    unsigned dc=global.choice(16,{1,5},{1,8},{1,16});
    Contexts ctx(global);
    float factor=84,baseX=0,baseB=1,lfX=0,lfB=1;
    if(!global.get()){
        factor=float(global.choice(84,256,{2,8},{258,16}));
        lfX=baseX=global.half();lfB=baseB=global.half();
        lfX+=(int(global.get(8))-128)/factor;lfB+=(int(global.get(8))-128)/factor;
    }
    std::unique_ptr<Tree> tree;
    if(global.get())tree=std::make_unique<Tree>(global);
    Modular extra;
    Planes alpha;
    if(info.extras){
        alpha.resize(info.extras,Plane{f.w,f.h,{}});
        sizeExtras(alpha,0,f,info);
        extra.read(global,alpha,tree.get(),0,f.group);

    }
    if(!single)global.end();
    Grid low(bw*bh);
    List<Block> blocks(bw*bh);
    List<float> strength(bw*bh);
    Pixel unit=dq;for(auto& v:unit)v=float(512.*v/(double(scale)*dc));
    for(unsigned k=0;k<f.lfCount();k++){
        Bits part{f.sections[single?0:k+1]};auto& b=single?global:part;
        unsigned ox=k%f.lx*256,oy=k/f.lx*256,w=std::min(bw-ox,256u),h=std::min(bh-oy,256u);
        unsigned divisor=f.useLF?1:1u<<b.get(2);
        Plane chroma{w>>f.subX,h>>f.subY,{},f.subX,f.subY};
        Planes raw{{w,h,{}},chroma,chroma};
        if(!f.useLF)modular(b,raw,tree.get(),1+k,info.depth);
        else require(ctx.levels==1&&f.lowIn&&!f.lowIn->empty(),"JPEG XL missing LF");
        if(info.extras)extra.group(b,alpha,tree.get(),f,k,true,info.alpha);
        unsigned n=1+b.get(std::bit_width(w*h-1));
        require(n<=w*h,"JPEG XL transform grid");
        Plane corr{ceilDiv(w,8),ceilDiv(h,8),{}};
        Planes meta{corr,corr,{n,2,{}},{w,h,{}}};
        modular(b,meta,tree.get(),1+2*f.lfCount()+k,info.depth);
        if(!single)b.end();
        unsigned cursor=0;
        for(unsigned y=0;y<h;y++)for(unsigned x=0;x<w;x++){
            unsigned i=(oy+y)*bw+x+ox;
            auto& l=low[i];
            if(f.useLF)l=f.lowIn->at((oy+y)*f.lowStride+ox+x);
            else for(unsigned c=0;c<3;c++)l[c]=float(raw[c<2?1-c:2].at(c==1?x:x>>f.subX,c==1?y:y>>f.subY))*unit[c]/divisor;
            if(!f.useLF&&!subsampled){l[0]+=lfX*l[1];l[2]+=lfB*l[1];}
            if(blocks[i].q)continue;
            unsigned kind=unsigned(meta[2].at(cursor,0)),q=unsigned(meta[2].at(cursor,1))+1;
            require(kind<27&&q&&q<=65536,"Invalid JPEG XL transform type or multiplier");++cursor;
            require(!f.ycbcr||kind==0,"JPEG XL non-DCT8 YCbCr block");
            auto shape=shapes[kind];
            require(x+shape.w<=w&&y+shape.h<=h&&x%32+shape.w<=32&&y%32+shape.h<=32,"JPEG XL block outside group");
            for(unsigned dy=0;dy<shape.h;++dy)for(unsigned dx=0;dx<shape.w;++dx){
                unsigned p=i+dy*bw+dx;require(!blocks[p].q,"JPEG XL overlapping blocks");
                blocks[p].q=q;
                int sharp=meta[3].at(x+dx,y+dy);require(sharp>=0&&sharp<=7,"Invalid JPEG XL sharpness");
                strength[p]=.46f*65536/scale/q*sharp/7;
            }
            blocks[i]={kind,q,ctx.category(raw,x,y,q),baseX+meta[0].at(x/8,y/8)/factor,baseB+meta[1].at(x/8,y/8)/factor};
        }
        require(cursor==n,"JPEG XL excess transforms");
    }
    if(!f.useLF&&!f.skipSmooth)smooth(low,bw,bh,unit);
    Bits hf{f.sections[single?0:1+f.lfCount()]};auto& hfb=single?global:hf;
    std::array<std::array<List<float>,3>,27> weights;
    if(!hfb.get()){
        for(unsigned k=0;k<17;k++){
            unsigned mode=hfb.get(3);
            if(!mode)continue;
            if(mode==6){
                // A radial DCT matrix can be shared by transposed transforms.
                constexpr unsigned table[]{0,1,2,3,4,5,6,6,7,7,8,8,9,9,10,10,10,10,11,12,12,13,14,14,15,16,16};
                unsigned steps=hfb.get(4);
                for(unsigned c=0;c<3;c++){
                    double bands[16]{};
                    bands[0]=hfb.half()*64.;
                    require(bands[0]>0,"JPEG XL quant base");
                    for(unsigned i=1;i<=steps;i++){
                        double delta=hfb.half();
                        bands[i]=bands[i-1]*(delta<0?1/(1-delta):1+delta);
                        require(bands[i]>=1.e-6&&bands[i]<=1.e8,"JPEG XL quantization range");
                    }
                    for(unsigned t=0;t<27;t++)if(table[t]==k&&std::any_of(blocks.begin(),blocks.end(),
                            [t](const auto& block){return block.type==t;})){
                        auto& plane=weights[t][c];
                        unsigned w=8*shapes[t].w,h=8*shapes[t].h;
                        plane.resize(w*h);
                        if(!steps){std::fill(plane.begin(),plane.end(),float(1/bands[0]));continue;}
                        for(unsigned y=0;y<h;y++)for(unsigned x=0;x<w;x++){
                            double f=steps*std::hypot(double(x)/(w-1),double(y)/(h-1))/1.41421456;
                            unsigned i=std::min(steps-1,unsigned(f));
                            plane[y*w+x]=float(1/(bands[i]*std::pow(bands[i+1]/bands[i],f-i)));
                        }
                    }
                }
                continue;
            }
            require(mode==7&&k==0,"JPEG XL custom quant matrices");
            float denominator=hfb.half();
            require(denominator>0,"JPEG XL quant denominator");
            Planes raw(3,Plane{8,8,{}});
            modular(hfb,raw,tree.get(),1+3*f.lfCount(),info.depth);
            for(unsigned c=0;c<3;c++){
                auto& w=weights[0][c];w.resize(64);
                for(unsigned i=0;i<64;i++){
                    int v=raw.at(c).at(i/8,i%8);
                    require(v>0,"JPEG XL quant matrix range");
                    w[i]=denominator*v;
                }
            }
        }
    }
    unsigned presets=1+hfb.get(std::bit_width(f.count()-1));
    require(presets<=f.count()&&ctx.count*presets<=2048,"JPEG XL HF context limit");
    List<Orders> scans;
    List<Model> models;
    require(ctx.count*presets*f.passes<=4096,"JPEG XL progressive context budget");
    for(unsigned i=0;i<f.passes;i++){
        scans.emplace_back(hfb);
        models.emplace_back(hfb,495*ctx.count*presets);
    }
    if(!single)hfb.end();
    // Full-chroma YCbCr has independent DCT8 blocks and no image-wide
    // filters. Convert in the group that owns the samples, while the
    // coefficients are hot. Subsampled chroma still needs neighbouring blocks.
    const bool direct=f.ycbcr&&!subsampled&&!decode_policy.scalar;
    Image raster{f.w,f.h,{}};
    if(direct)raster.pixels.resize(size_t(f.w)*f.h*4);
    Grid grid(direct?0:size_t(bw)*bh*64);
    auto ycc=[](uint8_t* p,float l,float cb,float cr){
        auto byte=[](float v){return uint8_t(std::clamp(v*255+128.5f,0.f,255.f));};
        p[0]=byte(l+1.772f*cb);p[1]=byte(l-.3441363f*cb-.7141363f*cr);p[2]=byte(l+1.402f*cr);p[3]=255;
    };
    // Materialize lazy scan and quant tables before workers start.
    // Blocks and extra channel groups write disjoint rectangles.
    // Allocate every lazy destination before starting the workers.
    for(unsigned c=extra.decoded;c<alpha.size();c++)if(alpha[c].data.empty())alpha[c].allocate();
    const unsigned passes=f.firstPassOnly?1:f.passes;
    std::array<bool,27> seen{};
    for(const auto& block:blocks)if(block.type<27&&!seen[block.type]){
        seen[block.type]=true;
        auto shape=shapes[block.type];
        unsigned w=shape.w*8,h=shape.h*8;
        for(unsigned c=0;c<3;c++){
            for(auto& scan:scans)scan.get(shape,c);
            auto& weight=weights[block.type][c];
            if(weight.empty()){
                weight.resize(w*h);
                for(unsigned j=0;j<w*h;j++)weight[j]=quantWeight(block.type,c,j%w,j/w);
            }
        }
    }
    const Pixel gain=f.ycbcr?Pixel{1,1,1}:Pixel{std::pow(.8f,float(f.xScale)-2),1,std::pow(.8f,float(f.bScale)-2)};
    heif_parallel_for(0,f.count(),f.count()>=4?4:1,[&](size_t group){
        unsigned g=unsigned(group);
        std::array<List<float>,3> coeff;
        std::array<Bits,11> parts{};
        List<Stream> inputs;inputs.reserve(passes);
        unsigned offsets[11]{},counts[11][3][32]{};
        for(unsigned pass=0;pass<passes;++pass){
            auto& b=parts[pass];
            b=single?global:Bits{f.sections.at(2+f.lfCount()+g+pass*f.count())};
            unsigned id=b.get(std::bit_width(presets-1));require(id<presets,"JPEG XL HF preset");
            offsets[pass]=id*495*ctx.count;
            inputs.emplace_back(b,models[pass]);
        }
        unsigned ox=g%f.gx*32,oy=g/f.gx*32;
        for(unsigned y=0;y<32&&oy+y<bh;y++)for(unsigned x=0;x<32&&ox+x<bw;x++){
            unsigned i=(oy+y)*bw+ox+x;
            auto block=blocks[i];if(block.type==27)continue;
            auto shape=shapes[block.type];
            unsigned w=8*shape.w,h=8*shape.h,num=shape.w*shape.h;
            bool flip=shape.order!=1&&h>=w;
            bool active[3]{};
            bool all=!(x&f.subX)&&!(y&f.subY);
            for(unsigned p=0;p<3;p++){
                unsigned c=p<2?1-p:2;
                if(c!=1&&!all)continue;
                unsigned col=c==1?x:x>>f.subX;
                unsigned cls=ctx.ids.at((13*p+shape.order)*ctx.levels*(ctx.quant.size()+1)+block.category);
                auto& a=coeff[c];
                // For direct 8x8 DC blocks we emit a constant colour. Defer
                // clearing the coefficient plane until a pass actually has AC.
                const bool lazy=direct&&!block.type&&!decode_policy.scalar;
                if(!lazy)a.assign(64*num,0);
                bool haveAC=false;
                for(unsigned pass=0;pass<passes;++pass){
                    auto& prior=counts[pass];
                    auto& in=inputs[pass];auto offset=offsets[pass];
                    auto& orders=scans[pass];
                    unsigned prediction=col?(y?(prior[c][col-1]+prior[c][col]+1)/2:prior[c][col-1]):(y?prior[c][col]:32);
                    const bool plain=!decode_policy.scalar&&!in.model.prefix&&!in.model.minimum;
                    auto read=[&](unsigned context){return plain?in.plain(context):in.take(context);};
                    unsigned nz=read(offset+cls+ctx.count*(prediction<8?prediction:4+prediction/2));
                    require(nz<=63*num,"JPEG XL coefficient count");
                    std::fill_n(prior[c]+col,shape.w,ceilDiv(nz,num));
                    if(!nz)continue;
                    if(!haveAC&&lazy)a.assign(64,0);
                    haveAC=true;
                    unsigned prev=nz<=4*num,j=0;
                    for(auto [u,v]:orders.get(shape,c)){
                        unsigned bin=2*(remaining((nz-1)/num)+freq(j++/num))+prev;
                        require(bin<458,"JPEG XL AC context");
                        int sym=sign(read(offset+37*ctx.count+458*cls+bin));
                        prev=unsigned(sym!=0);if(!sym)continue;
                        unsigned at=flip?u*w+v:v*w+u;
                        require(at<a.size()&&sym>=-16777216&&sym<=16777216,"JPEG XL coefficient range");
                        a[at]+=float(sym)*float(1u<<f.shifts[pass]);
                        if(!--nz)break;
                    }
                    require(!nz,"Missing JPEG XL AC values");
                }
                if(!haveAC)continue;
                active[c]=true;
                auto& weight=weights[block.type][c];
                float mul=65536.f/(float(scale)*block.q)*gain[c];
                const auto& bias=info.quant;
                for(unsigned j=0;j<w*h;++j){
                    float val=a[j];if(!val)continue;
                    val=std::abs(val)==1?val*bias[c]:val-bias[3]/val;
                    a[j]=val*mul*weight[j];
                }
            }
            if(!subsampled&&active[1]){
                if(direct&&!block.type&&!decode_policy.scalar){
                    if(!active[0])coeff[0].assign(64,0);
                    if(!active[2])coeff[2].assign(64,0);
                }
                for(unsigned j=0;j<w*h;j++){
                    coeff[0][j]+=block.cx*coeff[1][j];
                    coeff[2][j]+=block.cb*coeff[1][j];
                }
                active[0]|=block.cx!=0;active[2]|=block.cb!=0;
            }
            if(direct&&!block.type&&!active[0]&&!active[1]&&!active[2]){
                const unsigned left=(ox+x)*8,top=(oy+y)*8;
                const unsigned width=std::min(8u,f.w-left),height=std::min(8u,f.h-top);
                uint8_t row[32];
                ycc(row,low[i][1],low[i][0],low[i][2]);
                for(unsigned k=1;k<8;++k)std::memcpy(row+4*k,row,4);
                for(unsigned dy=0;dy<height;++dy)
                    std::memcpy(raster.pixels.data()+4*(size_t(top+dy)*f.w+left),row,4*width);
                continue;
            }
            for(unsigned c=0;c<3;c++)if(all||c==1){
                if(!active[c]&&!block.type&&!decode_policy.scalar)
                    coeff[c].assign(64,low[i][c]);
                else inverse(coeff[c],block.type,c,low,bw,i);
            }
            if(direct){
                const unsigned left=(ox+x)*8,top=(oy+y)*8;
                const unsigned width=std::min(8u,f.w-left),height=std::min(8u,f.h-top);
                for(unsigned dy=0;dy<height;dy++){
                    auto* dst=raster.pixels.data()+4*(size_t(top+dy)*f.w+left);
                    for(unsigned dx=0;dx<width;dx++){
                        unsigned at=dy*8+dx;
                        ycc(dst+4*dx,coeff[1][at],coeff[0][at],coeff[2][at]);
                    }
                }
                continue;
            }
            for(unsigned dy=0;dy<h;dy++)for(unsigned dx=0;dx<w;dx++){
                auto& dst=grid[((oy+y)*8+dy)*bw*8+(ox+x)*8+dx];
                dst[1]=coeff[1][dy*w+dx];
                if(all){
                    auto& pair=grid[(((oy+y)>>f.subY)*8+dy)*bw*8+((ox+x)>>f.subX)*8+dx];
                    pair[0]=coeff[0][dy*w+dx];pair[2]=coeff[2][dy*w+dx];
                }
            }
        }
        for(unsigned pass=0;pass<passes;pass++){
            inputs[pass].finish();
            if(info.extras)extra.group(parts[pass],alpha,tree.get(),f,g,false,info.alpha,pass);
            parts[pass].end();
        }
    });
    if(direct)return raster;
    if(f.ycbcr){
        Image out{f.w,f.h,{}};out.pixels.resize(size_t(f.w)*f.h*4);
        int cw=int(ceilDiv(f.w,1u<<f.subX)),ch=int(ceilDiv(f.h,1u<<f.subY));
        auto lookup=[&](unsigned c,int x,int y){
            int u=x>>f.subX,v=y>>f.subY;
            int adjX=std::clamp(u+(x%2?1:-1),0,cw-1),adjY=std::clamp(v+(y%2?1:-1),0,ch-1);
            auto row=[&](int line){
                float a=grid[line*bw*8+u][c];
                return f.subX?.75f*a+.25f*grid[line*bw*8+adjX][c]:a;
            };
            return f.subY?.75f*row(v)+.25f*row(adjY):row(v);
        };
        heif_parallel_for(0,f.h,out.pixels.size()>=1048576?4:1,[&](size_t row){
            const auto y=unsigned(row);
            for(unsigned x=0;x<f.w;x++)ycc(out.pixels.data()+4*(row*f.w+x),
                grid[row*bw*8+x][1],lookup(0,x,y),lookup(2,x,y));
        });
        return out;
    }
    if(info.extras){extra.invert(alpha,info.alpha);expandExtras(alpha,0,f,info);}
    return display(grid,f,info,info.alpha?&alpha.at(info.alphaIndex):nullptr,strength,baseX,baseB,alpha);
}
}
