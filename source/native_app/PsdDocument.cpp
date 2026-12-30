// Photoshop document validation and channel decoding. GPL-2.0-or-later.
// The qualified P5.3 merged decoder retains its own conservative contract.
#include "PsdDocument.h"
#include "../native_codecs/Jpeg.h"
#include "../native_codecs/psd/DeflatePrefix.h"
#include "../native_codecs/upstream/tiff_packbits.hpp"
#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <optional>
#include <string_view>

namespace jpegsnoop::app {
namespace {
namespace psd = codecs::psd;
using Byte = std::uint8_t;
using View = std::span<const Byte>;
using Bytes = std::vector<Byte>;
using Size = std::uint64_t;
using Reason = codecs::Reason;
using Status = codecs::Status;
struct Error { Reason reason; };
void require(bool ok) { if (!ok) throw Error{Reason::MALFORMED_STRUCTURE}; }
void supported(bool ok) { if (!ok) throw Error{Reason::UNSUPPORTED_VARIANT}; }
void budget(bool ok) { if (!ok) throw Error{Reason::LIMIT_EXCEEDED}; }

struct Reader {
    View rest;
    View take(Size n) {
        require(n<=rest.size());
        const auto count=static_cast<std::size_t>(n);
        const auto span=rest.first(count);
        rest=rest.subspan(count);
        return span;
    }
    Byte byte() { return take(1)[0]; }
    std::uint16_t word() {
        const auto v=take(2);
        return static_cast<std::uint16_t>(v[0]*256u+v[1]);
    }
    std::uint32_t dword() {
        const auto v=take(4);
        return (std::uint32_t(v[0])<<24)|(std::uint32_t(v[1])<<16)|(std::uint32_t(v[2])<<8)|v[3];
    }
    Size length(bool wide) {
        const Size result=dword();
        return wide ? (result<<32)|dword() : result;
    }
    std::string_view key() { return {reinterpret_cast<const char*>(take(4).data()),4}; }
    int signedWord() { return std::bit_cast<std::int16_t>(word()); }
    std::int32_t coord() { return std::bit_cast<std::int32_t>(dword()); }
    void pascal(unsigned alignment) {
        const auto n=byte();
        take(n);
        take((alignment-((1u+n)%alignment))%alignment);
    }
};
Size hash(View v) {
    Size out=14695981039346656037ull;
    for (auto b:v) out=(out^b)*1099511628211ull;
    return out;
}

void predictor(Bytes& data,unsigned width,unsigned depth) {
    supported(depth==8 || depth==16 || depth==32);
    const std::size_t stride=std::size_t(width)*(depth/8);
    Bytes reordered(depth==32 ? stride : 0);
    for (std::size_t at=0; at<data.size(); at+=stride) {
        auto row=data.data()+at;
        if (depth==16) {
            unsigned accum=0;
            for (std::size_t pos=0; pos<stride; pos+=2) {
                accum=(accum+unsigned(row[pos])*256+row[pos+1])&65535u;
                row[pos]=static_cast<Byte>(accum>>8);
                row[pos+1]=static_cast<Byte>(accum);
            }
        } else {
            for (std::size_t pos=1; pos<stride; ++pos) row[pos]=static_cast<Byte>(row[pos]+row[pos-1]);
            if (depth==32) {
                for (std::size_t x=0; x<width; ++x)
                    for (unsigned k=0; k<4; ++k) reordered[4*x+k]=row[std::size_t(k)*width+x];
                std::copy(reordered.begin(),reordered.end(),row);
            }
        }
    }
}

Bytes planes(Reader& file,unsigned method,unsigned width,unsigned depth,
             Size rows,bool psb,Size available) {
    supported(method<=3);
    const auto stride=(Size(width)*depth+7)/8;
    if (!stride || !rows) {
        require(!method && file.rest.empty());
        return {};
    }
    budget(stride<=available/rows);
    const auto expected=static_cast<std::size_t>(stride*rows);
    if (method==0) {
        const auto bytes=file.take(expected);
        return {bytes.begin(),bytes.end()};
    }
    if (method==1) {
        Reader table{file.take(rows*(psb ? 4u : 2u))};
        Bytes samples;
        samples.reserve(expected);
        while (!table.rest.empty()) {
            const auto n=psb ? table.dword() : table.word();
            const auto row=cpv::decode_tiff_packbits(file.take(n),static_cast<std::size_t>(stride),1);
            samples.insert(samples.end(),row.begin(),row.end());
        }
        require(samples.size()==expected);
        return samples;
    }
    require(file.rest.size()>=6);
    const auto head=file.rest.first(2);
    require((head[0]*256u+head[1])%31==0);
    supported((head[0]&15)==8 && head[0]<128 && !(head[1]&32));
    budget(file.rest.size()<=cpv::deflate::prefix_input_limit);
    auto inflated=cpv::deflate::inflate_zlib_prefix(file.rest,expected);
    file.take(inflated.consumed);
    require(inflated.bytes.size()==expected);
    if (method==3) predictor(inflated.bytes,width,depth);
    return std::move(inflated.bytes);
}

struct Box {
    std::int32_t x{},y{};
    unsigned width{},height{};
};
Box rectangle(Reader& r,unsigned limit) {
    const auto y=r.coord(),x=r.coord();
    const auto height=std::int64_t(r.coord())-y, width=std::int64_t(r.coord())-x;
    require(width>=0 && height>=0 && width<=limit && height<=limit);
    return {x,y,static_cast<unsigned>(width),static_cast<unsigned>(height)};
}
bool contains(std::string_view key,std::initializer_list<std::string_view> all) {
    return std::find(all.begin(),all.end(),key)!=all.end();
}

class Decoder {
    PsdDocument& doc_;
    psd::Result& image_;
    const psd::Options& options_;
    const psd::Limits& limits_;
    View bytes_;
    bool large_=false, layerSet_=false, opaque_=false;
    Size rows_=0, sampleBytes_=0, thumbnailWork_=0;
    unsigned maxDim_=0,base_=0,blocks_=0;
    std::optional<unsigned> transparent_;

    void thumbnail(unsigned id,Reader item) {
        const auto kind=item.dword(),w=item.dword(),h=item.dword(),stride=item.dword();
        const auto rawSize=item.dword(),size=item.dword();
        require(w && h && stride==((Size(w)*3+3)&~Size(3)) && Size(stride)*h==rawSize);
        require(item.word()==24 && item.word()==1 && item.rest.size()==size);
        budget(w<=(limits_.raster_bytes-thumbnailWork_)/4/h);
        thumbnailWork_+=Size(w)*h*4;
        PsdThumbnail entry{id,w,h,{}};
        if (kind==1) {
            codecs::Options config;
            config.limits.input_bytes=limits_.input_bytes;
            config.limits.frame_bytes=limits_.raster_bytes;
            auto jpeg=codecs::decode_jpeg(item.rest,config);
            if (!jpeg.evidence.complete()) throw Error{jpeg.evidence.reason};
            require(jpeg.evidence.width==w && jpeg.evidence.height==h);
            entry.pixels=std::move(jpeg.pixels);
        } else {
            supported(!kind);
            require(rawSize==size);
            entry.pixels.reserve(std::size_t(w)*h*4);
            for (unsigned y=0; y<h; ++y) {
                const auto line=item.take(stride);
                for (std::size_t x=0; x<w; ++x)
                    entry.pixels.insert(entry.pixels.end(),{line[x*3+2],line[x*3+1],line[x*3],255});
            }
        }
        // Photoshop 4 resource 1033 uses BGR channel order.
        if (id==1033)
            for (std::size_t p=0; p<entry.pixels.size(); p+=4) std::swap(entry.pixels[p],entry.pixels[p+2]);
        doc_.thumbnails.push_back(std::move(entry));
    }

    void resources(Reader r) {
        unsigned resources=0;
        bool versionSeen=false;
        while (!r.rest.empty()) {
            budget(++resources<=limits_.resources);
            supported(r.key()=="8BIM");
            const auto id=r.word();
            r.pascal(2);
            const auto size=r.dword();
            Reader item{r.take(size)};
            if (size&1) r.take(1);
            if (id==1033 || id==1036) {
                thumbnail(id,item);
            } else if (id==1047 && image_.color_mode==2) {
                require(!transparent_ && size==2);
                const auto value=item.word();
                require(value<256 || value==65535);
                transparent_=value;
            } else if (id==1057) {
                if (versionSeen) opaque_=true;
                versionSeen=true;
                supported(item.dword()==1);
                const auto real=item.byte();
                require(real<=1);
                image_.real_merged_data=image_.real_merged_data && real;
                for (int i=0; i<2; ++i) item.take(Size(item.dword())*2);
                item.dword();
                if (!item.rest.empty()) opaque_=true;
            } else if (id==1039) {
                image_.icc_profile_present=true;
            } else if (id!=1005 && id!=1041) opaque_=true;
        }
        image_.version_info_present=versionSeen;
        image_.resource_count=resources;
        image_.thumbnail_resources=static_cast<unsigned>(doc_.thumbnails.size());
    }

    void tagged(Reader r,bool global) {
        while (!r.rest.empty()) {
            if (r.rest.size()<=3 && std::all_of(r.rest.begin(),r.rest.end(),[](Byte b){return b==0;})) break;
            budget(++blocks_<=4096);
            const auto signature=r.key(), key=r.key();
            supported(signature=="8BIM" || (large_ && signature=="8B64"));
            const bool wide=large_ && (signature=="8B64" ||
                contains(key,{"LMsk","Lr16","Lr32","Layr","Mt16","Mt32","Mtrn","Alph",
                              "FMsk","lnk2","FEid","FXid","PxSD"}));
            const auto length=r.length(wide);
            Reader payload{r.take(length)};
            if (global && contains(key,{"Lr16","Lr32","Layr"})) {
                supported((key=="Lr16" && image_.depth==16) || (key=="Lr32" && image_.depth==32) ||
                          (key=="Layr" && image_.depth==8));
                layerInfo(payload);
            } else if (key=="luni") {
                payload.take(Size(payload.dword())*2);
                require(payload.rest.size()<=3);
            } else if (contains(key,{"lyid","lspf","iOpa","clbl","infx","knko"})) {
                require(length==4);
            } else if (key=="lclr") require(length==8);
            else opaque_=true;
            const unsigned alignment=global ? 4u : 2u;
            r.take((alignment-length%alignment)%alignment);
        }
    }

    void record(Reader& r) {
        const auto box=rectangle(r,maxDim_);
        PsdLayer entry;
        entry.left=box.x; entry.top=box.y; entry.width=box.width; entry.height=box.height;
        const auto count=r.word();
        require(count<=56);
        budget(count<=4096-doc_.layerChannels);
        doc_.layerChannels+=count;
        for (unsigned i=0; i<count; ++i) {
            PsdChannel channel;
            channel.id=r.signedWord();
            channel.bytes=r.length(large_);
            require(channel.bytes>=2);
            require(std::none_of(entry.channels.begin(),entry.channels.end(),
                [&](const auto& p){return p.id==channel.id;}));
            entry.channels.push_back(std::move(channel));
        }
        require(r.key()=="8BIM");
        const auto blend=r.key();
        if (!contains(blend,{"norm","mul ","scrn","over","dark","lite","diff","pass"})) opaque_=true;
        entry.opacity=r.byte();
        require(r.byte()<=1);
        const auto flags=r.byte();
        entry.hidden=(flags&2)!=0;
        require(!r.byte());
        Reader extra{r.take(r.dword())};
        Reader mask{extra.take(extra.dword())};
        std::optional<Box> user,real;
        if (!mask.rest.empty()) {
            user=rectangle(mask,maxDim_);
            const auto fill=mask.byte(),maskFlags=mask.byte();
            require(fill==0 || fill==255);
            if (maskFlags&16) {
                const auto params=mask.byte();
                supported(!(params&0xf0));
                if (params&1) mask.take(1);
                if (params&2) mask.take(8);
                if (params&4) mask.take(1);
                if (params&8) mask.take(8);
            }
            if (mask.rest.size()==2) mask.take(2);
            else if (!mask.rest.empty()) {
                mask.take(2);
                real=rectangle(mask,maxDim_);
                require(mask.rest.empty());
            }
        }
        const auto ranges=extra.dword();
        require(ranges%8==0);
        extra.take(ranges);
        extra.pascal(4);
        tagged(extra,false);
        unsigned colors=0;
        for (auto& channel:entry.channels) {
            const Box* selected=&box;
            if (channel.id==-2 || channel.id==-3) {
                auto& bounds=channel.id==-2 ? user : real;
                require(bounds.has_value());
                selected=&*bounds;
            } else if (channel.id>=0 && static_cast<unsigned>(channel.id)<base_) {
                ++colors;
            } else if (channel.id!=-1) opaque_=true;
            channel.width=selected->width;
            channel.height=selected->height;
        }
        if (!box.width || !box.height || colors!=base_) opaque_=true;
        doc_.layers.push_back(std::move(entry));
    }

    void layerInfo(Reader body) {
        if (body.rest.empty()) return;
        supported(!layerSet_);
        layerSet_=true;
        const int count=body.signedWord();
        const auto total=static_cast<unsigned>(count<0 ? -count : count);
        budget(total<=1024);
        image_.declared_layers=total;
        image_.layer_count_known=true;
        image_.merged_alpha_declared=count<0;
        for (unsigned i=0; i<total; ++i) record(body);
        for (auto& layer:doc_.layers) {
            for (auto& channel:layer.channels) {
                budget(channel.height<=limits_.rows-rows_);
                rows_+=channel.height;
                channel.offset=static_cast<Size>(body.rest.data()-bytes_.data());
                Reader payload{body.take(channel.bytes)};
                channel.compression=payload.word();
                channel.samples=planes(payload,channel.compression,channel.width,image_.depth,
                                       channel.height,large_,limits_.sample_bytes-sampleBytes_);
                require(payload.rest.empty());
                sampleBytes_+=channel.samples.size();
                doc_.layerSampleBytes+=channel.samples.size();
            }
        }
        if (!body.rest.empty()) require(body.rest.size()==1 && !body.byte());
    }

    void layers(Reader r) {
        if (r.rest.empty()) return;
        // Legacy probes also contain opaque two-byte sections. They have no
        // leading layer-info length. Preserve partial coverage for these.
        if (r.rest.size()<(large_ ? 8u : 4u)) { opaque_=true; return; }
        layerInfo({r.take(r.length(large_))});
        if (r.rest.empty()) { opaque_=true; return; }
        const auto globalMask=r.dword();
        if (globalMask) {
            require(globalMask>=13);
            r.take(globalMask);
        }
        tagged(r,true);
    }

    void display(View palette) {
        const auto pixels=std::size_t(image_.width)*image_.height;
        const auto depth=image_.depth;
        const auto mode=image_.color_mode;
        const auto& raw=image_.planar_samples;
        auto& bgra=image_.bgra;
        const bool alpha=image_.merged_alpha_declared;
        if (alpha) require(image_.channels>base_);
        image_.extra_channels_uninterpreted=image_.channels!=base_+unsigned(alpha);
        if (mode==2) require(palette.size()==768);
        else if (!palette.empty()) opaque_=true;
        bgra.resize(pixels*4);
        for (std::size_t p=0; p<pixels; ++p) {
            const auto value=[&](unsigned c)->Byte {
                const auto pos=(pixels*c+p)*(depth/8);
                if (depth!=32) return raw[pos];
                Reader bits{View(raw).subspan(pos,4)};
                const float sample=std::bit_cast<float>(bits.dword());
                supported(std::isfinite(sample));
                double v=std::clamp(double(sample),0.,1.);
                if (c<base_) v=v<=0.0031308 ? 12.92*v : 1.055*std::pow(v,1./2.4)-0.055;
                return static_cast<Byte>(v*255+0.5);
            };
            auto* dst=bgra.data()+4*p;
            dst[3]=alpha ? value(base_) : 255;
            if (mode==0) {
                const auto pitch=(image_.width+7u)/8;
                const auto x=p%image_.width;
                const auto b=raw[(p/image_.width)*pitch+x/8];
                dst[0]=dst[1]=dst[2]=(b&(128u>>(x%8))) ? 0 : 255;
            } else if (mode==1) {
                dst[0]=dst[1]=dst[2]=value(0);
            } else if (mode==2) {
                const auto n=value(0);
                for (unsigned k=0; k<3; ++k) dst[2-k]=palette[k*256+n];
                if (transparent_ && *transparent_==n) dst[3]=0;
            } else if (mode==4) {
                for (unsigned k=0; k<3; ++k) dst[2-k]=static_cast<Byte>((unsigned(value(k))*value(3)+127)/255);
            } else {
                for (unsigned k=0; k<3; ++k) {
                    int c=value(k);
                    if (depth!=32 && dst[3] && dst[3]!=255)
                        c=(std::max)(0,255-(255-c)*255/dst[3]);
                    dst[2-k]=static_cast<Byte>(c);
                }
            }
        }
        image_.bgra_digest=hash(bgra);
    }

public:
    Decoder(PsdDocument& doc,View input,const psd::Options& opts)
        : doc_(doc), image_(doc.merged), options_(opts), limits_(opts.limits), bytes_(input) {}
    void run() {
        image_=psd::decode_merged(bytes_,options_);
        if (!options_.decode_pixels || image_.format==psd::Format::UNKNOWN) return;
        const auto mode=image_.color_mode;
        const auto depth=image_.depth;
        const bool extra=(mode==0 && depth==1) || (mode==2 && depth==8) ||
            (mode==4 && (depth==8 || depth==16)) ||
            ((mode==1 || mode==3) && depth==32);
        if (!image_.merged_decoded && (!extra || image_.reason!=Reason::UNSUPPORTED_VARIANT)) return;
        large_=image_.format==psd::Format::PSB;
        maxDim_=large_ ? 300000u : 30000u;
        base_=mode==3 ? 3u : mode==4 ? 4u : 1u;
        require(image_.channels>=base_ && (mode!=0 || image_.channels==1));
        rows_=Size(image_.height)*image_.channels;
        const auto pixels=Size(image_.width)*image_.height;
        const auto stride=(Size(image_.width)*depth+7)/8;
        budget(rows_<=limits_.rows && stride<=limits_.sample_bytes/rows_ && pixels<=limits_.raster_bytes/4);
        sampleBytes_=stride*rows_;
        Reader r{bytes_};
        r.take(26);
        image_.color_data_bytes=r.dword();
        const auto palette=r.take(image_.color_data_bytes);
        image_.resource_bytes=r.dword();
        resources({r.take(image_.resource_bytes)});
        image_.layer_mask_bytes=r.length(large_);
        layers({r.take(image_.layer_mask_bytes)});
        if (extra) {
            image_.compression=r.word();
            image_.expected_sample_bytes=sampleBytes_-doc_.layerSampleBytes;
            image_.decode_attempted=true;
            image_.planar_samples=planes(r,image_.compression,image_.width,depth,
                                         Size(image_.height)*image_.channels,large_,image_.expected_sample_bytes);
            image_.container_extent_known=true;
            image_.trailing_bytes=r.rest.size();
            image_.container_bytes=bytes_.size()-r.rest.size();
        }
        if (extra || image_.merged_alpha_declared) display(palette);
        else if (!palette.empty()) opaque_=true;
        // Commit the composite only after the last sample has been displayed.
        // A non-finite float must never expose even a prefix of a raster.
        if (extra) {
            image_.merged_decoded=true;
            image_.decoded_channels=image_.channels;
            image_.decoded_sample_bytes=image_.planar_samples.size();
            image_.sample_digest=hash(image_.planar_samples);
        }
        image_.unvalidated_layer_data=image_.layer_mask_bytes && opaque_;
        doc_.documentCovered=!opaque_ && !image_.extra_channels_uninterpreted && image_.real_merged_data;
        image_.all_visual_content_covered=doc_.documentCovered && !image_.trailing_bytes;
        image_.status=image_.all_visual_content_covered ? Status::FULL_DECODE : Status::STRUCTURE_ONLY;
        image_.reason=image_.all_visual_content_covered ? Reason::NONE : Reason::PARTIAL_IMAGE_COVERAGE;
    }
};
}

PsdDocument DecodePsdDocument(View bytes,const psd::Options& options) noexcept {
    PsdDocument doc;
    try {
        Decoder(doc,bytes,options).run();
        return doc;
    } catch (const Error& error) {
        doc.merged.reason=error.reason;
    } catch (const std::bad_alloc&) {
        doc.merged.reason=Reason::RESOURCE_UNAVAILABLE;
    } catch (...) {
        doc.merged.reason=Reason::UPSTREAM_REJECTION_UNCLASSIFIED;
    }
    auto& merged=doc.merged;
    merged.status=merged.reason==Reason::MALFORMED_STRUCTURE ? Status::DECODE_FAILED : Status::CODEC_UNAVAILABLE;
    merged.all_visual_content_covered=false;
    doc.documentCovered=false;
    if (merged.bgra.empty()) merged.merged_decoded=false;
    if (!merged.merged_decoded) {
        merged.planar_samples.clear();
        merged.bgra.clear();
    }
    return doc;
}
} // namespace jpegsnoop::app
