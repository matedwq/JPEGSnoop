#pragma once
#include "avif_container.hpp"
#include <algorithm>
#include <string_view>
namespace cpv::bmff_track {
using B = std::span<const std::uint8_t>;
inline void require(bool ok) {
    if (!ok)
        throw AvifUnsupported("AVIF invalid or unsupported sample track");
}
inline unsigned get(B b, size_t p) {
    require(p <= b.size() && b.size() - p >= 4);
    return fourcc(char(b[p]), char(b[p + 1]), char(b[p + 2]), char(b[p + 3]));
}
inline std::uint64_t wide(B b, size_t p) {
    return (std::uint64_t(get(b, p)) << 32) | get(b, p + 4);
}
inline B child(B b, std::string_view type) {
    unsigned count = 0;
    B found;
    while (!b.empty()) {
        auto n = get(b, 0);
        require(n >= 8 && n <= b.size() && ++count <= 4096);
        if (get(b, 4) == fourcc(type[0], type[1], type[2], type[3])) {
            require(!found.data());
            found = b.subspan(8, n - 8);
        }
        b = b.subspan(n);
    }
    return found;
}
struct Track {
    bool predictive{},reordered{};
    std::vector<B> samples;
    std::vector<unsigned> delays,order;
    std::uint64_t plays{1}; // zero means indefinite
};
// Top-level media boxes need not be contiguous. A sample must fit in
// exactly one payload, even when its offset is supplied by a fragment.
struct MediaData {
    B file,movie;
    std::vector<BmffBox> media,fragments;
    explicit MediaData(B b):file(b){
        for(const auto& box:parse_bmff(b).top){
            if(box.type==fourcc('m','d','a','t'))media.push_back(box);
            if(box.type==fourcc('m','o','o','f'))fragments.push_back(box);
            if(box.type==fourcc('m','o','o','v')){
                require(!movie.data());
                movie=b.subspan(box.payload_offset,box.payload_size);
            }
        }
        require(!movie.empty()&&!media.empty()&&fragments.size()<=1024);
    }
    B sample(std::uint64_t offset,unsigned length)const{
        auto it=std::upper_bound(media.begin(),media.end(),offset,
            [](auto pos,const BmffBox& box){return pos<box.payload_offset;});
        require(it!=media.begin()&&length);
        const auto& box=*--it;
        const auto end=box.payload_offset+box.payload_size;
        require(offset<=end&&length<=end-offset);
        return file.subspan(std::size_t(offset),length);
    }
};
// Count nested boxes across all fragments. Support one explicit-offset
// run per track fragment and contiguous, presentation-ordered timestamps.
inline Track read_fragments(const MediaData& data,B trak,unsigned scale,bool auxiliary){
    auto tkhd=child(trak,"tkhd");
    require(!tkhd.empty()&&tkhd.front()<=1&&!child(trak,"edts").data());
    const auto id=get(tkhd,tkhd.front()?20:12);
    require(id!=0);
    unsigned boxes=0;
    auto take=[&](B& list){
        const auto size=get(list,0);
        require(size>=8&&size<=list.size()&&++boxes<=8192);
        auto box=list.first(size);list=list.subspan(size);return box;
    };
    B defaults;
    auto mvex=child(data.movie,"mvex");
    while(!mvex.empty()){
        auto box=take(mvex);
        if(get(box,4)==fourcc('t','r','e','x')&&get(box,12)==id){
            require(defaults.empty()&&box.size()==32&&get(box,8)==0);
            defaults=box.subspan(8);
        }
    }
    require(!defaults.empty()&&get(defaults,8)==1);
    Track result;
    std::uint64_t ticks=0,previous=0;
    for(const auto& moof:data.fragments){
        auto list=data.file.subspan(moof.payload_offset,moof.payload_size);
        while(!list.empty()){
            auto box=take(list);
            if(get(box,4)!=fourcc('t','r','a','f'))continue;
            const auto traf=box.subspan(8),header=child(traf,"tfhd");
            if(get(header,4)!=id)continue;
            const unsigned flags=get(header,0);
            require((flags&~0x2003bu)==0&&((flags&0x20001)==1||(flags&0x20001)==0x20000));
            std::size_t at=8;
            std::uint64_t base=moof.offset;
            if(flags&1){base=wide(header,at);at+=8;}
            if(flags&2){require(get(header,at)==1);at+=4;}
            auto field=[&](unsigned bit,unsigned pos){
                if(!(flags&bit))return get(defaults,pos);
                auto value=get(header,at);at+=4;return value;
            };
            const auto duration=field(8,12),size=field(16,16),sampleFlags=field(32,20);
            require(at==header.size());
            auto time=child(traf,"tfdt");
            if(time.data()){
                const auto version=get(time,0);
                require(version==0||version==0x1000000);
                require((version?wide(time,4):get(time,4))==ticks);
            }
            const auto run=child(traf,"trun");
            const auto options=get(run,0),count=get(run,4);
            require(!(options&~0x1000f05u)&&(options&1)&&!(options&4&&options&1024));
            require(count&&count<=1024-result.samples.size());
            const auto delta=get(run,8);
            require(delta<=INT32_MAX&&base<=data.file.size());
            auto offset=base+delta;
            at=12;
            auto word=[&](){auto value=get(run,at);at+=4;return value;};
            const auto first=(options&4)?word():sampleFlags;
            for(unsigned i=0;i<count;++i){
                const auto dt=(options&256)?word():duration;
                const auto len=(options&512)?word():size;
                const auto sf=(options&1024)?word():(i?sampleFlags:first);
                if(options&2048)require(word()==0);
                require(dt&&(!result.samples.empty()||!(sf&0x10000)));
                result.predictive|=(sf&0x10000)!=0;
                result.order.push_back(unsigned(result.samples.size()));
                result.samples.push_back(data.sample(offset,len));
                offset+=len;ticks+=dt;
                const auto ms=(ticks*1000+scale/2)/scale;
                require(ms-previous<=3600000);
                result.delays.push_back(std::max(1u,unsigned(ms-previous)));
                previous=ms;
            }
            require(at==run.size());
        }
    }
    require(result.samples.size()>=(auxiliary?1u:2u));
    return result;
}
// AVIS and HEVC image tracks in presentation order. Sync indices are one-based.
inline Track read_track(B trak, B media, const MediaData& data,unsigned movieScale,bool hevc=false,bool poster=false,bool allowSingle=false) {
    Track track;
    auto mdhd = child(media, "mdhd");
    require(!mdhd.empty() && mdhd[0] <= 1);
    auto scale = get(mdhd, mdhd[0] ? 20 : 12);
    require(scale != 0);
    auto elst = child(child(trak, "edts"), "elst");
    struct Edit {std::uint64_t start,length;unsigned rate=65536;bool reverse=false;};
    unsigned lead=0;
    std::uint64_t playLength=0;
    std::vector<Edit> edits;
    if (!elst.empty()&&!poster) {
        unsigned count = get(elst, 4);
        require(elst[0] <= 1 && count && count <= 256);
        bool wideFields = elst[0] != 0;
        unsigned field = wideFields ? 8 : 4;
        std::uint64_t segment = 0;
        for (unsigned i = 0; i < count; ++i) {
            unsigned offset = 8 + i * (field * 2 + 4);
            auto length = wideFields ? wide(elst, offset) : get(elst, offset);
            auto start = wideFields ? wide(elst, offset + field) : get(elst, offset + field);
            const auto code=get(elst,offset+2*field);
            const bool reverse=hevc&&code==0xffff0000u;
            const unsigned rate=reverse?65536:code;
            require(length && length <= UINT64_MAX - segment && rate>=4096 && rate<=16*65536);
            segment += length;
            if (hevc && !i && start==(wideFields?UINT64_MAX:UINT32_MAX)) {
                // The viewer holds the initial image through a leading empty edit.
                require(movieScale && count>1 && code==65536 && length<=3600ull*movieScale);
                lead=unsigned((length*1000+movieScale/2)/movieScale);
                continue;
            }
            require(start <= (wideFields ? std::uint64_t(INT64_MAX) : INT32_MAX));
            // Media timestamps and movie durations have different scales.
            // Keep the usual complete, zero-origin track when mvhd is absent.
            if (!movieScale) {
                require(!start && count == 1 && rate==65536);
                continue;
            }
            require(length <= (UINT64_MAX - movieScale / 2) / scale);
            auto ticks = (length * scale + movieScale / 2) / movieScale;
            if(rate!=65536){
                require(ticks <= (UINT64_MAX-32768)/rate);
                ticks=(ticks*rate+32768)/65536;
            }
            require(ticks && ticks <= UINT64_MAX - start);
            edits.push_back({start,ticks,rate,reverse});
        }
        if (elst[3] & 1) {
            auto tkhd = child(trak, "tkhd");
            require(!tkhd.empty() && tkhd[0] <= 1);
            const auto duration = tkhd[0] ? wide(tkhd, 28) : get(tkhd, 20);
            if (duration == (tkhd[0] ? UINT64_MAX : UINT32_MAX) || duration == INT64_MAX)
                track.plays = 0;
            else {
                if (hevc && duration && duration % segment) {
                    // A finite looping edit can finish partway through its last play.
                    require(movieScale && duration<=3600ull*movieScale && duration/segment<1024);
                    playLength=(duration*1000+movieScale/2)/movieScale;
                    require(playLength>0);
                } else {
                    require(duration && duration % segment == 0);
                    track.plays = duration / segment;
                }
            }
        }
    }
    auto table = child(child(media, "minf"), "stbl");
    const auto composition=child(table,"ctts");
    auto desc = child(table, "stsd");
    require(get(desc, 4) == 1 && get(desc, 12) == (hevc?fourcc('h','v','c','1'):fourcc('a', 'v', '0', '1')));
    if(!data.fragments.empty()){
        const auto sizes=child(table,"stsz");
        require(get(sizes,8)==0&&!composition.data()&&!child(table,"stz2").data());
        return read_fragments(data,trak,scale,allowSingle);
    }
    auto sizes = child(table, "stsz"), times = child(table, "stts"), sync = child(table, "stss");
    const auto compact=child(table,"stz2");
    require(bool(compact.data())!=bool(sizes.data()));
    const auto n=get(compact.data()?compact:sizes,8);
    require(n >= (hevc||allowSingle?1u:2u) && n <= 1024);
    unsigned fixed=0,field=0;
    if(compact.data()){
        field=get(compact,4);
        require(get(compact,0)==0&&(field==4||field==8||field==16)&&
                compact.size()==12+(n*field+7)/8);
    }else fixed=get(sizes,4);
    std::vector<std::int64_t> shifts(n);
    if(composition.data()){
        const auto runs=get(composition,4);
        require(composition[0]<=1&&runs<=n&&composition.size()==8+8*runs);
        unsigned total=0;
        for(unsigned i=0;i<runs;++i){
            const auto count=get(composition,8+8*i);
            require(count&&count<=n-total);
            const auto offset=get(composition,12+8*i);
            std::fill_n(shifts.begin()+total,count,composition[0]?std::int64_t(std::int32_t(offset)):std::int64_t(offset));
            total+=count;
            if(offset){
                // AVIS can also reorder independently coded samples. For AV1
                // the sync table determines whether to retain decoder state.
                track.reordered=true;
                if(hevc)track.predictive=true;
            }
        }
        require(total==n);
    }
    if (sync.data()) {
        const auto count = get(sync, 4);
        require(count && count <= n && get(sync, 8) == 1);
        unsigned last = 0;
        for (unsigned i = 0; i < count; ++i) {
            const auto index = get(sync, 8 + 4 * i);
            require(index > last && index <= n);
            last = index;
        }
        track.predictive |= count < n;
    }
    auto entries = get(times, 4);
    require(entries <= n);
    std::vector<std::uint64_t> starts{0};
    for (unsigned i = 0; i < entries; ++i) {
        unsigned count = get(times, 8 + i * 8), delta = get(times, 12 + i * 8);
        require(count && delta && count <= n + 1 - starts.size());
        for (unsigned j = 0; j < count; ++j)
            starts.push_back(starts.back() + delta);
    }
    require(starts.size() == n + 1);
    std::vector<unsigned> display(n);
    for(unsigned i=0;i<n;++i)display[i]=i;
    if(track.reordered&&!poster){
        // Decode dependencies in storage order. Apply edits and durations
        // only after sorting a contiguous composition timeline.
        auto pts=[&](unsigned i){return std::int64_t(starts[i])+shifts[i];};
        // The reserved signed composition offset marks a decode-only sample.
        if(hevc) std::erase_if(display,[&](unsigned i){return shifts[i]==INT32_MIN;});
        require(!display.empty());
        std::ranges::sort(display,{},pts);
        require(pts(display.front())>=0);
        std::vector<std::uint64_t> ordered{std::uint64_t(pts(display.front()))};
        for(unsigned i:display){
            require(pts(i)==std::int64_t(ordered.back()));
            ordered.push_back(ordered.back()+(starts[i+1]-starts[i]));
        }
        starts.swap(ordered);
    }
    if (edits.empty())
        edits.push_back({starts.front(), starts.back()-starts.front()});
    std::uint64_t previous = 0;
    for (auto edit : edits) {
        require(edit.start < starts.back());
        std::uint64_t time=0;
        const auto origin=previous;
        for (unsigned step=0; step<display.size(); ++step) {
            const unsigned j=edit.reverse?unsigned(display.size())-step-1:step;
            auto begin = std::max(edit.start, starts[j]);
            auto end = std::min(edit.start + edit.length, starts[j + 1]);
            if (begin >= end)
                continue;
            require(track.order.size() < 1024);
            time += end - begin;
            auto ms = origin + std::uint64_t(double(time)*65536000.0/(double(scale)*edit.rate)+.5);
            require(ms - previous <= 3600000);
            track.order.push_back(display[j]);
            track.delays.push_back(std::max(1u, unsigned(ms - previous)));
            previous = ms;
        }
    }
    require(!track.order.empty() && track.delays.front()<=3600000-lead);
    track.delays.front()+=lead;
    if(playLength){
        auto indices=std::move(track.order), delays=std::move(track.delays);
        track.order.clear();
        track.delays.clear();
        for(unsigned i=0;playLength;i=(i+1)%unsigned(indices.size())){
            require(track.order.size()<1024);
            unsigned ms=unsigned(std::min<std::uint64_t>(delays[i],playLength));
            track.order.push_back(indices[i]);
            track.delays.push_back(ms);
            playLength-=ms;
        }
        track.plays=1;
    }
    auto map = child(table, "stsc"), offsets = child(table, "stco");
    auto co64 = child(table, "co64");
    require(bool(co64.data()) != bool(offsets.data()));
    if (co64.data())
        offsets = co64;
    unsigned chunks = get(offsets, 4), runs = get(map, 4);
    require(chunks && chunks <= n && runs && runs <= chunks && get(map, 8) == 1);
    unsigned run = 0;
    for (unsigned j = 1; j <= chunks; ++j) {
        if (run + 1 < runs && get(map, 20 + run * 12) == j)
            ++run;
        unsigned count = get(map, 12 + run * 12);
        require(get(map, 16 + run * 12) == 1 && count && count <= n - track.samples.size());
        size_t off = co64.data() ? wide(offsets, j * 8) : get(offsets, 4 + j * 4);
        for (unsigned k = 0; k < count; ++k) {
            const auto i=track.samples.size();
            unsigned len=fixed;
            if(field==4)len=(compact[12+i/2]>>(i%2?0:4))&15u;
            else if(field==8)len=compact[12+i];
            else if(field==16)len=compact[12+i*2]*256u+compact[13+i*2];
            else if(!len)len=get(sizes,12+4*i);
            track.samples.push_back(data.sample(off,len));
            off += len;
        }
    }
    require(run + 1 == runs && track.samples.size() == n);
    return track;
}
}
