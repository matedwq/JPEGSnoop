// Predictive HEIF pictures with one active L0 source. A 4x4 field records
// the actual prediction boundaries, independently of transform boundaries.
struct PredictiveModels {
    HevcIntraContexts ctx;
    HevcTransformContexts transform;
    HevcLastContexts last{};
    HevcSignificanceContexts sig{};
    HevcLevelContexts levels{};
    HevcCabacContext skip[3],part[3],merge,ts[2];
    explicit PredictiveModels(int qp):ctx(init_hevc_intra_contexts(qp)),transform(init_hevc_transform_contexts(qp)){}
};
class PredictivePicture : private PredictiveModels {
    const HevcPicture& pic;
    const HevcVisiblePicture& reference;
    const HevcSpsPrefix& s;
    const HevcPps& p;
    const HevcIdrSlice& h;
    HevcCabac bits;
    InterSyntax inter;
    HevcPrevious* history;
    unsigned ctb;
    struct Cell {
        Motion mv{};
        unsigned char depth{},mode{1},edges{};
        bool available{},intra{},skipped{},luma{};
    };
    std::vector<Cell> cells;
    HevcDeblockMap filter;
    HevcReconstruction result;
    std::vector<HevcFirstCtu> prefixes;

    void initialise(){
        // H.265 9.3.2.2 tables 9-5 through 9-31. cabac_init_flag
        // can select the B probability model for a P picture.
        auto init=[&](unsigned a,unsigned b){return init_hevc_cabac(h.b_context?b:a,h.qp);};
        ctx.sao_type=init(185,160);
        ctx.split={init(107,107),init(139,139),init(126,126)};
        ctx.prev_intra_luma=init(154,183);
        ctx.intra_chroma=init(152,152);
        skip[0]=init(197,197);skip[1]=init(185,185);skip[2]=init(201,201);
        part[0]=init(139,139);part[1]=part[2]=init(154,154);
        merge=init(122,137);
        ts[0]=ts[1]=init(139,139);
        transform.split={init(124,224),init(138,167),init(94,122)};
        transform.luma={init(153,153),init(111,111)};
        transform.chroma={init(149,149),init(107,92),init(167,167),init(154,154),init(154,154)};
        auto fill=[&]<std::size_t N>(std::array<HevcCabacContext,N>& v,
                                    const unsigned (&a)[N],const unsigned (&b)[N]){
            for(std::size_t i=0;i<N;++i)v[i]=init(a[i],b[i]);
        };
        fill(last.x,{125,110,94,110,95,79,125,111,110,78,110,111,111,95,94,108,123,108},
                    {125,110,124,110,95,94,125,111,111,79,125,126,111,111,79,108,123,93});
        last.y=last.x;
        sig.group={init(121,121),init(140,140),init(61,61),init(154,154)};
        fill(sig.coeff,{155,154,139,153,139,123,123,63,153,166,183,140,136,153,154,166,183,140,136,153,154,
                        166,183,140,136,153,154,170,153,123,123,107,121,107,121,167,151,183,140,151,183,140},
                       {170,154,139,153,139,123,123,63,124,166,183,140,136,153,154,166,183,140,136,153,154,
                        166,183,140,136,153,154,170,153,138,138,122,121,122,121,167,151,183,140,151,183,140});
        fill(levels.greater1,{154,196,196,167,154,152,167,182,182,134,149,136,153,121,136,137,169,194,166,167,154,167,137,182},
                             {154,196,167,167,154,152,167,182,182,134,149,136,153,121,136,122,169,208,166,167,154,152,167,182});
        fill(levels.greater2,{107,167,91,122,107,167},{107,167,91,107,107,167});
    }
    Cell& cell(unsigned x,unsigned y){return cells[std::size_t(y/4)*(s.width/4)+x/4];}
    unsigned fixed(unsigned n){
        unsigned value=0;
        while(n--)value=value*2+bits.bypass();
        return value;
    }
    void intraModes(HevcIntraCu& cu,unsigned x,unsigned y,unsigned n){
        cu.nxn=cu.log2_size==s.min_cb_log2&&!bits.regular(inter.part);
        const unsigned size=cu.nxn?n/2:n;
        bool inferred[4]{};
        for(unsigned k=0;k<cu.pu_count();++k)inferred[k]=bits.regular(ctx.prev_intra_luma);
        for(unsigned k=0;k<cu.pu_count();++k){
            const unsigned px=x+(k&1)*size,py=y+(k>>1)*size;
            auto m=hevc_intra_candidates(px?cell(px-1,py).mode:1,py%ctb?cell(px,py-1).mode:1);
            unsigned mode=inferred[k]?m[bits.bypass()?1u+unsigned(bits.bypass()):0u]:hevc_intra_remaining(m,fixed(5));
            cu.luma[k]=mode;
            for(unsigned j=py;j<py+size;j+=4)for(unsigned i=px;i<px+size;i+=4){
                Cell& c=cell(i,j);
                c.intra=true;c.available=true;c.mode=static_cast<unsigned char>(mode);
                c.edges=unsigned(i==px)+2*unsigned(j==py);
            }
        }
        if(s.chroma)cu.chroma_mode=hevc_intra_chroma(cu.luma[0],bits.regular(ctx.intra_chroma)?fixed(2):4);
    }
    struct Rect {unsigned x,y,w,hgt;};
    Motion motion(Rect r,bool merged,bool secondX,bool secondY){
        auto [x,y,w,height]=r;
        auto at=[&](unsigned i,unsigned j)->const Motion*{
            if(i>=s.width||j>=s.height)return nullptr;
            const auto& c=cell(i,j);
            if(!c.available||c.intra)return nullptr;
            if(merged&&((x^i)|(y^j))>>p.parallel_merge_log2==0)return nullptr;
            return &c.mv;
        };
        const auto a1=secondX&&merged?nullptr:at(x-1,y+height-1);
        const auto b1=secondY&&merged?nullptr:at(x+w-1,y-1);
        const auto b0=at(x+w,y-1),a0=at(x-1,y+height),b2=at(x-1,y-1);
        auto temporal=[&]()->Motion{
            if(!history || !h.temporal_mvp || history->field.empty())return {};
            auto candidate=[&](unsigned i,unsigned j){
                return history->field.at(std::size_t(j/16)*((s.width+15)/16)+i/16);
            };
            HevcPrevious::Vector v;
            if(x+w<s.width && y+height<s.height && (y+height)/ctb==y/ctb)
                v=candidate(x+w,y+height);
            if(!v.valid)v=candidate(x+w/2,y+height/2);
            return v.valid?Motion{v.x,v.y}:Motion{};
        };
        if(!merged){
            auto l=a0?a0:a1,t=b0?b0:b1?b1:b2;
            return inter.vector(l?*l:t?*t:temporal(),l&&t&&*l!=*t?*t:l||t?temporal():Motion{});
        }
        unsigned id=0;
        if(h.merge_candidates>1&&bits.regular(merge)){
            id=1;
            while(id+1<h.merge_candidates&&bits.bypass())++id;
        }
        Motion list[5]{};
        unsigned count=0;
        auto different=[](auto a,auto b){return a&&(!b||*a!=*b);};
        if(a1)list[count++]=*a1;
        if(different(b1,a1))list[count++]=*b1;
        if(different(b0,b1))list[count++]=*b0;
        if(different(a0,a1))list[count++]=*a0;
        if(count<4&&different(b2,a1)&&different(b2,b1))list[count++]=*b2;
        return id==count?temporal():list[id];
    }
    void compensate(Rect r,Motion mv){
        auto [x,y,w,height]=r;
        for(unsigned j=y;j<y+height;j+=4)for(unsigned i=x;i<x+w;i+=4){
            auto& c=cell(i,j);
            c.mv=mv;c.available=true;
            c.edges=unsigned(i==x)+2*unsigned(j==y);
        }
        for(unsigned c=0;c<(s.chroma?3u:1u);++c){
            const auto& src=reference.planes[c];
            auto& dst=result.planes[c];
            const unsigned scale=c?2:1,ls=14-s.luma_depth;
            for(unsigned j=y/scale;j<(y+height)/scale;++j){
                const auto pos=std::size_t(j)*dst.width+x/scale;
                if(mv==Motion{}){
                    std::copy_n(src.samples.begin()+pos,w/scale,dst.samples.begin()+pos);
                    continue;
                }
                for(unsigned i=0;i<w/scale;++i){
                    int sample=interpolate(src,x/scale+i,j,mv,s.luma_depth,c!=0);
                    dst.samples[pos+i]=std::uint16_t(std::clamp((sample+(1<<(ls-1)))>>ls,0,(1<<s.luma_depth)-1));
                }
            }
        }
    }
    bool prediction(unsigned x,unsigned y,unsigned n,bool skipped,bool& partitioned){
        Rect whole{x,y,n,n};
        partitioned=!skipped&&!bits.regular(inter.part);
        if(!partitioned){
            bool merged=skipped||bits.regular(inter.mergeFlag);
            compensate(whole,motion(whole,merged,false,false));
            return !skipped&&(merged||bits.regular(inter.root));
        }
        bool horizontal=bits.regular(part[0]);
        bool quarters=false;
        unsigned cut=n/2;
        if(n==(1u<<s.min_cb_log2)){
            if(!horizontal&&n>8)quarters=!bits.regular(part[1]);
        }else if(pic.sps.core.amp&&!bits.regular(part[2]))cut=bits.bypass()?3*n/4:n/4;
        for(unsigned k=0;k<(quarters?4u:2u);++k){
            Rect r=whole;
            if(quarters)r={x+(k%2)*cut,y+(k/2)*cut,cut,cut};
            else if(horizontal){r.y+=k*cut;r.hgt=k?n-cut:cut;}
            else{r.x+=k*cut;r.w=k?n-cut:cut;}
            const bool merged=bits.regular(inter.mergeFlag);
            const bool common=merged&&n==8&&p.parallel_merge_log2>2;
            const bool second=!common&&k==1&&!quarters;
            compensate(r,motion(common?whole:r,merged,second&&!horizontal,second&&horizontal));
        }
        return bits.regular(inter.root);
    }
    void reconstruct(unsigned x,unsigned y,unsigned log,unsigned c,bool intra,unsigned mode,bool coded){
        auto& plane=result.planes[c];
        const unsigned n=1u<<log,depth=s.luma_depth;
        if(x+n>plane.width||y+n>plane.height)throw HeifUnsupported("HEIF residual extent");
        std::vector<int> pixels;
        if(intra){
            auto get=[&](unsigned i,unsigned j){
                if(i>=plane.width||j>=plane.height)return -1;
                if(p.constrained_intra&&!cell(i<<(c!=0),j<<(c!=0)).intra)return -1;
                auto v=plane.samples[std::size_t(j)*plane.width+i];
                return v==65535?-1:int(v);
            };
            std::array<int,64> top{},left{};
            for(unsigned i=0;i<2*n;++i){
                top[i]=get(x+i,y-1);left[i]=get(x-1,y+i);
            }
            const auto refs=hevc_prepare_intra_references(log,depth,c,mode,!c&&pic.sps.core.strong_smoothing,
                false,get(x-1,y-1),std::span(top).first(2*n),std::span(left).first(2*n));
            pixels=hevc_intra_predict(log,depth,c,mode,refs.corner,refs.top,refs.left);
        }
        std::vector<int> residual;
        if(coded){
            const bool bypass=p.transform_skip&&log==2&&bits.regular(ts[c!=0]);
            auto scan=intra?hevc_intra_scan_420(log,mode,c):HevcScan::diagonal;
            auto r=read_hevc_residual(bits,last,sig,levels,log,c,scan,p.sign_hiding);
            int offset=c==1?p.cb_offset+h.cb_delta:c==2?p.cr_offset+h.cr_delta:0;
            int qp=hevc_effective_qp(h.qp,depth,c,offset);
            for(int& value:r.coefficients)if(value)value=hevc_inverse_quant(value,qp,log,depth);
            if(bypass){
                residual=std::move(r.coefficients);
                const auto shift=15-depth-log;
                for(auto& v:residual)v=(v+(1<<(shift-1)))>>shift;
            }else residual=hevc_inverse_transform(r.coefficients,log,depth,intra&&!c&&log==2);
        }
        if(!c)for(unsigned j=0;j<n;j+=4)for(unsigned i=0;i<n;i+=4){
            auto& entry=cell(x+i,y+j);
            entry.edges|=unsigned(i==0)*4+unsigned(j==0)*8;
            entry.luma=coded;
        }
        if(!intra&&!coded)return;
        for(unsigned j=0;j<n;++j)for(unsigned i=0;i<n;++i){
            auto& v=plane.samples[std::size_t(y+j)*plane.width+x+i];
            const int sample=intra?pixels[j*n+i]:int(v);
            v=std::uint16_t(std::clamp(sample+(coded?residual[j*n+i]:0),0,(1<<depth)-1));
        }
    }
    unsigned depthIndex(unsigned x,unsigned y,unsigned depth){
        return unsigned(x&&cell(x-1,y).depth>depth)+unsigned(y&&cell(x,y-1).depth>depth);
    }
    void unit(unsigned x,unsigned y,unsigned log,unsigned depth,bool rootSplit=false){
        const unsigned n=1u<<log;
        if(x>=s.width||y>=s.height)return;
        if(!depth?rootSplit:log>s.min_cb_log2&&
           (x+n>s.width||y+n>s.height||bits.regular(ctx.split[depthIndex(x,y,depth)]))){
            if(log<=s.min_cb_log2)throw HeifUnsupported("HEIF CU split");
            for(unsigned k=0;k<4;++k)unit(x+(k%2)*(n/2),y+(k/2)*(n/2),log-1,depth+1);
            return;
        }
        if(n>s.width-x||n>s.height-y)throw HeifUnsupported("HEIF incomplete CU");
        const unsigned index=unsigned(x&&cell(x-1,y).skipped)+unsigned(y&&cell(x,y-1).skipped);
        const bool skipped=bits.regular(skip[index]);
        const bool intra=!skipped&&bits.regular(inter.pred);
        const unsigned ox=x/ctb*ctb,oy=y/ctb*ctb;
        HevcIntraCu cu{x-ox,y-oy,log,depth};
        bool partitioned=false;
        filter.set_cu_qp(x,y,log,h.qp);
        for(unsigned j=y;j<y+n;j+=4)for(unsigned i=x;i<x+n;i+=4){
            auto& e=cell(i,j);
            e.depth=static_cast<unsigned char>(depth);e.skipped=skipped;
        }
        if(intra)intraModes(cu,x,y,n);
        else if(!prediction(x,y,n,skipped,partitioned)){
            // A skipped CU also borders the previous transform tree. Its
            // neighbour may have luma coefficients along this boundary.
            for(unsigned k=0;k<n;k+=4){
                cell(x,y+k).edges|=4;
                cell(x+k,y).edges|=8;
            }
            return;
        }
        HevcTransformConfig cfg{s.min_tb_log2,s.max_tb_log2,intra?s.intra_depth:s.inter_depth,
            s.chroma,s.luma_depth,false,!intra,partitioned};
        HevcQpDeltaState qp;
        read_hevc_transform_tree(bits,transform,cfg,cu,qp,[&](const HevcTu& t,HevcCabac&){
            auto px=ox+t.x,py=oy+t.y;
            reconstruct(px,py,t.log2_size,0,intra,cell(px,py).mode,t.y_cbf);
            if(t.chroma_log2){
                reconstruct(ox/2+t.chroma_x,oy/2+t.chroma_y,t.chroma_log2,1,intra,cu.chroma_mode,t.cb_cbf);
                reconstruct(ox/2+t.chroma_x,oy/2+t.chroma_y,t.chroma_log2,2,intra,cu.chroma_mode,t.cr_cbf);
            }
            return true;
        });
    }
    void deblock(){
        if(h.deblock_disabled)return;
        // H.265 8.7.2. Both sides use the same reference. Luma residuals
        // affect transform edges and a full-pixel MV jump affects PU edges.
        for(unsigned y=0;y<s.height;y+=4)for(unsigned x=0;x<s.width;x+=4){
            const auto& b=cell(x,y);
            for(bool vertical:{true,false}){
                const unsigned axis=vertical?x:y;
                if(!axis||axis%8)continue;
                unsigned f=vertical?1u:2u;
                if(!(b.edges&(f*5)))continue;
                const auto& a=cell(x-unsigned(vertical),y-unsigned(!vertical));
                bool residual=(b.edges&(f*4))&&(a.luma||b.luma);
                bool motionBoundary=std::abs(a.mv.x-b.mv.x)>=4||std::abs(a.mv.y-b.mv.y)>=4;
                unsigned strength=(a.intra||b.intra)?2u:unsigned(residual||motionBoundary);
                if(strength)filter.set_prediction_edge(x,y,vertical,strength);
            }
        }
        hevc_deblock_planes(result,filter,{false,h.beta_div2,h.tc_div2,p.cb_offset,p.cr_offset});
    }
public:
    static bool supported(const HevcPicture& picture,bool previous=false){
        if(picture.slices.size()!=1)return false;
        const auto& head=picture.slices[0].header;
        const auto& ps=picture.pps;
        const auto& sp=picture.sps.core.prefix;
        return head.type==1&&head.first&&head.output&&head.active0==1&&head.merge_candidates&&head.merge_candidates<=5&&
            !ps.cu_qp_delta&&!ps.tiles&&(!ps.wpp||(previous&&picture.ctb_width>1&&
            head.entry_sizes_ebsp.size()+1==picture.ctb_height))&&!ps.extension_present&&!ps.transquant_bypass&&
            !picture.sps.extension_present&&!picture.sps.core.scaling_enabled&&!picture.sps.core.pcm&&
            sp.min_cb_log2>=3&&sp.ctb_log2>=sp.min_cb_log2&&sp.ctb_log2<=6&&ps.parallel_merge_log2<=sp.min_cb_log2&&
            sp.chroma<=1&&(!sp.chroma||sp.chroma_depth==sp.luma_depth)&&
            (sp.luma_depth==8||sp.luma_depth==10||sp.luma_depth==12)&&
            sp.width==sp.display_width&&sp.height==sp.display_height&&
            !(sp.width%8||sp.height%8)&&std::uint64_t(sp.width)*sp.height<=(32u<<20)&&
            std::ranges::all_of(head.weights,[](auto w){return w.identity();});
    }
    PredictivePicture(const HevcPicture& picture,const HevcVisiblePicture& source,HevcPrevious* previous=nullptr)
        :PredictiveModels(picture.slices.front().header.qp),pic(picture),reference(source),s(pic.sps.core.prefix),p(pic.pps),h(pic.slices.front().header),
         bits(B(pic.slices.front().nal.rbsp).subspan(h.data_rbsp_offset)),inter(bits,h),
         history(previous),
         ctb(1u<<s.ctb_log2),cells(std::size_t(s.width/4)*(s.height/4)),filter(s.width,s.height,s.luma_depth){
        if(!supported(pic,previous!=nullptr)||s.chroma!=source.chroma||s.luma_depth!=source.bit_depth)
            throw HeifUnsupported("HEIF prediction source");
        initialise();
    }
    HevcVisiblePicture decode(){
        result.bit_depth=s.luma_depth;result.chroma=s.chroma;
        for(unsigned i=0;i<(s.chroma?3u:1u);++i){
            auto& dst=result.planes[i];
            const auto& src=reference.planes[i];
            dst.width=s.width>>unsigned(i!=0);dst.height=s.height>>unsigned(i!=0);
            if(src.width!=dst.width||src.height!=dst.height||src.samples.size()!=std::size_t(dst.width)*dst.height)
                throw HeifUnsupported("HEIF reference plane size");
            dst.samples.assign(src.samples.size(),65535);
        }
        prefixes.reserve(std::size_t(pic.ctb_width)*pic.ctb_height);
        auto& nal=pic.slices.front().nal;
        std::vector<HevcSubstream> rows;
        if(p.wpp)rows=map_hevc_substreams(nal,h);
        PredictiveModels sync=*this;
        InterModels motionSync=inter;
        for(unsigned y=0;y<s.height;y+=ctb)for(unsigned x=0;x<s.width;x+=ctb){
            if(p.wpp && !x){
                const auto& row=rows.at(y/ctb);
                bits=HevcCabac(B(nal.rbsp).subspan(row.rbsp_offset,row.rbsp_size));
                static_cast<PredictiveModels&>(*this)=sync;
                static_cast<InterModels&>(inter)=motionSync;
            }
            HevcFirstCtuConfig cfg{s.width-x,s.height-y,s.min_cb_log2,s.ctb_log2,s.chroma,s.luma_depth,
                s.chroma_depth,h.sao_luma,h.sao_chroma};
            auto prefix=read_hevc_ctu_prefix(bits,ctx,cfg,x?&prefixes.back():nullptr,
                y?&prefixes[prefixes.size()-pic.ctb_width]:nullptr,depthIndex(x,y,0));
            prefixes.push_back(prefix);
            unit(x,y,s.ctb_log2,0,prefix.root_split);
            if(bits.terminate()!=(x+ctb>=s.width&&y+ctb>=s.height))throw HeifUnsupported("HEIF predictive termination");
            // Wavefront rows restart the arithmetic reader and inherit
            // probabilities from the second CTU in the preceding row.
            if(p.wpp && x==ctb){sync=*this;motionSync=inter;}
            if(p.wpp && x+ctb>=s.width && y+ctb<s.height &&
               (!bits.terminate() || (bits.bits_read()+7)/8!=rows[y/ctb].rbsp_size))
                throw HeifUnsupported("HEVC prediction row boundary");
        }
        if(history){
            history->field.clear();
            history->field.reserve(std::size_t((s.width+15)/16)*((s.height+15)/16));
            for(unsigned y=0;y<s.height;y+=16)for(unsigned x=0;x<s.width;x+=16){
                const auto& v=cell(x,y);
                history->field.push_back({v.mv.x,v.mv.y,v.available&&!v.intra});
            }
        }
        deblock();
        if(h.sao_luma||h.sao_chroma)hevc_sao_picture(result,s.ctb_log2,h.sao_luma,h.sao_chroma,prefixes);
        return hevc_conformance_crop(std::move(result),pic.sps);
    }
};
