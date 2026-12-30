#include "bmff_track.hpp"
#include "decode_policy.hpp"
#include "avif_playback.hpp"
#include "av1_color.hpp"
#include "av1_inter.hpp"
#include "avif_raster.hpp"
#include "avif_transform.hpp"
#include "heif_icc.hpp"
#include <algorithm>
#include <future>
#include <string_view>
namespace cpv {
namespace {
using namespace bmff_track;
Av1NativeRaster key(B sample, const AvifImageInfo &info) {
    bool seq = false, frame = false;
    auto units=parse_av1_obus(sample);
    if(std::ranges::any_of(units,[](auto o){return o.spatial_id||o.temporal_id;})){
        Av1Video video;
        auto picture=video.decode(sample,true);
        const auto& r=picture->raster;
        require(r.planes[0].width==info.width&&r.planes[0].height==info.height);
        return present_av1_picture(*picture);
    }
    for (auto o : units) {
        require(o.type == 1 || o.type == 2 || o.type == 3 || o.type == 4 || o.type == 5 || o.type == 6 || o.type == 15);
        if (o.type == 1) {
            require(!seq);
            seq = true;
            auto s = parse_av1_sequence(sample.subspan(o.payload_offset, o.payload_size));
            require(s.max_width == info.width && s.max_height == info.height);
        }
        if (o.type == 3 || o.type == 6) {
            require(seq && !frame);
            frame = true;
        }
    }
    require(frame);
    auto r = decode_av1_native_raster(sample);
    require(r.planes[0].width == info.width && r.planes[0].height == info.height);
    return r;
}
// A tile group cannot begin an independent AV1 sample. A muxer may have
// placed the boundary between two groups of the same split frame. Only
// repartition contiguous bytes, at a parsed header after OBU padding.
void align_tiles(Track& track,B file){
    for(size_t i=1;i<track.samples.size();++i){
        auto& a=track.samples[i-1];
        auto& b=track.samples[i];
        if(b.empty()||(b.front()>>3)!=4||a.data()+a.size()!=b.data())continue;
        const auto split=avif_split_boundary(parse_av1_obus(a));
        if(!split)continue;
        const auto offset=size_t(a.data()-file.data())+split;
        b=file.subspan(offset,a.size()-split+b.size());
        a=a.first(split);
        track.predictive=true; // carry the sequence header across samples
    }
}
// The colour and opacity tracks share a presentation clock, not necessarily
// a sample rate. Intersect their half-open intervals after composition edits.
// Decode indices remain independent, including when one sample spans several
// changes on the other track.
std::vector<unsigned> timeline(Track& color, Track& alpha) {
    if(alpha.samples.empty())return std::move(color.delays);
    require(!color.order.empty() && !alpha.order.empty());
    std::vector<unsigned> colors, masks, delays;
    size_t c=0, a=0;
    unsigned left=color.delays.front(), right=alpha.delays.front();
    while(c<color.order.size() && a<alpha.order.size()){
        const auto dt=std::min(left,right);
        require(dt && delays.size()<2048);
        colors.push_back(color.order[c]);
        masks.push_back(alpha.order[a]);
        delays.push_back(dt);
        left-=dt;
        right-=dt;
        if(!left && ++c<color.order.size())left=color.delays[c];
        if(!right && ++a<alpha.order.size())right=alpha.delays[a];
    }
    require(c==color.order.size() && a==alpha.order.size());
    color.order=std::move(colors);
    alpha.order=std::move(masks);
    return delays;
}
std::uint64_t steps(const Track& track) {
    size_t next=0;
    std::uint64_t total=0;
    for(auto i:track.order) {
        if(i+1==next)continue;
        if(i<next)next=0;
        total+=i+1-next;
        next=i+1;
    }
    return total;
}
} // namespace
AvifKind avif_kind(B b) {
    if (b.size() < 12 || get(b, 4) != fourcc('f', 't', 'y', 'p'))
        return AvifKind::none;
    try{
        auto f=parse_bmff(first_avif_file(b));
        if(f.av1_brand)return f.sequence_brand?AvifKind::sequence:AvifKind::still;
    }catch(const std::runtime_error&){ /* let the normal signature dispatcher decide */ }
    return AvifKind::none;
}
// Keep sample spans and ICC offsets backed by one immutable allocation.
// Large timelines reuse the AV1 reference slots instead of retaining BGRA
// for the whole animation. Only one worker touches the decoder at a time.
struct AvifPlayback::Stream {
    std::vector<std::uint8_t> storage;
    AvifImageInfo info;
    std::vector<HeifColor> profiles;
    Track color, alpha;
    struct Decoder {
        Av1Video video;
        std::shared_ptr<const Av1Picture> displayedMask;
        size_t next{};
        auto step(B bytes,bool mask){
            if(!mask)return video.decode(bytes,true);
            // Decode all hidden references, but never show one as a mask.
            // Preserve the last displayed opacity for this colour interval.
            // The initial mask, empty samples and decoding errors stay strict.
            if(auto picture=video.decode_mask(bytes))displayedMask=std::move(picture);
            require(bool(displayedMask));
            return displayedMask;
        }
        template<class Consume>
        auto read(const Track& track, unsigned i, const AvifImageInfo& info, bool mask, Consume consume) {
            if(!track.predictive)return consume(key(track.samples[i],info));
            if(i<next){next=0;video=Av1Video{};displayedMask.reset();}
            while(next<i)step(track.samples[next++],mask);
            auto picture=step(track.samples[next++],mask);
            const auto& r=picture->raster;
            require(r.planes[0].width==info.width&&r.planes[0].height==info.height);
            if(picture->grain.apply)return consume(present_av1_picture(*picture));
            return consume(r);
        }
    } colors, masks;
    Image held;
    std::vector<std::uint16_t> heldAlpha;
    unsigned alphaDepth{};
    std::future<Image> pending; // destroyed first, joins before storage goes away

    Image frame(B b, size_t position) {
        const auto i=color.order[position];
        const bool hold=position+1<color.order.size()&&color.order[position+1]==i;
        const bool reuse=position&&color.order[position-1]==i;
        Image out;
        if(reuse)out=hold?held:std::move(held);
        else {
            out=colors.read(color,i,info,false,[&](const Av1NativeRaster& r){
                const auto& s=r.sequence;
                require(s.depth==info.depth&&s.mono==info.mono&&s.sx==info.sx&&s.sy==info.sy);
                const Av1DisplayColor metadata{info.color.primaries,info.color.transfer,info.color.matrix,
                                               unsigned(info.color.full_range)};
                return av1_to_bgra(r,true,0,3,&metadata);
            });
            for (auto &c : profiles)
                if (c.type == fourcc('p', 'r', 'o', 'f') || c.type == fourcc('r', 'I', 'C', 'C')) {
                    heif_icc_to_srgb(out, b, &c, 2, true);
                    break;
                }
            // Cache straight colour before opacity, orientation and cropping.
            if(hold)held=out;
        }
        if(info.alpha){
            const auto m=alpha.order[position];
            const bool keep=position+1<alpha.order.size()&&alpha.order[position+1]==m;
            if(position&&alpha.order[position-1]==m){
                apply_avif_alpha(out,heldAlpha,info.width,info.height,alphaDepth,info.associated);
            }else masks.read(alpha,m,info,true,[&](const Av1NativeRaster& mask){
                require(mask.sequence.mono);
                alphaDepth=mask.sequence.depth;
                std::span<const std::uint16_t> samples=mask.planes[0].samples;
                std::vector<std::uint16_t> expanded;
                if(!mask.sequence.full_range){
                    const int step=1<<(alphaDepth-8),range=219*step,maximum=256*step-1;
                    expanded.reserve(samples.size());
                    for(auto v:samples)
                        expanded.push_back(std::uint16_t((std::clamp(int(v)-16*step,0,range)*maximum+range/2)/range));
                    samples=expanded;
                }
                apply_avif_alpha(out,samples,info.width,info.height,alphaDepth,info.associated);
                if(keep)heldAlpha.assign(samples.begin(),samples.end());
            });
        }
        return apply_avif_transforms(std::move(out), info.transforms);
    }
};
AvifPlayback::AvifPlayback(AvifPlayback &&) noexcept = default;
AvifPlayback &AvifPlayback::operator=(AvifPlayback &&) noexcept = default;
AvifPlayback::~AvifPlayback() = default;

AvifPlayback::AvifPlayback(B b):AvifPlayback(b,nullptr){}
AvifPlayback::AvifPlayback(std::vector<std::uint8_t>&& b):AvifPlayback(B(b),&b){}
AvifPlayback::AvifPlayback(B b,std::vector<std::uint8_t>* owned) {
    auto reader=std::make_unique<Stream>();
    auto& info=reader->info;
    info=inspect_avif_for_display(b);
    const MediaData data(b);
    auto movie=data.movie;
    auto &color = reader->color;
    auto &alpha = reader->alpha;
    auto mvhd = child(movie, "mvhd");
    require(mvhd.empty() || mvhd[0] <= 1);
    auto movieScale = mvhd.empty() ? 0 : get(mvhd, mvhd[0] ? 20 : 12);
    require(mvhd.empty() || movieScale);
    unsigned boxes = 0;
    while (!movie.empty()) {
        auto size = get(movie, 0);
        require(++boxes <= 4096 && size >= 8 && size <= movie.size());
        if (get(movie, 4) == fourcc('t', 'r', 'a', 'k')) {
            auto trak = movie.subspan(8, size - 8), media = child(trak, "mdia");
            auto kind = get(child(media, "hdlr"), 8);
            // Legacy picture tracks can carry an auxiliary reference
            // despite sharing the primary track's handler type.
            if (kind == fourcc('p', 'i', 'c', 't') && child(child(trak, "tref"), "auxl").size() == 4)
                kind = fourcc('a', 'u', 'x', 'v');
            if (kind == fourcc('p', 'i', 'c', 't') || kind == fourcc('v', 'i', 'd', 'e')) {
                require(color.samples.empty());
                color = read_track(trak, media, data,movieScale,false,false,info.alpha);
            } else if (kind == fourcc('a', 'u', 'x', 'v') && info.alpha) {
                require(alpha.samples.empty());
                alpha = read_track(trak, media, data,movieScale,false,false,true);
            }
        }
        movie = movie.subspan(size);
    }
    require(!color.samples.empty() && (!info.alpha || !alpha.samples.empty()));
    require(color.samples.size()>1||alpha.samples.size()>1);
    align_tiles(color,b);
    align_tiles(alpha,b);
    delays_=timeline(color,alpha);
    const auto workSteps=std::max({steps(color),steps(alpha),std::uint64_t(delays_.size())});
    require(workSteps && workSteps<=4096 &&
            std::uint64_t(info.width)*info.height*workSteps<=512ull*1024*1024);
    plays_ = color.plays;
    auto graph = parse_heif_properties(b);
    auto item = parse_avif_item(b, graph, info.primary_id,false,info.base_preview);
    reader->profiles=std::move(item.colors);
    std::uint64_t work = 0;
    for (const auto* track : {&color,&alpha}) for (auto sample : track->samples) {
        work += sample.size();
        require(work <= 256 * 1024 * 1024);
    }
    if (delays_.size()==1) {
        for (size_t i = 0; i < delays_.size(); ++i)
            frames_.push_back(reader->frame(b, i));
        return;
    }
    require(b.size() <= 256 * 1024 * 1024);
    // Validate frame zero before consuming the input. If it fails the
    // caller still owns the original bytes for the poster fallback.
    frames_.push_back(reader->frame(b,0));
    if(owned)reader->storage=std::move(*owned);
    else reader->storage.assign(b.begin(), b.end());
    for (auto track : {&color, &alpha})
        for (auto &sample : track->samples)
            sample = B(reader->storage).subspan(size_t(sample.data() - b.data()), sample.size());
    stream_ = std::move(reader);
    prefetch();
}
void AvifPlayback::prefetch() {
    // Do not occupy a worker for long holds, serial requests or large
    // decoded frames. The synchronous path uses the same reference state.
    if(decode_policy.serial||delays_[current_]>=1000||frames_[0].pixels.size()>(32u<<20))return;
    auto state = stream_.get();
    size_t next = current_ + 1;
    if (next == delays_.size()) {
        if (plays_ && loops_ + 1 >= plays_)
            return;
        next = 0;
    }
    try {
        state->pending = std::async(std::launch::async, [state, next, policy=decode_policy] {
            ScopedDecodePolicy scope(policy);
            return state->frame(state->storage, next);
        });
    } catch (const std::system_error &) { /* synchronous fallback in advance */
    }
}
bool AvifPlayback::advance() {
    if (done_)
        return false;
    if (current_ + 1 == delays_.size()) {
        ++loops_;
        if (plays_ && loops_ >= plays_) {
            done_ = true;
            return false;
        }
        current_ = 0;
    } else
        ++current_;
    if (stream_) {
        try {
            frames_[0] = stream_->pending.valid() ? stream_->pending.get() : stream_->frame(stream_->storage, current_);
            prefetch();
        } catch (...) {
            done_ = true;
            throw;
        }
    }
    return true;
}
} // namespace cpv
