// H.265 8.5.3.2. Motion vectors use quarter luma samples. Keep 14-bit
// intermediate precision through the second filter and bi-prediction.
struct Motion { int x{},y{}; bool operator==(const Motion&)const=default; };
struct InterBlock {
    unsigned x,y,side;
    Motion first{},second{};
    int dc{};
    bool bi{};
};
int interpolate(const HevcSamplePlane& p,unsigned x,unsigned y,Motion v,unsigned depth,bool chroma){
    static constexpr int luma[][8]={
        {0,0,0,64,0,0,0,0},{-1,4,-10,58,17,-5,1,0},
        {-1,4,-11,40,40,-11,4,-1},{0,1,-5,17,58,-10,4,-1}};
    static constexpr int uv[][4]={
        {0,64,0,0},{-2,58,10,-2},{-4,54,16,-2},{-6,46,28,-4},
        {-4,36,36,-4},{-4,28,46,-6},{-2,16,54,-4},{-2,10,58,-2}};
    const int bits=chroma?3:2,mask=(1<<bits)-1,taps=chroma?4:8,start=1-taps/2;
    const int sx=int(x)+(v.x>>bits),sy=int(y)+(v.y>>bits);
    auto sample=[&](int i,int j){
        unsigned row=std::clamp(j,0,int(p.height)-1),col=std::clamp(i,0,int(p.width)-1);
        return int(p.samples[size_t(row)*p.width+col]);
    };
    const int dx=v.x&mask,dy=v.y&mask;
    auto horizontal=[&](int j){
        if(!dx)return sample(sx,j)<<(14-depth);
        const int* filter=chroma?uv[dx]:luma[dx];
        int sum=0;
        for(int k=0;k<taps;k++)sum+=filter[k]*sample(sx+start+k,j);
        return sum>>(depth-8);
    };
    if(!dy)return horizontal(sy);
    const int* filter=chroma?uv[dy]:luma[dy];
    int sum=0;
    for(int k=0;k<taps;k++)sum+=filter[k]*horizontal(sy+start+k);
    return sum>>6;
}
void predict(HevcVisiblePicture& image,const std::vector<InterBlock>& blocks){
    const auto depth=image.bit_depth;
    for(unsigned c=0;c<(image.chroma?3u:1u);++c){
        auto& plane=image.planes[c];
        // Read from the unchanged source even when adjacent blocks overlap.
        auto input=plane;
        for(const auto& b:blocks){
            const unsigned div=c?2:1,n=b.side/div,x0=b.x/div,y0=b.y/div;
            if(x0+n>plane.width||y0+n>plane.height)throw HeifUnsupported("HEIF motion bounds");
            const unsigned shift=14-depth+unsigned(b.bi);
            for(unsigned y=y0;y<y0+n;++y)for(unsigned x=x0;x<x0+n;++x){
                int v=interpolate(input,x,y,b.first,depth,c!=0);
                if(b.bi)v+=interpolate(input,x,y,b.second,depth,c!=0);
                int base=std::clamp((v+(1<<(shift-1)))>>shift,0,(1<<depth)-1);
                plane.samples[size_t(y)*plane.width+x]=std::uint16_t(std::clamp(base+(c?0:b.dc),0,(1<<depth)-1));
            }
        }
    }
}
struct InterModels {
    HevcCabacContext pred,part,mergeFlag,dir[5],gt0,gt1,mvp,root,split[3],chroma,one,two,lastX[3],lastY[3];
};
struct InterSyntax : InterModels {
    HevcCabac& bits;
    const HevcIdrSlice& h;
    InterSyntax(HevcCabac& a,const HevcIdrSlice& header):bits(a),h(header){
        auto init=[&](unsigned p,unsigned b){return init_hevc_cabac(h.b_context?b:p,h.qp);};
        pred=init(149,134);part=init(154,154);mergeFlag=init(110,154);
        unsigned directions[]={95,79,63,31,31};
        for(unsigned i=0;i<5;i++)dir[i]=init(directions[i],directions[i]);
        gt0=init(140,169);gt1=init(198,198);mvp=init(168,168);root=init(79,79);
        split[0]=init(124,224);split[1]=init(138,167);split[2]=init(94,122);
        chroma=init(149,149);one=init(196,196);two=init(107,107);
        lastX[0]=lastY[0]=init(110,110);
        lastX[1]=lastY[1]=init(125,125);
        lastX[2]=lastY[2]=init(110,125);
    }
    Motion vector(Motion primary,Motion alternate){
        bool x=bits.regular(gt0),y=bits.regular(gt0);
        bool a=x&&bits.regular(gt1),b=y&&bits.regular(gt1);
        auto read=[&](bool present,bool large){
            if(!present)return 0;
            unsigned value=1;
            if(large){
                unsigned k=1;
                while(bits.bypass())if(++k>15)throw HeifUnsupported("HEIF motion prefix");
                value=1u<<k;
                while(k--)value+=unsigned(bits.bypass())<<k;
            }
            if(value>32767)throw HeifUnsupported("HEIF motion range");
            return bits.bypass()?-int(value):int(value);
        };
        Motion m{read(x,a),read(y,b)};
        const auto p=bits.regular(mvp)?alternate:primary;
        auto wrap=[](int n){return int(std::uint16_t(n+32768))-32768;};
        return {wrap(p.x+m.x),wrap(p.y+m.y)};
    }
    void motion(InterBlock& block,unsigned depth,Motion primary,Motion alternate){
        bool l0=true,l1=false;
        if(!h.type){
            if(bits.regular(dir[std::min(depth,3u)]))l1=true;
            else{l1=bits.regular(dir[4]);l0=!l1;}
        }
        if((l0&&h.active0!=1)||(l1&&h.active1!=1))throw HeifUnsupported("HEIF reference selection");
        if(l0)block.first=vector(primary,alternate);
        if(l1){
            Motion second{};
            if(l0&&h.mvd_l1_zero)(void)bits.regular(mvp);
            else second=vector({},{});
            if(l0){block.bi=true;block.second=second;}
            else block.first=second;
        }
    }
    int residual(const HevcPicture& pic,unsigned side){
        const auto& s=pic.sps.core.prefix;
        unsigned log=std::bit_width(side)-1;
        if(log<3||log>5||log>s.max_tb_log2||log<s.min_tb_log2||pic.pps.cu_qp_delta||
           pic.pps.transform_skip||pic.sps.core.scaling_enabled||
           (s.inter_depth&&log>s.min_tb_log2&&bits.regular(split[5-log])))
            throw HeifUnsupported("HEIF inter transform partition");
        if(s.chroma&&(bits.regular(chroma)||bits.regular(chroma)))
            throw HeifUnsupported("HEIF chroma residual");
        // Root luma CBF is inferred when neither chroma plane is coded.
        if(bits.regular(lastX[log-3])||bits.regular(lastY[log-3]))
            throw HeifUnsupported("HEIF inter AC coefficients");
        int level=1;
        if(bits.regular(one))level=bits.regular(two)?3:2;
        bool negative=bits.bypass();
        if(level==3)level+=int(read_hevc_level_remaining(bits,0));
        if(level>32767)throw HeifUnsupported("HEIF DC range");
        auto qp=hevc_effective_qp(h.qp,s.luma_depth,0,0);
        auto dc=hevc_inverse_quant(negative?-level:level,qp,log,s.luma_depth);
        // The two integer DCT stages reduce to a constant for DC alone.
        const int first=std::clamp((dc*64+64)>>7,-32768,32767);
        return std::clamp((first*64+(1<<(19-s.luma_depth)))>>(20-s.luma_depth),-32768,32767);
    }
};
