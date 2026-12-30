// Strict JPEG 2000 and JPEG XL framing around the pinned viewer. GPL-2.0-or-later.
#include "Still.h"
#include "upstream/j2k.hpp"
#include "upstream/jxl.hpp"
#include "upstream/decode_policy.hpp"
#include <algorithm>
#include <array>
#include <limits>
#include <stdexcept>
#include <utility>

namespace jpegsnoop::media {
namespace {
using namespace codecs;
using View=std::span<const std::uint8_t>;
using Size=std::uint64_t;
using UInt=std::uint32_t;
constexpr Size maxSource=64*MiB;
struct Failure { Status status; Reason reason; };
void check(bool ok) {
    if (!ok) throw Failure{Status::DECODE_FAILED,Reason::MALFORMED_STRUCTURE};
}
void budget(bool ok) {
    if (!ok) throw Failure{Status::CODEC_UNAVAILABLE,Reason::LIMIT_EXCEEDED};
}
void support(bool ok) {
    if (!ok) throw Failure{Status::CODEC_UNAVAILABLE,Reason::UNSUPPORTED_VARIANT};
}
struct Cursor {
    View data;
    View take(Size n) {
        check(n<=data.size());
        auto v=data.first(static_cast<std::size_t>(n));
        data=data.subspan(v.size());
        return v;
    }
    unsigned byte() {return take(1).front();}
    unsigned word() {auto v=take(2);return unsigned(v[0])*256+v[1];}
    UInt dword() {
        auto v=take(4);
        return (UInt(v[0])<<24)|(UInt(v[1])<<16)|(UInt(v[2])<<8)|v[3];
    }
    View box(UInt& tag) {
        const auto room=data.size();
        Size n=dword();
        tag=dword();
        if (!n) n=room;
        else if (n==1) {
            const Size hi=dword();
            n=(hi<<32)|dword();
        }
        const auto header=room-data.size();
        check(n>=header && n<=room);
        return take(n-header);
    }
};
Kind identify(View bytes) {
    if (cpv::has_jxl_signature(bytes)) return Kind::jxl;
    if (cpv::has_j2k_signature(bytes)) return bytes.front()==255 ? Kind::j2k : Kind::jp2;
    return Kind::unknown;
}

void decodeJxl(Still& out,View input,const Options& options,bool capture) {
    auto& r=out.evidence;
    auto& c=r.coverage;
    if (input.front()==255) {
        out.fragments.push_back({0,input.size()});
    } else {
        Cursor container{input};
        bool complete=false;
        while (!container.data.empty()) {
            budget(++out.boxes<=65535);
            UInt tag;
            auto body=container.box(tag);
            if (tag==0x6a786c63) {
                check(!complete && out.fragments.empty() && !body.empty());
                complete=true;
            } else if (tag==0x6a786c70) {
                check(!complete && body.size()>4);
                Cursor part{body};
                const auto seq=part.dword();
                check((seq&0x7fffffff)==out.fragments.size());
                complete=(seq>>31)!=0;
                body=part.data;
            } else continue;
            out.fragments.push_back({static_cast<Size>(body.data()-input.data()),body.size()});
        }
        check(complete && !out.fragments.empty());
    }
    out.offset=out.fragments.front().offset;
    for (auto part:out.fragments) out.length+=part.length;
    out.parts=static_cast<unsigned>(out.fragments.size());
    cpv::ScopedDecodePolicy serial({true,false,false});
    const auto info=cpv::jxl_info(input);
    check(info.width && info.height && info.frames && info.orientation>=1 && info.orientation<=8);
    r.inspection=Inspection::FRAMING;
    r.width=info.width;r.height=info.height;
    if (info.orientation>=5) std::swap(r.width,r.height);
    out.components=(info.gray ? 1u : 3u)+info.extras;
    out.depth=info.depth;out.modular=info.modular;out.animated=info.animated;
    out.orientation=info.orientation;out.loops=info.loops;out.alpha=info.alpha;
    c.container_extent_known=true;c.container_bytes=input.size();c.expected_frames=info.frames;
    const Size pixels=Size(r.width)*r.height;
    const Size work=(std::min)(options.limits.composited_bytes,Limits{}.composited_bytes);
    budget(info.frames<=(std::min)(options.limits.frames,Limits{}.frames) &&
           pixels<=(std::min)(options.limits.frame_bytes,Limits{}.frame_bytes)/4 &&
           pixels<=work/4/info.frames && info.work<=work/4);
    if (capture) budget(pixels<=(std::min)(options.limits.retained_animation_bytes,
                                          Limits{}.retained_animation_bytes)/4/info.frames);
    if (!options.decode_pixels || info.previewW || info.previewH) {
        c.untraversed_image_graph=info.previewW || info.previewH;
        r.status=Status::STRUCTURE_ONLY;
        r.reason=options.decode_pixels ? Reason::PARTIAL_IMAGE_COVERAGE : Reason::STRUCTURE_REQUESTED;
        return;
    }
    r.decode_attempted=true;
    cpv::JxlPlayback playback(input);
    check(playback.count()==info.frames);
    Size hash=14695981039346656037ull;
    auto add=[&](std::uint8_t value){hash=(hash^value)*1099511628211ull;};
    // Publish only after the last display frame has succeeded. Do not count
    // internal reference frames or repeated loops as additional canvases.
    std::vector<std::uint8_t> first,all;
    std::vector<UInt> delays;
    for (unsigned index=0;index<info.frames;++index) {
        if (index) check(playback.advance());
        const auto& image=playback.image();
        check(playback.index()==index && image.width==r.width && image.height==r.height &&
              image.pixels.size()==pixels*4);
        for (auto d:{r.width,r.height})
            for (unsigned j=0;j<32;j+=8) add(static_cast<std::uint8_t>(d>>j));
        for (auto b:image.pixels) add(b);
        if (!index) first=image.pixels;
        if (capture) all.insert(all.end(),image.pixels.begin(),image.pixels.end());
        if (info.animated) delays.push_back(playback.delay_ms());
    }
    out.pixels=std::move(first);out.canvases=std::move(all);out.delays=std::move(delays);
    r.canvas_digest=r.rectangle_digest=hash;
    r.composited_pixel_bytes=r.decoded_pixel_bytes=pixels*4*info.frames;
    c.frame_count_known=true;c.decoded_frames=c.composited_frames=info.frames;
    r.status=Status::FULL_DECODE;r.reason=Reason::NONE;
}

struct Jpeg2000 {
    Still& out;
    Result& r;
    View input;
    const Options& options;
    bool more=false;
    unsigned width=0,height=0,components=0,bits=0;
    void header(Cursor inner) {
        bool seen=false;
        while (!inner.data.empty()) {
            budget(++out.boxes<=1024);
            UInt tag;
            Cursor body{inner.box(tag)};
            if (!seen) {
                check(tag==0x69686472 && body.data.size()==14);
                seen=true;
                height=body.dword();width=body.dword();components=body.word();
                bits=body.byte();
                check(width && height && components && body.byte()==7);
                check(body.byte()<=1 && body.byte()<=1);
            } else if (tag==0x69686472) check(false);
            else if (tag==0x62706363) check(bits==255 && body.data.size()==components);
        }
        check(seen);
    }
    View boxed() {
        Cursor root{input};
        View stream;
        bool type=false;
        while (!root.data.empty()) {
            budget(++out.boxes<=1024);
            UInt tag;
            Cursor content{root.box(tag)};
            if (out.boxes==1) check(tag==0x6a502020);
            else if (!type) {
                check(tag==0x66747970 && content.data.size()>=8 && content.data.size()%4==0);
                type=true;
                const auto brand=content.dword();
                content.dword();
                bool known=brand==0x6a703220;
                while (!content.data.empty()) if (content.dword()==0x6a703220) known=true;
                support(known);
            } else if (tag==0x6a703268) {
                check(!width && stream.empty());
                header(content);
            } else if (tag==0x6a703263) {
                check(width && !content.data.empty());
                if (!stream.empty()) more=true;
                else stream=content.data;
            } else if (tag==0x6a502020 || tag==0x66747970 || tag==0x6a706c68 || tag==0x6a706368)
                more=true;
        }
        check(type && !stream.empty());
        return stream;
    }
    void geometry(Cursor s) {
        check(!out.components);
        s.word();
        const UInt w=s.dword(),h=s.dword(),x=s.dword(),y=s.dword();
        const UInt tw=s.dword(),th=s.dword(),tx=s.dword(),ty=s.dword();
        check(w>x && h>y && tw && th && tx<=x && ty<=y);
        support(!x && !y && !tx && !ty);
        r.width=w;r.height=h;
        const auto count=s.word();
        check(count && s.data.size()==3u*count);
        support(count<=4);
        if (width) check(w==width && h==height && components==count);
        for (unsigned i=0;i<count;++i) {
            const auto descriptor=s.byte(),sx=s.byte(),sy=s.byte();
            check(sx && sy);
            if (width && bits!=255) check(bits==descriptor);
            const auto depth=1+(descriptor&127u);
            if (i) support(out.depth==depth);
            else out.depth=depth;
        }
        out.components=count;
        const Size tiles=(Size(w-1)/tw+1)*(Size(h-1)/th+1);
        budget(tiles<=65536 && w<=32768 && h<=32768);
        out.tiles=static_cast<unsigned>(tiles);
        budget(Size(w)*h<=(std::min)({options.limits.frame_bytes,Limits{}.frame_bytes,
                                      options.limits.composited_bytes,Limits{}.composited_bytes})/4);
    }
    void coding(Cursor c) {
        check(!out.layers);
        c.byte();
        out.order=c.byte();out.layers=c.word();
        const auto mct=c.byte();
        out.levels=c.byte();
        c.take(3);
        const auto transform=c.byte();
        check(out.order<5 && out.layers && transform<=1);
        out.reversible=transform==1;
        out.transformed=mct==1;
    }
    void run() {
        auto stream=out.kind==Kind::jp2 ? boxed() : input;
        out.offset=static_cast<Size>(stream.data()-input.data());
        Cursor s{stream};
        check(s.word()==0xff4f);
        std::vector<unsigned> counts,totals;
        unsigned markers=0;
        for (;;) {
            budget(++markers<=131072);
            const auto marker=s.word();
            if (marker==0xffd9) break;
            check(marker>=0xff00 && marker!=0xff4f && marker!=0xff93);
            auto n=s.word();
            check(n>=2);
            Cursor segment{s.take(n-2)};
            if (markers==1) check(marker==0xff51);
            if (marker==0xff90) {
                check(n==10 && out.tiles && out.layers);
                if (counts.empty()) { counts.resize(out.tiles);totals.resize(out.tiles); }
                auto idx=segment.word(),size=segment.dword();
                const auto number=segment.byte(),declared=segment.byte();
                check(idx<out.tiles && number==counts[idx] && (!declared || declared>number));
                if (declared && totals[idx]) check(declared==totals[idx]);
                if (declared) totals[idx]=declared;
                ++counts[idx];++out.parts;
                if (size) { check(size>=14);s.take(size-12); }
                else { check(s.data.size()>=4);s.take(s.data.size()-2); }
            } else {
                check(!out.parts);
                if (marker==0xff51) geometry(segment);
                if (marker==0xff52) coding(segment);
            }
        }
        check(out.parts && counts.size()==out.tiles);
        for (std::size_t i=0;i<counts.size();++i) check(counts[i] && (!totals[i] || totals[i]==counts[i]));
        out.length=stream.size()-s.data.size();
        auto& c=r.coverage;
        c.container_extent_known=true;
        c.container_bytes=out.kind==Kind::jp2 ? input.size() : out.length;
        c.unexamined_trailing_bytes=!s.data.empty();
        c.untraversed_image_graph=more;
        c.expected_frames=1;
        r.inspection=Inspection::FRAMING;
        const auto headerInfo=cpv::j2k_info(input);
        check(headerInfo.width==r.width && headerInfo.height==r.height && headerInfo.precision==out.depth);
        out.highThroughput=headerInfo.highThroughput;
        out.indexed=headerInfo.indexed;
        if (more || !s.data.empty() || !options.decode_pixels) {
            r.status=Status::STRUCTURE_ONLY;
            r.reason=options.decode_pixels ? Reason::PARTIAL_IMAGE_COVERAGE : Reason::STRUCTURE_REQUESTED;
            return;
        }
        budget(options.limits.frames>0);
        r.decode_attempted=true;
        cpv::ScopedDecodePolicy serial({true,false,false});
        auto image=cpv::decode_j2k(input);
        check(image.width==r.width && image.height==r.height && image.pixels.size()==Size(r.width)*r.height*4);
        Size hash=14695981039346656037ull;
        auto add=[&](std::uint8_t value){hash=(hash^value)*1099511628211ull;};
        for (auto d:{r.width,r.height})
            for (unsigned j=0;j<32;j+=8) add(static_cast<std::uint8_t>(d>>j));
        for (auto b:image.pixels) add(b);
        r.canvas_digest=r.rectangle_digest=hash;
        r.composited_pixel_bytes=r.decoded_pixel_bytes=image.pixels.size();
        out.pixels=std::move(image.pixels);
        c.frame_count_known=true;c.decoded_frames=c.composited_frames=1;
        r.status=Status::FULL_DECODE;r.reason=Reason::NONE;
    }
};
}

Still DecodeStill(View bytes,Options options,bool capture) noexcept {
    Still out;
    auto& r=out.evidence;
    r.coverage.supplied_bytes=bytes.size();
    out.kind=identify(bytes);
    if (out.kind==Kind::unknown) return out;
    try {
        budget(bytes.size()<=(std::min)(options.limits.input_bytes,maxSource));
        if (out.kind==Kind::jxl) decodeJxl(out,bytes,options,capture);
        else Jpeg2000{out,r,bytes,options}.run();
    } catch (const Failure& f) {
        r.status=f.status;r.reason=f.reason;
    } catch (const std::bad_alloc&) {
        r.reason=Reason::RESOURCE_UNAVAILABLE;
    } catch (const std::exception& e) {
        r.reason=Reason::UPSTREAM_REJECTION_UNCLASSIFIED;
        try {out.diagnostic=e.what();} catch (...) {}
    } catch (...) {
        r.reason=Reason::UPSTREAM_REJECTION_UNCLASSIFIED;
    }
    return out;
}
Still DecodeStill(core::RandomAccessReader& file,Options options) noexcept {
    Still out;
    auto& evidence=out.evidence;
    const auto size=file.Size();
    evidence.coverage.supplied_bytes=size;
    try {
        std::array<std::uint8_t,24> prefix{};
        auto header=std::span(prefix).first(static_cast<std::size_t>((std::min)(size,Size(prefix.size()))));
        if (header.empty()) return out;
        const auto peek=file.ReadAt(0,header);
        if (peek.bytes!=header.size() || peek.error!=core::IoError::none) throw std::runtime_error("Read");
        out.kind=identify(header);
        if (out.kind==Kind::unknown) return out;
        if (size>(std::min)(options.limits.input_bytes,maxSource)) {
            evidence.reason=Reason::LIMIT_EXCEEDED;
            return out;
        }
        std::vector<std::uint8_t> data(static_cast<std::size_t>(size));
        const auto read=file.ReadAt(0,data);
        if (read.bytes!=size || read.error!=core::IoError::none ||
            !std::equal(header.begin(),header.end(),data.begin())) throw std::runtime_error("Read");
        return DecodeStill(data,options);
    } catch (...) {
        evidence.reason=Reason::RESOURCE_UNAVAILABLE;
        return out;
    }
}
}
