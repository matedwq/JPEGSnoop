#include "hevc_parameter_core.hpp"
#include <algorithm>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
unsigned bound(HevcBits& b,unsigned max){auto x=b.ue();if(x>max)fail("HEVC core field range");return x;}
int signed_bound(HevcBits& b,int lo,int hi){auto x=b.se();if(x<lo||x>hi)fail("HEVC core signed range");return x;}
void skip(HevcBits& b,std::size_t n){while(n){auto k=static_cast<unsigned>(std::min<std::size_t>(n,32));(void)b.read(k);n-=k;}}
std::vector<HevcScalingSyntax> scaling(HevcBits& b){
    std::vector<HevcScalingSyntax> out;
    for(unsigned s=0;s<4;++s)for(unsigned m=0;m<6;m+=s==3?3:1){
        HevcScalingSyntax x;x.size_id=s;x.matrix_id=m;x.explicit_mode=b.flag();
        if(!x.explicit_mode)x.pred_delta=bound(b,s==3?m/3:m);
        else{
            if(s>1)x.dc_minus8=signed_bound(b,-7,247);
            const unsigned count=s==0?16:64;
            for(unsigned i=0;i<count;++i)x.deltas.push_back(signed_bound(b,-128,127));
        }
        out.push_back(std::move(x));
    }
    return out;
}
HevcShortTerm short_term(HevcBits& b,const std::vector<HevcShortTerm>& previous,bool in_slice=false){
    HevcShortTerm x;
    x.predicted=!previous.empty()&&b.flag();
    if(x.predicted){
        const auto index=in_slice?bound(b,unsigned(previous.size()-1)):0u;
        const bool sign=b.flag();const int magnitude=1+static_cast<int>(bound(b,32767));
        x.shift=sign?-magnitude:magnitude;
        const auto& ref=previous[previous.size()-1-index].refs;
        for(std::size_t i=0;i<=ref.size();++i){
            const bool used=b.flag();const bool keep=used||b.flag();
            if(!keep)continue;
            const auto d=std::int64_t(x.shift)+(i<ref.size()?ref[i].delta:0);
            if(d<-32768||d>32767)fail("HEVC predicted POC range");
            if(d)x.refs.push_back({static_cast<int>(d),used});
        }
        if(x.refs.size()>16)fail("HEVC short term reference count");
        std::sort(x.refs.begin(),x.refs.end(),[](const auto& a,const auto& z){
            if((a.delta<0)!=(z.delta<0))return a.delta<0;
            return a.delta<0?a.delta>z.delta:a.delta<z.delta;
        });
    }else{
        auto neg=bound(b,16),pos=bound(b,16-neg);
        int d=0;
        for(unsigned i=0;i<neg;++i){d-=1+static_cast<int>(bound(b,32767));if(d<-32768)fail("HEVC negative POC range");x.refs.push_back({d,b.flag()});}
        d=0;
        for(unsigned i=0;i<pos;++i){d+=1+static_cast<int>(bound(b,32767));if(d>32767)fail("HEVC positive POC range");x.refs.push_back({d,b.flag()});}
    }
    return x;
}
}
std::vector<HevcScalingSyntax> read_hevc_scaling_lists(HevcBits& bits){return scaling(bits);}
HevcShortTerm read_hevc_slice_rps(HevcBits& b,const HevcSpsCore& s){
    return short_term(b,s.short_term,true);
}
HevcVps parse_hevc_vps(const HevcNal& nal){
    HevcVps v;v.prefix=parse_hevc_vps_prefix(nal);
    HevcBits b(nal.rbsp);skip(b,v.prefix.consumed_bits);
    if(v.prefix.layers!=1||b.read(6)!=0||b.ue()!=0)fail("HEVC multilayer VPS unsupported");
    v.timing=b.flag();
    if(v.timing){
        v.units_in_tick=b.read(32);v.time_scale=b.read(32);
        if(!v.units_in_tick||!v.time_scale)fail("HEVC VPS timing zero");
        v.poc_proportional=b.flag();if(v.poc_proportional)v.ticks_minus1=b.ue();
        if(b.ue())fail("HEVC VPS HRD unsupported");
    }
    if(b.flag())fail("HEVC VPS extension unsupported");
    b.trailing_bits();return v;
}
HevcSpsCore parse_hevc_sps_core(const HevcNal& nal){
    HevcSpsCore s;s.prefix=parse_hevc_sps_prefix(nal);
    HevcBits b(nal.rbsp);skip(b,s.prefix.consumed_bits);
    s.scaling_enabled=b.flag();
    if(s.scaling_enabled){s.scaling_present=b.flag();if(s.scaling_present)s.scaling=read_hevc_scaling_lists(b);}
    s.amp=b.flag();s.sao=b.flag();s.pcm=b.flag();
    if(s.pcm){
        s.pcm_luma_depth=b.read(4)+1;s.pcm_chroma_depth=b.read(4)+1;
        s.pcm_min_log2=3+bound(b,2);s.pcm_max_log2=s.pcm_min_log2+bound(b,2);
        if(s.pcm_luma_depth>s.prefix.luma_depth||s.pcm_chroma_depth>s.prefix.chroma_depth||
           s.pcm_min_log2<s.prefix.min_cb_log2||s.pcm_max_log2>5||s.pcm_max_log2>s.prefix.ctb_log2)fail("HEVC PCM geometry/depth");
        s.pcm_filter_disabled=b.flag();
    }
    const auto n=bound(b,64);
    for(unsigned i=0;i<n;++i)s.short_term.push_back(short_term(b,s.short_term));
    s.long_term_present=b.flag();
    if(s.long_term_present){
        const auto n=bound(b,32);
        for(unsigned i=0;i<n;++i)s.long_term.push_back({b.read(s.prefix.poc_bits),b.flag()});
    }
    s.temporal_mvp=b.flag();s.strong_smoothing=b.flag();s.vui_present=b.flag();
    s.consumed_bits=b.position();return s;
}
}
