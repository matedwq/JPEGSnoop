// JPEGsnoop exact item ranges and bounded native ISO image dispatch.
// GPL-2.0-or-later. The unmodified decoder closure is listed in PROVENANCE.json.
#include "IsoMedia.h"
#include "upstream/heif_alpha.hpp"
#include "upstream/hevc_substreams.hpp"
#include "upstream/avif_raster.hpp"
#include "upstream/decode_policy.hpp"
#include <algorithm>
#include <map>
#include <set>
#include <stdexcept>


namespace jpegsnoop::media {
namespace {
using namespace codecs;
using cpv::fourcc;
using Size=std::uint64_t;
using View=std::span<const std::uint8_t>;
constexpr auto hvc1=fourcc('h','v','c','1'), av01=fourcc('a','v','0','1');
constexpr auto grid=fourcc('g','r','i','d'), dimg=fourcc('d','i','m','g');
constexpr auto auxl=fourcc('a','u','x','l');
constexpr auto mdat=fourcc('m','d','a','t');
constexpr auto av1c=fourcc('a','v','1','C');
struct Stop { Status status; Reason reason; const char* detail; };
void need(bool valid,const char* label) {
    if (!valid) throw Stop{Status::DECODE_FAILED,Reason::MALFORMED_STRUCTURE,label};
}
void limit(bool valid) {
    if (!valid) throw Stop{Status::CODEC_UNAVAILABLE,Reason::LIMIT_EXCEEDED,"ISO image budget"};
}
void support(bool valid,const char* label) {
    if (!valid) throw Stop{Status::CODEC_UNAVAILABLE,Reason::UNSUPPORTED_VARIANT,label};
}
Size digest(const cpv::Image& image) {
    Size hash=14695981039346656037ull;
    const auto add=[&](std::uint8_t v){hash=(hash^v)*1099511628211ull;};
    for (auto d:{image.width,image.height})
        for (int shift=0;shift<32;shift+=8) add(static_cast<std::uint8_t>(d>>shift));
    for (auto b:image.pixels) add(b);
    return hash;
}

struct Decoder {
    IsoImage& out;
    Graph& graph;
    Result& result;
    View bytes;
    Size frame,work,initialWork;
    bool partial=false;
    std::map<U32,std::size_t> items;
    Item& get(U32 id) {
        const auto it=items.find(id);
        need(it!=items.end(),"Missing item");
        return graph.items[it->second];
    }
    void index(const cpv::BmffFile& f,const cpv::HeifTyped& typed) {
        const auto& g=typed.graph;
        limit(g.items.items.size()<=1024 && g.associations.size()<=16384 && g.references.size()<=4096);
        graph.brand=f.major_brand;
        graph.primary=g.items.primary_id;
        graph.timed=f.sequence_brand;
        std::map<Size,Size> media;
        for (const auto& b:f.top) {
            if (b.type==mdat) media.emplace(b.payload_offset,b.payload_size);
            if (b.type==fourcc('m','o','o','v')) graph.timed=true;
        }
        for (const auto& i:g.items.items) {
            need(items.emplace(i.id,graph.items.size()).second,"Repeated item");
            auto& entry=graph.items.emplace_back();
            entry.id=i.id; entry.type=i.type; entry.method=i.method; entry.hidden=i.hidden;
            for (const auto& e:i.extents) {
                if (!i.method) {
                    auto at=media.upper_bound(e.offset);
                    need(at!=media.begin(),"External extent");
                    --at;
                    const auto delta=e.offset-at->first;
                    need(delta<=at->second && e.size<=at->second-delta,"Extent outside mdat");
                } else support(i.method==1,"External data reference");
                entry.extents.push_back({e.offset,e.size});
            }
            if (i.type==grid) {
                need(i.total_size==8 || i.total_size==12,"Grid descriptor");
                std::vector<std::uint8_t> description;
                for (const auto& e:i.extents) {
                    auto v=bytes.subspan(e.offset,e.size);
                    description.insert(description.end(),v.begin(),v.end());
                }
                auto info=cpv::parse_heif_grid(description);
                entry.rows=info.rows; entry.columns=info.columns;
                entry.width=info.width; entry.height=info.height;
            }
            if (i.type!=hvc1 && i.type!=grid && i.type!=av01 &&
                i.type!=fourcc('E','x','i','f') && i.type!=fourcc('m','i','m','e')) partial=true;
        }
        for (const auto& b:g.properties) graph.properties.push_back({b.type,{b.offset,b.size}});
        std::set<U32> geometry,auxiliary;
        for (const auto& a:g.associations) {
            graph.associations.push_back({a.item_id,a.property_index,a.essential});
            if (!a.property_index) continue;
            auto& item=get(a.item_id);
            const auto& prop=typed.values.at(a.property_index-1);
            const auto& box=g.properties.at(a.property_index-1);
            if (auto size=std::get_if<cpv::HeifSpatial>(&prop)) {
                need(geometry.insert(item.id).second,"Duplicate ispe");
                if (item.type==grid)
                    need(item.width==size->width && item.height==size->height,"Grid ispe mismatch");
                item.width=size->width;item.height=size->height;
            } else if (auto config=std::get_if<cpv::HevcConfig>(&prop)) {
                need(!item.depth && item.type==hvc1,"Unexpected hvcC");
                item.profile=config->profile_idc; item.depth=config->luma_depth; item.chroma=config->chroma_format;
            } else if (auto aux=std::get_if<cpv::HeifAux>(&prop)) {
                if (aux->type=="urn:mpeg:hevc:2015:auxid:1" || aux->type=="urn:mpeg:mpegB:cicp:systems:auxiliary:alpha")
                    auxiliary.insert(item.id);
                else partial=true;
            } else if (box.type==av1c) {
                need(item.type==av01 && !item.depth && box.payload_size>=4,"Unexpected av1C");
                const auto c=bytes.subspan(box.payload_offset,4);
                need(c[0]==0x81 && !(c[3]&0xe0),"Invalid av1C");
                item.profile=c[1]>>5;
                item.depth=(c[2]&64) ? (c[2]&32 ? 12u : 10u) : 8u;
                item.chroma=c[2]&16 ? 0u : c[2]&8 ? (c[2]&4 ? 1u : 2u) : 3u;
            } else if (a.essential && std::holds_alternative<std::monostate>(prop)) partial=true;
        }
        std::map<U32,std::vector<U32>> tiles;
        for (const auto& r:g.references) {
            auto& src=get(r.from);
            graph.references.push_back({r.type,r.from,r.to});
            if (r.type==dimg) {
                support(src.type==grid,"Unsupported derived image");
                need(tiles.emplace(src.id,r.to).second && r.to.size()==Size(src.rows)*src.columns,
                     "Missing or repeated grid tiles");
            } else if (r.type==auxl && auxiliary.contains(r.from)) {
                need(r.from!=graph.primary && r.to.size()==1 && r.to.front()==graph.primary && !graph.alpha,
                     "Ambiguous alpha");
                graph.alpha=r.from;
            } else if (r.type!=fourcc('c','d','s','c')) partial=true;
        }
        // Only direct and flat derived images are admitted. Do not traverse
        // arbitrary chains recursively or promote a poster to full coverage.
        std::set<U32> covered;
        for (auto id:{graph.primary,graph.alpha}) {
            if (!id) continue;
            auto& item=get(id);
            covered.insert(id);
            if (item.type==grid) {
                need(tiles.contains(id),"Missing dimg");
                for (auto target:tiles.at(id)) {
                    need(target!=id,"Self reference");
                    support(get(target).type!=grid,"Nested grid");
                    covered.insert(target);
                }
            }
        }
        for (const auto& item:graph.items) {
            if (item.type!=hvc1 && item.type!=av01 && item.type!=grid) continue;
            need(!item.extents.empty() && geometry.contains(item.id) && item.width && item.height,"Incomplete image item");
            if (!covered.contains(item.id)) partial=true;
            if (item.type!=grid) {
                need(item.depth!=0,"Missing codec configuration");
                if ((item.type==av01)!=f.av1_brand) partial=true;
            }
            const Size pixels=Size(item.width)*item.height;
            limit(pixels<=frame/4 && pixels<=work/4);
            work-=pixels*4;
        }
        auto& primary=get(graph.primary);
        if (graph.alpha) {
            auto& alpha=get(graph.alpha);
            need(primary.width==alpha.width && primary.height==alpha.height,"Alpha geometry");
        }
        result.width=primary.width;result.height=primary.height;
        result.inspection=Inspection::DIRECTORY_INDEX;
        auto& c=result.coverage;
        c.container_bytes=bytes.size();c.container_extent_known=true;
        c.expected_frames=graph.timed ? 0u : 1u;
        c.untraversed_image_graph=true;
    }

    void captureHevc(const cpv::HeifTyped& typed) {
        const auto& g=typed.graph;
        for (const auto& item:g.items.items) if (item.type==hvc1) {
            const cpv::HevcConfig* config=nullptr;
            for (const auto& a:g.associations) if (a.item_id==item.id && a.property_index)
                if (auto p=std::get_if<cpv::HevcConfig>(&typed.values.at(a.property_index-1))) config=p;
            need(config!=nullptr,"Missing HEVC configuration");
            const auto pic=cpv::parse_hevc_picture(bytes,item,*config);
            support(cpv::hevc_intra_supported(pic),"Unsupported HEVC profile");
            const auto visible=cpv::reconstruct_hevc_visible(pic);
            for (const auto& p:visible.planes)
                out.components.insert(out.components.end(),p.samples.begin(),p.samples.end());
        }
    }
    cpv::Image avif(const cpv::HeifTyped& typed,bool capture) {
        const auto plan=cpv::inspect_avif_image(bytes);
        support(!plan.base_preview && !plan.associated,"AVIF surrogate or premultiplied image");
        need(plan.primary_id==graph.primary && plan.alpha_id==graph.alpha &&
             plan.width==result.width && plan.height==result.height,"AVIF graph disagreement");
        limit(plan.decode_work_pixels<=initialWork/4 && plan.max_decoded_item_pixels<=frame/4);
        auto image=cpv::decode_avif_image_primary(bytes);
        need(plan.output_width==image.width && plan.output_height==image.height,"AVIF display geometry");
        if (capture) {
            for (const auto& item:typed.graph.items.items) if (item.type==av01) {
                auto src=cpv::parse_avif_item(bytes,typed.graph,item.id,item.id==graph.alpha);
                auto raster=cpv::decode_avif_item_raster(src);
                for (const auto& plane:raster.planes)
                    out.components.insert(out.components.end(),plane.samples.begin(),plane.samples.end());
            }
        }
        return image;
    }
    void run(const Options& o,bool capture) {
        auto& c=result.coverage;
        c.supplied_bytes=bytes.size();
        if (bytes.size()<12 || !std::equal(bytes.begin()+4,bytes.begin()+8,"ftyp")) return;
        limit(bytes.size()<=(std::min)(o.limits.input_bytes,Limits{}.input_bytes));
        auto file=cpv::parse_bmff(bytes);
        if (!file.heif_brand) return;
        result.format=file.av1_brand ? Format::AVIF : Format::HEIF;
        result.inspection=Inspection::FRAMING;
        const auto typed=cpv::parse_heif_typed(bytes);
        index(file,typed);
        if (!o.decode_pixels || partial || graph.timed) {
            result.status=Status::STRUCTURE_ONLY;
            result.reason=!o.decode_pixels ? Reason::STRUCTURE_REQUESTED : Reason::PARTIAL_IMAGE_COVERAGE;
            return;
        }
        limit(o.limits.frames>0);
        result.decode_attempted=true;
        cpv::ScopedDecodePolicy policy({true,false,false});
        // Use the strict typed graph. The viewer's permissive poster, proxy
        // and thumbnail selectors are intentionally absent from this path.
        auto image=file.av1_brand ? avif(typed,capture) : cpv::decode_heif_image(bytes,typed,graph.primary,1);
        need(image.width && image.height && image.pixels.size()==Size(image.width)*image.height*4,"Truncated display raster");
        limit(image.pixels.size()<=frame);
        if (capture && !file.av1_brand) captureHevc(typed);
        result.width=image.width;result.height=image.height;
        result.rectangle_digest=result.canvas_digest=digest(image);
        result.decoded_pixel_bytes=result.composited_pixel_bytes=image.pixels.size();
        out.pixels=std::move(image.pixels);
        c.decoded_frames=c.composited_frames=1;
        c.frame_count_known=true;c.untraversed_image_graph=false;
        result.status=Status::FULL_DECODE;result.reason=Reason::NONE;
    }
};
void fail(IsoImage& image,Status status,Reason reason,const char* detail) noexcept {
    image.pixels.clear();
    image.components.clear();
    image.evidence.status=status;
    image.evidence.reason=reason;
    try { image.diagnostic=detail; } catch (...) {}
}
}

IsoImage DecodeIso(View bytes,Options o,bool capture) noexcept {
    IsoImage out;
    try {
        Decoder decoder{out,out.graph,out.evidence,bytes,
            (std::min)(o.limits.frame_bytes,Limits{}.frame_bytes),
            (std::min)(o.limits.composited_bytes,Limits{}.composited_bytes),
            (std::min)(o.limits.composited_bytes,Limits{}.composited_bytes),false,{}};
        decoder.run(o,capture);
    } catch (const Stop& s) {
        fail(out,s.status,s.reason,s.detail);
    } catch (const cpv::HeifUnsupported& ex) {
        fail(out,Status::CODEC_UNAVAILABLE,Reason::UNSUPPORTED_VARIANT,ex.what());
    } catch (const cpv::AvifUnsupported& ex) {
        fail(out,Status::CODEC_UNAVAILABLE,Reason::UNSUPPORTED_VARIANT,ex.what());
    } catch (const std::bad_alloc&) {
        fail(out,Status::CODEC_UNAVAILABLE,Reason::RESOURCE_UNAVAILABLE,"Allocation");
    } catch (const std::exception& ex) {
        fail(out,Status::CODEC_UNAVAILABLE,Reason::UPSTREAM_REJECTION_UNCLASSIFIED,ex.what());
    } catch (...) {
        fail(out,Status::CODEC_UNAVAILABLE,Reason::UPSTREAM_REJECTION_UNCLASSIFIED,"Decoder");
    }
    return out;
}
IsoImage DecodeIso(core::RandomAccessReader& input,Options o) noexcept {
    IsoImage out;
    const auto size=input.Size();
    out.evidence.coverage.supplied_bytes=size;
    try {
        std::array<std::uint8_t,12> header{};
        if (size<header.size()) return out;
        auto prefix=input.ReadAt(0,header);
        if (prefix.bytes!=header.size() || prefix.error!=core::IoError::none)
            throw std::runtime_error("Header read");
        if (!std::equal(header.begin()+4,header.begin()+8,"ftyp")) return out;
        if (size>(std::min)(o.limits.input_bytes,Limits{}.input_bytes)) {
            out.evidence.reason=Reason::LIMIT_EXCEEDED;
            return out;
        }
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(size));
        auto read=input.ReadAt(0,bytes);
        if (read.bytes!=size || read.error!=core::IoError::none ||
            !std::equal(header.begin(),header.end(),bytes.begin()))
            throw std::runtime_error("Snapshot read");
        return DecodeIso(bytes,o);
    } catch (...) {
        out.evidence.reason=Reason::RESOURCE_UNAVAILABLE;
        return out;
    }
}
} // namespace jpegsnoop::media
