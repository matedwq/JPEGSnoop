#include "heif_playback.hpp"
#include "hevc_previous.hpp"
#include "heif_direct.hpp"
#include "bmff_track.hpp"
#include "hevc_cabac.hpp"
#include "hevc_levels.hpp"
#include "hevc_intra_prediction.hpp"
#include "hevc_substreams.hpp"
#include "decode_policy.hpp"
#include <bit>
#include <future>
namespace cpv {
bool heif_timed(const BmffFile& f){
    return f.heif_brand&&f.sequence_brand&&!f.av1_brand&&
        std::ranges::any_of(f.top,[](const auto& b){return b.type==fourcc('m','o','o','v');});
}
bool heif_timed(std::span<const std::uint8_t> b){
    if(b.size()<12||bmff_track::get(b,4)!=fourcc('f','t','y','p'))return false;
    return heif_timed(parse_bmff(b));
}
namespace {
using namespace bmff_track;
#include "hevc_prediction.inc"
#include "hevc_inter.inc"
// A repeat needs no separate surface. For explicit inter blocks, keep
// only the operations that actually change the decoded reference.
void check_prediction(const HevcPicture& pic,std::vector<InterBlock>& changes,bool movedReference){
    const auto& p=pic.pps;
    const auto& s=pic.sps.core.prefix;
    const auto& sl=pic.slices.front();
    const auto& h=sl.header;
    if(pic.slices.size()!=1||!h.first||h.type>1||!h.output||pic.sps.extension_present||
       p.transquant_bypass||p.tiles||p.wpp||p.extension_present||s.separate_plane||
       !h.merge_candidates||s.min_cb_log2<3||s.ctb_log2>6||s.min_cb_log2>s.ctb_log2)
        throw HeifUnsupported("HEIF predictive tools");
    HevcCabac entropy(B(sl.nal.rbsp).subspan(h.data_rbsp_offset));
    auto init=[&](unsigned v){return init_hevc_cabac(v,h.qp);};
    HevcCabacContext split[]={init(107),init(139),init(126)};
    HevcCabacContext skip[]={init(197),init(185),init(201)};
    InterSyntax inter(entropy,h);
    if(movedReference&&h.temporal_mvp)throw HeifUnsupported("HEIF temporal motion predictor");
    auto merge=init(h.b_context?137:122);
    auto saoMerge=init(153),saoType=init(h.b_context?160:185);
    const unsigned minimum=1u<<s.min_cb_log2,ctb=1u<<s.ctb_log2;
    if(s.width%minimum||s.height%minimum)throw HeifUnsupported("HEIF partial coding unit");
    std::vector<unsigned char> above(s.width/minimum),left(s.height/minimum);
    const unsigned cols=s.width/minimum,rows=s.height/minimum;
    const bool spatial=h.type==1&&h.active0==1&&p.parallel_merge_log2<=s.min_cb_log2;
    std::vector<Motion> field;
    std::vector<unsigned char> ready;
    auto unit=[&](auto&& self,unsigned x,unsigned y,unsigned side,unsigned depth)->void{
        if(x>=s.width||y>=s.height)return;
        unsigned index=unsigned(x&&(left[y/minimum]&127)>depth)+unsigned(y&&(above[x/minimum]&127)>depth);
        if(side>minimum&&(x+side>s.width||y+side>s.height||entropy.regular(split[index]))){
            for(unsigned k=0;k<4;k++)self(self,x+(k%2)*(side/2),y+(k/2)*(side/2),side/2,depth+1);
            return;
        }
        auto a=above[x/minimum],l=left[y/minimum];
        const bool skipped=entropy.regular(skip[(a>>7)+(l>>7)]);
        if(!skipped&&(entropy.regular(inter.pred)||!entropy.regular(inter.part)))
            throw HeifUnsupported("HEIF non-square or intra prediction");
        const bool merged=skipped||entropy.regular(inter.mergeFlag);
        InterBlock block{x,y,side};
        // For one active P reference the left and upper candidates never
        // need temporal scaling. Missing predictors are zero padded.
        const int u=int(x/minimum),v=int(y/minimum),n=int(side/minimum);
        auto at=[&](int col,int row)->const Motion*{
            if(field.empty()||unsigned(col)>=cols||unsigned(row)>=rows)return nullptr;
            auto k=size_t(row)*cols+col;
            return ready[k]?&field[k]:nullptr;
        };
        auto a1=at(u-1,v+n-1),b1=at(u+n-1,v-1),b0=at(u+n,v-1),a0=at(u-1,v+n),b2=at(u-1,v-1);
        if(merged){
            unsigned id=0;
            if(h.merge_candidates>1&&entropy.regular(merge)){
                id=1;
                while(id+1<h.merge_candidates&&entropy.bypass())++id;
            }
            if(!field.empty()){
                Motion list[5]{};
                unsigned count=0;
                auto different=[](auto q,auto r){return q&&(!r||*q!=*r);};
                if(a1)list[count++]=*a1;
                if(different(b1,a1))list[count++]=*b1;
                if(different(b0,b1))list[count++]=*b0;
                if(different(a0,a1))list[count++]=*a0;
                if(count<4&&different(b2,a1)&&different(b2,b1))list[count++]=*b2;
                block.first=list[id];
            }
        }else{
            auto leftMV=a0?a0:a1,topMV=b0?b0:b1?b1:b2;
            Motion first=leftMV?*leftMV:topMV?*topMV:Motion{};
            Motion second=leftMV&&topMV&&*leftMV!=*topMV?*topMV:Motion{};
            inter.motion(block,depth,first,second);
        }
        if(!skipped&&(merged||entropy.regular(inter.root)))block.dc=inter.residual(pic,side);
        const bool moving=block.first!=Motion{}||block.second!=Motion{};
        if(moving&&!spatial&&(side!=s.width||side!=s.height))throw HeifUnsupported("HEIF spatial motion predictor");
        if(spatial){
            if(field.empty()){
                field.resize(size_t(cols)*rows);
                ready.resize(field.size());
            }
            for(int j=v;j<v+n;++j){
                auto start=size_t(j)*cols+u;
                std::fill_n(field.begin()+start,n,block.first);
                std::fill_n(ready.begin()+start,n,1);
            }
        }
        if(moving||block.dc){
            if(s.display_width!=s.width||s.display_height!=s.height||s.chroma>1||
               (s.luma_depth!=8&&s.luma_depth!=10&&s.luma_depth!=12)||
               (!h.deblock_disabled&&(side!=s.width||side!=s.height))||
               std::ranges::any_of(h.weights,[](auto w){return !w.identity();}))
                throw HeifUnsupported("HEIF predictive filter configuration");
            changes.push_back(block);
        }
        auto mark=static_cast<unsigned char>(depth|(skipped?128:0));
        std::fill_n(above.begin()+x/minimum,side/minimum,mark);
        std::fill_n(left.begin()+y/minimum,side/minimum,mark);
    };
    for(unsigned y=0;y<s.height;y+=ctb)for(unsigned x=0;x<s.width;x+=ctb){
        if(h.sao_luma||h.sao_chroma){
            const bool merged=(x&&entropy.regular(saoMerge))||(y&&entropy.regular(saoMerge));
            if(!merged&&((h.sao_luma&&entropy.regular(saoType))||(h.sao_chroma&&entropy.regular(saoType))))
                throw HeifUnsupported("HEIF predictive SAO offsets");
        }
        unit(unit,x,y,ctb,0);
        if(entropy.terminate()!=(y+ctb>=s.height&&x+ctb>=s.width))
            throw HeifUnsupported("HEIF prediction termination");
    }
}
struct Timeline {
    Track track;
    HevcConfig config;
    std::optional<HeifColor> nclx,icc;
    unsigned width{},height{};
    explicit Timeline(B b,bool poster=false)try{
        const MediaData data(b);
        auto movie=data.movie;
        auto mvhd=child(movie,"mvhd");
        require(!mvhd.empty()&&mvhd[0]<=1);
        unsigned scale=get(mvhd,mvhd[0]?20:12);
        require(scale!=0);
        for(unsigned boxes=0;!movie.empty();){
            unsigned n=get(movie,0);
            require(++boxes<=4096&&n>=8&&n<=movie.size());
            auto box=movie.first(n);movie=movie.subspan(n);
            if(get(box,4)!=fourcc('t','r','a','k'))continue;
            auto trak=box.subspan(8),media=child(trak,"mdia"),ref=child(trak,"tref");
            auto kind=get(child(media,"hdlr"),8);
            if((kind!=fourcc('p','i','c','t')&&kind!=fourcc('v','i','d','e'))||
               child(ref,"auxl").data()||child(ref,"thmb").data())continue;
            // Alternative picture tracks are separate presentations. Keep the
            // first primary track, consistently for thumbnails and playback.
            if(!track.samples.empty())continue;
            track=read_track(trak,media,data,scale,true,poster);
            auto desc=child(child(child(media,"minf"),"stbl"),"stsd");
            require(desc.size()>=94&&get(desc,8)==desc.size()-8);
            const auto dims=get(desc,40);width=dims>>16;height=dims&65535;
            auto property=[&](B payload,FourCC type){
                BmffBox p{};p.type=type;p.payload_offset=std::size_t(payload.data()-b.data());
                p.payload_size=payload.size();
                return parse_heif_property(b,p);
            };
            const auto props=desc.subspan(94);
            auto hv=child(props,"hvcC");require(!hv.empty());
            config=std::get<HevcConfig>(property(hv,fourcc('h','v','c','C')));
            // Some bursts store their initial IDR as the primary still.
            // Only a grouped burst with an exact decoder configuration and
            // an explicit missing POC 0 can borrow it. Never scan mdat gaps.
            if(track.predictive&&!track.samples.empty()){
                B group;
                for(const auto& box:parse_bmff(b).meta_children)
                    if(box.type==fourcc('g','r','p','l'))
                        group=child(b.subspan(box.payload_offset,box.payload_size),"brst");
                if(group.size()==16&&get(group,0)==0&&get(group,8)==1){
                    auto tk=child(trak,"tkhd");
                    if(!tk.empty()&&get(group,12)==get(tk,tk[0]?20:12))
                        link_burst(b,hv);
                }
            }
            if(auto col=child(props,"colr");!col.empty()){
                auto c=std::get<HeifColor>(property(col,fourcc('c','o','l','r')));
                if(c.type==fourcc('n','c','l','x'))nclx=c;else icc=c;
            }
        }
        require(!track.samples.empty());
    }catch(const AvifUnsupported&){throw HeifUnsupported("HEIF unsupported sample track");}
    HevcPicture picture(B b,unsigned i,std::uint64_t limit)const{
        const auto sample=track.samples.at(i);
        HeifItem item{};item.id=1;item.located=true;item.type=fourcc('h','v','c','1');
        item.total_size=sample.size();item.extents.push_back({std::size_t(sample.data()-b.data()),sample.size()});
        auto pic=parse_hevc_picture(b,item,config,true);
        const auto& s=pic.sps.core.prefix;
        if(std::uint64_t(s.width)*s.height>limit||s.display_width!=width||s.display_height!=height||
           s.luma_depth!=config.luma_depth||s.chroma!=config.chroma_format)
            throw HeifUnsupported("HEIF sample geometry or format");
        return pic;
    }
    void link_burst(B b,B hv){
        const auto first=picture(b,0,64u*1024*1024);
        const auto& h=first.slices.front().header;
        if(h.type==2)return;
        require(h.type==1&&h.poc&&h.reference_deltas.size()==1&&h.reference_deltas.front()==-int(h.poc));
        auto data=parse_heif_typed(b);
        const auto id=data.graph.items.primary_id;
        const auto* still=data.graph.items.find(id);
        require(still&&still->extents.size()==1&&still->type==fourcc('h','v','c','1'));
        const auto props=select_heif_direct(data,id);
        bool same=false;
        for(const auto& a:data.graph.associations)if(a.item_id==id&&a.property_index){
            const auto& box=data.graph.properties.at(a.property_index-1);
            if(box.type==fourcc('h','v','c','C'))
                same=std::ranges::equal(hv,b.subspan(box.payload_offset,box.payload_size));
        }
        const auto e=still->extents.front();
        require(same&&b.data()+e.offset+e.size<=track.samples.front().data());
        track.samples.insert(track.samples.begin(),b.subspan(e.offset,e.size));
        const auto base=picture(b,0,64u*1024*1024);
        const auto nal=base.slices.front().nal.type;
        require((nal==19||nal==20)&&base.slices.front().header.type==2);
        validate_heif_direct_geometry(props,base.sps.core.prefix);
        for(auto& i:track.order)++i; // reference only, no new display time
    }
    std::vector<unsigned> sources;
    struct Transition {unsigned parent;std::array<HevcWeight,3> weights;std::vector<InterBlock> blocks;bool moved{},reconstruct{};};
    std::vector<Transition> transitions;
    void index_sources(B b){
        struct Ref {int poc;unsigned source;};
        std::vector<Ref> refs;
        unsigned pps=0;
        int last=0;
        std::uint64_t work=0,operations=0;
        for(unsigned i=0;i<track.samples.size();++i){
            auto pic=picture(b,i,64u*1024*1024);
            const auto& sl=pic.slices.front();
            const auto& h=sl.header;
            const auto& s=pic.sps.core.prefix;
            if(!h.output)throw HeifUnsupported("HEIF hidden picture");
            if(sl.nal.type>=16){refs.clear();last=0;}
            const int range=1<<s.poc_bits;
            int delta=int(h.poc)-(last&(range-1));
            if(delta<0&&delta<=-range/2)delta+=range;
            else if(delta>range/2)delta-=range;
            const int poc=last+delta;
            unsigned source=i;
            if(h.type<2){
                if(pic.pps.id!=pps||h.reference_deltas.empty())
                    throw HeifUnsupported("HEIF prediction configuration");
                for(int d:h.reference_deltas){
                    auto r=std::ranges::find(refs,poc+d,&Ref::poc);
                    if(r==refs.end()||(source!=i&&source!=r->source))
                        throw HeifUnsupported("HEIF different prediction sources");
                    source=r->source;
                }

            }else if(i&&sl.nal.type<16)refs.clear();
            transitions.push_back({source,h.weights,{}});
            if(h.type<2){
                auto& change=transitions.back();
                // Retain the compact repeat/DC representation when possible.
                // A later B picture may refer to two identical source frames.
                try{
                    check_prediction(pic,change.blocks,transitions[source].moved);
                }catch(const HeifUnsupported&){
                    if(!PredictivePicture::supported(pic)||transitions[source].parent!=source)throw;
                    change.blocks.clear();
                    change.moved=change.reconstruct=true;
                    source=i;
                }
                operations+=change.blocks.size();
                if(operations>(1u<<20))throw HeifUnsupported("HEIF inter block budget");
                if(!change.blocks.empty()){
                    change.moved=std::ranges::any_of(change.blocks,[](const auto& block){
                        return block.first!=Motion{}||block.second!=Motion{};
                    });
                    source=i;
                }
            }
            if(std::ranges::any_of(h.weights,[](auto w){return !w.identity();}))source=i;
            if(sl.nal.type>=16||(sl.nal.type&1)){
                if(refs.size()>=16)refs.erase(refs.begin());
                refs.push_back({poc,source});
                last=poc;
            }
            sources.push_back(source);
            pps=pic.pps.id;
            // Include replay of the chain in the work bound for random access.
            for(auto j=source;transitions[j].parent!=j;j=transitions[j].parent){
                work+=std::uint64_t(width)*height;
                if(work>(512ull<<20))throw HeifUnsupported("HEIF prediction work");
            }
        }
    }
    // A stream consumes its one pending decode before starting another.
    // The key stays immutable. Reuse a decoded child only if its exact
    // source lies on the requested chain, including after reordering.
    struct Cached {
        unsigned id;
        HevcVisiblePicture planes;
        HevcColorConfig color;
    };
    std::optional<Cached> anchor,previous;
    Image frame(B b,unsigned i,std::uint64_t limit,unsigned workers){
        std::vector<unsigned> chain;
        if(!sources.empty()){
            i=sources.at(i);
            while(transitions[i].parent!=i&&(!previous||previous->id!=i)){
                chain.push_back(i);
                i=transitions[i].parent;
            }
        }
        HevcVisiblePicture image;
        HevcColorConfig color{};
        const HevcVisiblePicture* input=&image;
        const auto area=std::uint64_t(width)*height;
        if(previous&&previous->id==i){
            color=previous->color;
            image=std::move(previous->planes);
            previous.reset();
        }else if(anchor&&anchor->id==i){
            color=anchor->color;
            input=&anchor->planes;
        }else{
            auto pic=picture(b,i,limit);
            if(pic.slices.front().header.type!=2)throw HeifUnsupported("HEIF dependent poster");
            color=resolve_heif_color(pic.sps.vui,nclx?&*nclx:nullptr);
            anchor.reset();
            previous.reset();
            image=reconstruct_hevc_visible(pic);
            if(!sources.empty()&&area<=(32u<<20)){
                anchor.emplace(Cached{i,std::move(image),color});
                input=&anchor->planes;
            }
        }
        // Integer sample prediction commutes with cropping. Stay in native
        // YCbCr and round and clip at every reference boundary, before RGB.
        for(auto it=chain.rbegin();it!=chain.rend();++it){
            const auto& change=transitions[*it];
            if(change.reconstruct){
                image=PredictivePicture(picture(b,*it,limit),*input).decode();
                input=&image;
                continue;
            }
            if(input!=&image){image=*input;input=&image;}
            if(!change.blocks.empty())predict(image,change.blocks);
            for(unsigned c=0;c<3;++c){
                const auto w=transitions[*it].weights[c];
                if(w.identity())continue;
                const int max=(1<<image.bit_depth)-1;
                const int off=w.offset*(1<<(image.bit_depth-8)),round=(1<<w.shift)/2;
                for(auto& v:image.planes[c].samples)
                    v=std::uint16_t(std::clamp(((int(v)*w.scale+round)>>w.shift)+off,0,max));
            }
        }
        auto result=render_heif_srgb(*input,color,b,icc?&*icc:nullptr,workers);
        // Limit extra retained planes to 24 MiB even at 4:4:4. Images
        // outside this budget still replay the complete reference chain.
        if(!sources.empty()&&input==&image&&area<=(4u<<20))
            previous.emplace(Cached{chain.empty()?i:chain.front(),std::move(image),color});
        return result;
    }
};
}
void HevcPrevious::decode(const HevcPicture& pic){
    if(pic.slices.empty())throw HeifUnsupported("Missing HEVC picture");
    const auto& header=pic.slices.front().header;
    if(header.type==2){
        image=reconstruct_hevc_visible(pic);
        field.clear();
    }else{
        if(!PredictivePicture::supported(pic,true) || header.reference_deltas.size()!=1 ||
           header.reference_deltas[0]!=-1 || image.planes[0].samples.empty())
            throw HeifUnsupported("Unsupported HEVC previous picture");
        image=PredictivePicture(pic,image,this).decode();
    }
}
Image decode_heif_prediction(B b,const HeifTyped& graph,std::uint32_t id,unsigned workers){
    const auto anchor=graph.graph.items.primary_id;
    const auto master=select_heif_direct(graph,id),base=select_heif_direct(graph,anchor);
    if(master.config!=base.config||master.config->separate_layers)
        throw HeifUnsupported("HEIF item prediction configuration");
    auto pic=parse_hevc_picture(b,*graph.graph.items.find(id),*master.config,true);
    const auto& h=pic.slices.front().header;
    if(!PredictivePicture::supported(pic)||!h.poc||h.reference_deltas.size()!=1||
       h.reference_deltas.front()!=-int(h.poc))
        throw HeifUnsupported("HEIF item prediction reference");
    validate_heif_direct_geometry(master,pic.sps.core.prefix);
    auto ref=parse_hevc_picture(b,*graph.graph.items.find(anchor),*base.config);
    validate_heif_direct_geometry(base,ref.sps.core.prefix);
    const auto type=ref.slices.front().nal.type;
    if((type!=19&&type!=20)||!hevc_intra_supported(ref))
        throw HeifUnsupported("HEIF item prediction anchor");
    auto planes=PredictivePicture(pic,reconstruct_hevc_visible(ref)).decode();
    return render_heif_srgb(planes,resolve_heif_color(pic.sps.vui,master.nclx),b,master.icc,workers);
}
Image heif_poster(B b,std::uint64_t limit,unsigned workers){
    Timeline t(b,true);
    return t.frame(b,t.track.predictive?0:t.track.order.front(),limit,workers);
}
struct HeifPlayback::Stream {
    std::vector<std::uint8_t> storage;
    Timeline timeline;
    std::future<Image> pending;
    explicit Stream(B b):timeline(b){}
    Image decode(std::size_t i){
        return timeline.frame(storage,timeline.track.order.at(i),64u*1024*1024,4);
    }
};
HeifPlayback::HeifPlayback(B b):HeifPlayback(std::vector<std::uint8_t>(b.begin(),b.end())){}
HeifPlayback::HeifPlayback(std::vector<std::uint8_t>&& b):stream_(std::make_unique<Stream>(b)){
    const auto& t=stream_->timeline.track;
    if(t.order.size()<2)throw HeifUnsupported("HEIF poster only");
    if(t.predictive)stream_->timeline.index_sources(b);
    // Keep the input available for the poster fallback until the first
    // frame succeeds. Swapping the vectors preserves the sample spans.
    current_=stream_->timeline.frame(b,t.order.front(),64u*1024*1024,4);
    stream_->storage.swap(b);
    prepare();
}
void HeifPlayback::prepare(){
    auto* state=stream_.get();
    const auto& t=state->timeline;
    if(decode_policy.serial||current_.pixels.size()>(32u<<20)||delay_ms()>=1000)return;
    auto next=index_+1;
    if(next==t.track.order.size()){
        if(t.track.plays&&plays_+1>=t.track.plays)return;
        next=0;
    }
    auto a=t.track.order[index_],b=t.track.order[next];
    if(!t.sources.empty()?t.sources[a]==t.sources[b]:
       (t.track.samples[a].data()==t.track.samples[b].data()&&t.track.samples[a].size()==t.track.samples[b].size()))return;
    try{
        state->pending=std::async(std::launch::async,[state,next,policy=decode_policy]{
            ScopedDecodePolicy scope(policy);
            return state->decode(next);
        });
    }catch(const std::system_error&){}
}
HeifPlayback::~HeifPlayback()=default;
HeifPlayback::HeifPlayback(HeifPlayback&&) noexcept=default;
std::uint32_t HeifPlayback::delay_ms()const noexcept{return stream_->timeline.track.delays[index_];}
bool HeifPlayback::advance(){
    if(ended_)return false;
    const auto& t=stream_->timeline.track;
    auto next=index_+1;
    if(next==t.order.size()){
        ++plays_;
        if(t.plays&&plays_>=t.plays){ended_=true;return false;}
        next=0;
    }
    const auto& sources=stream_->timeline.sources;
    // Repeated independent samples can share a byte range. Keep each
    // presentation and delay without reconstructing the same picture.
    const auto a=t.samples[t.order[index_]],b=t.samples[t.order[next]];
    const bool same=sources.empty()?(!t.predictive&&a.data()==b.data()&&a.size()==b.size()):
        sources[t.order[next]]==sources[t.order[index_]];
    if(!same)current_=stream_->pending.valid()?stream_->pending.get():stream_->decode(next);
    index_=next;
    prepare();
    return true;
}
}
