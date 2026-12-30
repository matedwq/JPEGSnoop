#include "heif_grid.hpp"
#include "heif_parallel.hpp"
#include "heif_icc.hpp"
#include "hevc_substreams.hpp"
#include <algorithm>
#include <set>
#include <utility>
namespace cpv {
namespace {
constexpr std::uint64_t budget=256ULL*1024*1024;
constexpr auto dimg=fourcc('d','i','m','g'),auxl=fourcc('a','u','x','l'),prem=fourcc('p','r','e','m');
[[noreturn]] void bad(const char* s){throw std::runtime_error(s);}
[[noreturn]] void defer(const char* s){throw HeifUnsupported(s);}
bool has(const HeifReference& r,std::uint32_t id){return std::find(r.to.begin(),r.to.end(),id)!=r.to.end();}
HeifGrid read_grid(std::span<const std::uint8_t> bytes,const HeifItem& item,bool overview){
    if(item.total_size!=8&&item.total_size!=12)bad("HEIF grid item payload size");
    std::vector<std::uint8_t> payload;payload.reserve(item.total_size);
    for(const auto& e:item.extents){
        if(e.offset>bytes.size()||e.size>bytes.size()-e.offset||e.size>item.total_size-payload.size())
            bad("HEIF grid extent bounds");
        auto part=bytes.subspan(e.offset,e.size);payload.insert(payload.end(),part.begin(),part.end());
    }
    if(payload.size()!=item.total_size)bad("HEIF grid extent total");
    return parse_heif_grid(payload,overview);
}
bool same_color(const HevcColorConfig& a,const HevcColorConfig& b){
    return a.matrix==b.matrix&&a.location==b.location&&a.primaries==b.primaries&&
           a.transfer==b.transfer&&a.full_range==b.full_range;
}
bool same_nclx(const HeifColor& a,const HeifColor& b){
    return a.type==b.type&&a.matrix==b.matrix&&a.primaries==b.primaries&&
           a.transfer==b.transfer&&a.full_range==b.full_range;
}
void check_pixi(const HeifPixelInfo* pix,unsigned depth,unsigned chroma){
    if(!pix)return;
    if(pix->depths.size()!=(chroma?3u:1u)||
       !std::all_of(pix->depths.begin(),pix->depths.end(),[&](auto v){return v==depth;}))
        bad("HEIF grid pixi format mismatch");
}
}
HeifGridPlan select_heif_grid(std::span<const std::uint8_t> bytes,const HeifTyped& h,std::uint32_t id,bool overview){
    auto p=select_heif_image_properties(h,id,true);
    const auto& root=*h.graph.items.find(id);
    if(root.type!=fourcc('g','r','i','d'))bad("HEIF grid type");
    auto g=read_grid(bytes,root,overview);
    if(overview){
        auto transforms=p;
        auto box=take_heif_window(g.width,g.height,transforms);
        if((box.x|box.y|box.width|box.height)&1)defer("HEIF unaligned overview aperture");
    }
    if(p.spatial->width!=g.width||p.spatial->height!=g.height)bad("HEIF grid ispe mismatch");
    const HeifReference* relation=nullptr;
    for(const auto& r:h.graph.references){
        const bool target=has(r,id);
        if(r.type==dimg&&r.from==id){
            if(relation)bad("HEIF duplicate grid dimg");relation=&r;
        }
        if(r.type==dimg&&target)bad("HEIF primary grid incoming dimg/cycle");
        if((r.type==auxl||r.type==prem)&&(r.from==id||target))defer("HEIF grid alpha/prem dependency pending");
    }
    if(!relation||relation->to.size()!=std::size_t(g.rows)*g.columns)bad("HEIF grid dimg count");
    // All selected dependencies checked before decoding any tile. Flat
    // traversal makes recursion impossible. Repeated tile IDs are allowed.
    std::set<std::uint32_t> checked;
    const bool inherited=!p.icc;
    unsigned profiles=0;
    std::size_t checked_bytes=0;
    unsigned tw=0,th=0;
    for(auto tile:relation->to){
        if(tile==id)bad("HEIF grid self reference");
        if(!checked.insert(tile).second)continue;
        const auto* item=h.graph.items.find(tile);
        if(!item||!item->located)bad("HEIF grid tile location");
        if(item->type!=fourcc('h','v','c','1'))defer("HEIF nested/non-hvc1 grid tile pending");
        auto t=select_heif_image_properties(h,tile,false);
        if(!t.transforms.empty())defer("HEIF tile-local transforms pending");
        if(!tw){tw=t.spatial->width;th=t.spatial->height;}
        if(t.spatial->width!=tw||t.spatial->height!=th)bad("HEIF grid tile geometry");
        if(t.icc){
            ++profiles;
            if(!p.icc)p.icc=t.icc;
            const auto a=t.icc->profile,b=p.icc->profile;
            if(a.size!=b.size||a.offset>bytes.size()||a.size>bytes.size()-a.offset||
               b.offset>bytes.size()||b.size>bytes.size()-b.offset)defer("HEIF grid/tile ICC conflict");
            if(a.offset!=b.offset){
                if(a.size>32*1024*1024-checked_bytes||
                   !std::ranges::equal(bytes.subspan(a.offset,a.size),bytes.subspan(b.offset,b.size)))
                    defer("HEIF grid/tile ICC conflict");
                checked_bytes+=a.size;
            }
        }
        if(t.nclx&&p.nclx&&!same_nclx(*t.nclx,*p.nclx))defer("HEIF grid/tile nclx conflict");
    }
    if(inherited&&profiles&&profiles!=checked.size())defer("HEIF incomplete grid ICC");
    for(const auto& r:h.graph.references){
        if(r.type!=dimg&&r.type!=auxl&&r.type!=prem)continue;
        bool from=checked.contains(r.from),target=false;
        for(auto i:r.to)if(checked.contains(i)){target=true;break;}
        if(r.type==dimg){
            if(from)bad("HEIF direct grid tile dimg");
            if(target&&r.from!=id)defer("HEIF grid tile shared across derived parents");
        }else if(from||target)defer("HEIF grid tile auxiliary/prem dependency pending");
    }
    // Bounded total tile work (including repeated IDs) and exact edge coverage.
    if(!tw||!th||tw>30000||th>30000||
       std::uint64_t(tw)*th>(overview?budget:budget/4)/relation->to.size()||
       (overview&&(((tw|th)&3)||std::uint64_t(tw)*th>1024*1024)))bad("HEIF grid tile work budget");
    if(std::uint64_t(tw)*(g.columns-1)>=g.width||std::uint64_t(tw)*g.columns<g.width||
       std::uint64_t(th)*(g.rows-1)>=g.height||std::uint64_t(th)*g.rows<g.height)
        bad("HEIF grid coverage");
    return {g,std::move(p),relation->to,overview};
}
HeifGridSamples decode_heif_grid_samples(std::span<const std::uint8_t> bytes,const HeifTyped& h,
    const HeifGridPlan& plan,bool opacity,unsigned workers){
    const auto& g=plan.grid;
    HevcVisiblePicture canvas;HevcColorConfig color;
    unsigned tw=0,th=0;
    if(plan.tiles.empty())bad("HEIF empty grid");
    const HevcConfig* shared=nullptr;
    auto decode_tile=[&](std::size_t k){
        auto tile=plan.tiles[k];
        auto p=select_heif_image_properties(h,tile,false);
        auto coded=parse_hevc_picture(bytes,*h.graph.items.find(tile),*p.config);
        if(!hevc_intra_supported(coded))defer("HEIF grid tile HEVC scope");
        const auto& s=coded.sps.core.prefix;
        validate_heif_direct_geometry(p,s);
        if(opacity&&s.chroma!=0)defer("HEIF opacity grid must be monochrome");
        const auto cfg=opacity?HevcColorConfig{}:resolve_heif_color(coded.sps.vui,p.nclx?p.nclx:plan.properties.nclx);
        if(k==0){
            // A single shared SPS fixes the *coded* allocation, even for
            // cropped tiles. Keep large or heterogeneous grids sequential.
            shared=p.config;
            std::size_t sps_count=0,parameter_bytes=0;
            for(const auto& a:shared->arrays){
                if(a.type==33)sps_count+=a.units.size();
                for(const auto& u:a.units)parameter_bytes+=u.size;
            }
            if(sps_count!=1||parameter_bytes>65536||std::uint64_t(s.width)*s.height>1024*1024)
                workers=1;
            tw=s.display_width;th=s.display_height;canvas.chroma=s.chroma;canvas.bit_depth=s.luma_depth;
            color=cfg;canvas.vui=coded.sps.vui;
            if(canvas.chroma&&(tw%2||th%2))defer("HEIF unaligned 420 grid tiles");
            check_pixi(plan.properties.pixel_info,canvas.bit_depth,canvas.chroma);
            // Preserve native plane depth; compose before one global chroma
            // upsampling/conversion, so interpolation crosses tile boundaries.
            for(unsigned c=0;c<(canvas.chroma?3u:1u);++c){
                auto& q=canvas.planes[c];unsigned scale=c&&canvas.chroma!=3?2:1;
                q.width=(g.width+scale-1)/scale;q.height=c&&canvas.chroma==1?(g.height+1)/2:g.height;
                if(plan.overview){q.width/=2;q.height/=2;}
                q.samples.resize(std::size_t(q.width)*q.height);
            }
        }else if(s.display_width!=tw||s.display_height!=th||s.chroma!=canvas.chroma||
                 s.luma_depth!=canvas.bit_depth||!same_color(cfg,color))
            defer("HEIF mixed grid tile format/colour");
        auto v=reconstruct_hevc_visible(coded);
        for(unsigned c=0;c<(canvas.chroma?3u:1u);++c){
            auto& dst=canvas.planes[c];const auto& src=v.planes[c];unsigned scale=c&&canvas.chroma!=3?2:1;
            const unsigned sy=c&&canvas.chroma==1?2:1;
            unsigned x=unsigned(k%g.columns)*tw/scale,y=unsigned(k/g.columns)*th/sy;
            if(plan.overview){
                // Box-filter each aligned 2x2 group at the coded bit depth.
                // Never allocate the full 200 MP planes or a full BGRA raster.
                x/=2;y/=2;
                if(x>=dst.width||y>=dst.height||src.width!=tw/scale||src.height!=th/sy)
                    bad("HEIF overview plane placement");
                auto w=std::min(src.width/2,dst.width-x),ht=std::min(src.height/2,dst.height-y);
                for(unsigned j=0;j<ht;++j){
                    auto a=src.samples.data()+2ull*j*src.width;
                    auto b=a+src.width;
                    auto out=dst.samples.data()+std::size_t(y+j)*dst.width+x;
                    for(unsigned i=0;i<w;++i)
                        out[i]=std::uint16_t((a[2*i]+a[2*i+1]+b[2*i]+b[2*i+1]+2)/4);
                }
                continue;
            }
            if(x>=dst.width||y>=dst.height||src.width!=tw/scale||src.height!=th/sy)
                bad("HEIF grid plane placement");
            unsigned w=std::min(src.width,dst.width-x),ht=std::min(src.height,dst.height-y);
            for(unsigned j=0;j<ht;++j)
                std::copy_n(src.samples.data()+std::size_t(j)*src.width,w,
                    dst.samples.data()+std::size_t(y+j)*dst.width+x);
        }
    };
    // Tile zero initializes the canvas and format before any parallel writes.
    // Remaining tiles write disjoint rectangles, including on clipped edges.
    decode_tile(0);
    if(std::uint64_t(g.width)*g.height<512*1024)workers=1;
    if(workers>1)for(auto id:plan.tiles){
        if(h.graph.items.find(id)->total_size>1024*1024||
           select_heif_image_properties(h,id,false).config!=shared){
            workers=1;break;
        }
    }
    heif_parallel_for(1,plan.tiles.size(),workers,decode_tile);
    return {std::move(canvas),color};
}
Image decode_heif_grid(std::span<const std::uint8_t> bytes,const HeifTyped& h,std::uint32_t id,unsigned workers,bool overview){
    auto plan=select_heif_grid(bytes,h,id,overview);
    auto v=decode_heif_grid_samples(bytes,h,plan,false,workers);
    auto im=render_heif_srgb(v.picture,v.color,bytes,plan.properties.icc,workers);
    if(overview){
        auto r=take_heif_window(plan.grid.width,plan.grid.height,plan.properties);
        im=heif_crop_window(std::move(im),{r.x/2,r.y/2,r.width/2,r.height/2});
    }
    return apply_heif_transforms(std::move(im),plan.properties);
}
Image decode_heif_grid_primary(std::span<const std::uint8_t> bytes){
    const auto h=parse_heif_typed(bytes);
    return decode_heif_grid(bytes,h,h.graph.items.primary_id);
}
} // namespace cpv
