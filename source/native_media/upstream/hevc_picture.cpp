#include "hevc_picture.hpp"
#include <map>
#include <stdexcept>
#include <utility>
namespace cpv {
namespace {
[[noreturn]] void fail(const char* s){throw std::runtime_error(s);}
template<class M,class V>void add(M& m,unsigned id,V&& v){
    if(!m.emplace(id,std::forward<V>(v)).second)fail("HEVC duplicate parameter set ID");
}
unsigned ts_address(const HevcPps& p,unsigned width,unsigned height,unsigned addr){
    if(addr>=width*height)fail("HEVC picture CTB address");
    const unsigned x=addr%width,y=addr/width;
    unsigned sx=0,sy=0;
    for(auto h:p.rows){
        if(y<sy+h){
            for(auto w:p.columns){
                if(x<sx+w)return sy*width+sx*h+(y-sy)*w+x-sx;
                sx+=w;
            }
            break;
        }
        sy+=h;
    }
    fail("HEVC picture tile address");
}
}
HevcPicture parse_hevc_picture(std::span<const std::uint8_t> bytes,const HeifItem& item,const HevcConfig& config,bool intra_track){
    if(item.type!=fourcc('h','v','c','1')||bytes.size()>256u*1024u*1024u)fail("HEVC picture item unsupported");
    std::map<unsigned,HevcVps> vps;std::map<unsigned,HevcSps> sps;std::map<unsigned,HevcPps> pps;
    std::vector<HevcNal> params;
    std::size_t param_bytes=0;
    for(const auto& a:config.arrays)for(const auto& u:a.units){
        if(u.offset>bytes.size()||u.size>bytes.size()-u.offset||u.size>16u*1024u*1024u-param_bytes||params.size()>=256)
            fail("HEVC picture parameter budget/range");
        param_bytes+=u.size;
        auto n=decode_hevc_nal(bytes.subspan(u.offset,u.size));
        if(n.type!=a.type)fail("HEVC picture config NAL type");
        if(n.type==32||n.type==33||n.type==34)params.push_back(std::move(n));
        else if(n.type!=39&&n.type!=40)fail("HEVC picture config NAL unsupported");
    }
    bool baseOnly=false;
    for(const auto& n:params)if(n.type==32){
        HevcVps v;
        if(config.separate_layers&&!intra_track){
            // The base decoder consumes only the independent layer-zero
            // IDR. No enhancement-layer VPS extension syntax is needed.
            v.prefix=parse_hevc_vps_prefix(n);
            if(v.prefix.layers<2||!v.prefix.base_internal||!v.prefix.base_available||!vps.empty())
                fail("HEVC unavailable base layer");
            v.prefix.layers=1; // project only the selected independent base
            baseOnly=true;
        }else v=parse_hevc_vps(n);
        auto id=v.prefix.id;add(vps,id,std::move(v));
    }
    for(const auto& n:params)if(n.type==33){
        auto s=parse_hevc_sps(n);const auto& p=s.core.prefix;
        auto v=vps.find(p.vps_id);
        if(v==vps.end()||v->second.prefix.sublayers<p.sublayers)fail("HEVC picture missing/incompatible VPS");
        auto id=p.id;add(sps,id,std::move(s));
    }
    for(const auto& n:params)if(n.type==34){
        HevcBits b(n.rbsp);auto id=b.ue(),sid=b.ue();auto s=sps.find(sid);
        if(s==sps.end())fail("HEVC picture missing SPS");
        auto p=parse_hevc_pps(n,s->second.core);add(pps,id,std::move(p));
    }
    if(vps.empty()||sps.empty()||pps.empty())fail("HEVC picture missing parameter sets");
    unsigned repeated=0;
    HevcPicture out;std::size_t retained=0;bool suffix=false,seen_aud=false;
    visit_hevc_sample(bytes,item,config.length_bytes,[&](HevcNal&& n){
        if(baseOnly&&n.layer_id)return;
        if(n.layer_id||n.temporal_id)fail("HEVC picture NAL layer/temporal unsupported");
        if(n.type>=32){
            // Some cameras repeat the complete hvcC triplet at the start
            // of every tile. Never accept replacements or partial updates.
            if(n.type>=32&&n.type<=34){
                if(!out.slices.empty()||n.type!=32+repeated||params.size()!=3||
                   n.type!=params[repeated].type||n.rbsp!=params[repeated].rbsp)
                    fail("HEVC in-band parameter replacement");
                ++repeated;return;
            }
            if(n.type==35){if(seen_aud||!out.slices.empty()||suffix)fail("HEVC picture AUD order");seen_aud=true;}
            else if(n.type==39){if(!out.slices.empty()||suffix)fail("HEVC picture prefix SEI order");}
            else if(n.type==40||n.type==36||n.type==37){if(out.slices.empty())fail("HEVC picture suffix order");suffix=true;}
            else if(n.type!=38)fail("HEVC picture in-band/unknown NAL unsupported");
            return;
        }
        if(repeated&&repeated!=3)fail("HEVC partial in-band configuration");
        if(suffix||(n.type!=19&&n.type!=20&&!(intra_track&&(n.type<=1||n.type==21))))fail("HEVC picture non-IDR or suffix order");
        if(out.slices.size()>=4096||n.rbsp.size()>128u*1024u*1024u-retained)fail("HEVC picture slice budget");
        retained+=n.rbsp.size();
        HevcBits b(n.rbsp);bool first=b.flag();if(n.type>=16)(void)b.flag();auto pid=b.ue();
        if(out.slices.empty()){
            if(!first)fail("HEVC picture missing first slice");
            auto p=pps.find(pid);if(p==pps.end())fail("HEVC picture missing PPS");
            out.pps=p->second;out.sps=sps.at(out.pps.sps_id);out.vps=vps.at(out.sps.core.prefix.vps_id);
            const auto& s=out.sps.core.prefix;
            if(s.separate_plane)fail("HEVC picture separate colour planes unsupported");
            const unsigned block=1u<<s.ctb_log2;
            out.ctb_width=(s.width+block-1)/block;out.ctb_height=(s.height+block-1)/block;
        }else if(first||pid!=out.pps.id||n.type!=out.slices.front().nal.type)fail("HEVC picture repeated first/mixed slice");
        auto h=parse_hevc_idr_slice(n,out.sps.core,out.pps,intra_track);
        const auto start=ts_address(out.pps,out.ctb_width,out.ctb_height,h.address);
        if(!out.slices.empty()){
            auto& prev=out.slices.back();
            if(start<=prev.first_ctb_ts||h.output!=out.slices.front().header.output||
                h.no_output_prior!=out.slices.front().header.no_output_prior)fail("HEVC picture slice order/flags");
            prev.end_ctb_ts=start;
        }
        out.slices.push_back({std::move(n),std::move(h),start,out.ctb_width*out.ctb_height});
    });
    if(out.slices.empty())fail("HEVC picture no IDR slices");
    return out;
}
}
