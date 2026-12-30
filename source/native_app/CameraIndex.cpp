// JPEGsnoop. Supplemental camera indexing over the original input handle.
// GPL-2.0-or-later.
#include "CameraIndex.h"
#include "ImageValidation.h"
#include <algorithm>
#include <array>
#include <map>
#include <set>
#include <string>

namespace jpegsnoop::app {
namespace {
using Range = core::ByteRange;
using Reader = core::RandomAccessReader;
using U64 = std::uint64_t;
using Part = CameraPart;
using Reason = codecs::Reason;
using Status = codecs::Status;
constexpr U64 maxRead = 8 * codecs::MiB;
constexpr unsigned maxDirectories = 512, maxEntries = 32768, maxRanges = 65536;
struct Rejection { Reason reason; };
void require(bool ok, Reason why = Reason::MALFORMED_STRUCTURE) {
    if (!ok) throw Rejection{why};
}
void budget(bool ok) { require(ok,Reason::LIMIT_EXCEEDED); }
void supported(bool ok) { require(ok,Reason::UNSUPPORTED_VARIANT); }

class Source {
    Reader& file_;
    std::array<std::uint8_t,4096> cache_{};
    Range loaded_{};
public:
    CameraIndex index;
    const U64 size;
    explicit Source(Reader& input) : file_(input), size(input.Size()) {}
    std::uint8_t byte(U64 at) {
        require(at < size);
        if (at < loaded_.offset || at-loaded_.offset >= loaded_.bytes) {
            const auto begin = at - at % cache_.size();
            const auto n = static_cast<std::size_t>((std::min)(size-begin,U64(cache_.size())));
            budget(n <= maxRead-index.metadataRead);
            const auto result = file_.ReadAt(begin,std::span(cache_).first(n));
            require(result.error==core::IoError::none && result.bytes==n,Reason::RESOURCE_UNAVAILABLE);
            loaded_ = {begin,n};
            index.metadataRead += n;
        }
        return cache_[static_cast<std::size_t>(at-loaded_.offset)];
    }
    U64 number(U64 at,unsigned bytes,bool little=false) {
        require(bytes && bytes<=8 && Range{at,bytes}.Fits(size));
        U64 n = 0;
        for (unsigned i=0; i<bytes; ++i) n=(n<<8)|byte(at+(little ? bytes-i-1 : i));
        return n;
    }
    bool is(U64 at,std::string_view marker) {
        if (!Range{at,marker.size()}.Fits(size)) return false;
        for (char ch:marker) if (byte(at++)!=static_cast<unsigned char>(ch)) return false;
        return true;
    }
    void add(Part kind,std::uint32_t tag,Range range) {
        require(range.bytes && range.Fits(size));
        budget(index.ranges.size()<maxRanges);
        index.extent=(std::max)(index.extent,range.offset+range.bytes);
        index.ranges.push_back({kind,tag,range});
    }
};

struct Field {
    unsigned type = 0, unit = 0;
    U64 count = 0;
    Range value{};
};

unsigned unitSize(unsigned type) {
    switch (type) {
    case 1: case 2: case 6: case 7: return 1;
    case 3: case 8: return 2;
    case 4: case 9: case 11: case 13: return 4;
    case 5: case 10: case 12: case 16: case 17: case 18: return 8;
    default: return 0;
    }
}

class TiffIndex {
    Source& data_;
    bool le_, big_ = false;
    unsigned field_ = 4, count_ = 2;
    std::string maker_;
    bool cfa_ = false, dng_ = false;
    unsigned flags_ = 0;
    std::map<U64,bool> visited_;
    std::size_t edges_ = 0;
    U64 get(U64 pos, unsigned n) { return data_.number(pos,n,le_); }

    U64 value(const Field& f,U64 i=0) {
        supported(f.type==1 || f.type==3 || f.type==4 || f.type==13 || (big_ && (f.type==16 || f.type==18)));
        require(i<f.count);
        return get(f.value.offset+i*f.unit,f.unit);
    }

    void identify(U64 codec) {
        if (codec==34713) flags_|=1;
        if (codec==32767) flags_|=2;
        if (codec==65535) flags_|=4;
        if (codec==32770) flags_|=8;
    }
    std::string_view family() const {
        if (dng_) return "DNG";
        if (!data_.index.family.empty()) return data_.index.family;
        if (flags_&1) return "NEF";
        if (flags_&2) return "ARW";
        if (flags_&4) return "PEF";
        if (flags_&8) return "SRW";
        if (cfa_) {
            if (maker_.contains("NIKON")) return "NEF";
            if (maker_.contains("SONY")) return "ARW";
            if (maker_.contains("PENTAX") || maker_.contains("RICOH")) return "PEF";
            if (maker_.contains("SAMSUNG")) return "SRW";
        }
        return {};
    }
    std::vector<U64> directory(U64 at) {
        auto& index=data_.index;
        require(at>=field_*2);
        budget(index.directories<maxDirectories);
        const U64 n=get(at,count_);
        require(n!=0);
        budget(n<=4096 && n<=maxEntries-index.entries);
        const unsigned step=4+2*field_;
        const auto bytes=count_+n*step+field_;
        data_.add(Part::directory,0,{at,bytes});
        ++index.directories;
        index.entries+=static_cast<unsigned>(n);
        std::map<unsigned,Field> tags;
        for (U64 j=0; j<n; ++j) {
            const auto entry=at+count_+step*j;
            const auto tag=static_cast<unsigned>(get(entry,2));
            Field f;
            f.type=static_cast<unsigned>(get(entry+2,2));
            f.unit=unitSize(f.type);
            supported(f.unit && (big_ || f.type<16));
            f.count=get(entry+4,field_);
            require(f.count<=data_.size/f.unit);
            f.value.bytes=f.count*f.unit;
            const auto pos=entry+4+field_;
            f.value.offset=f.value.bytes<=field_ ? pos : get(pos,field_);
            require(f.value.Fits(data_.size) && tags.emplace(tag,f).second);
            if (f.value.bytes) data_.add(Part::metadata,tag,f.value);
        }
        const auto number=[&](unsigned tag, U64 fallback) {
            const auto it=tags.find(tag);
            if (it==tags.end()) return fallback;
            require(it->second.count==1);
            return value(it->second);
        };
        if (index.directories==1) {
            const auto orientation=number(274,1);
            require(orientation>=1 && orientation<=8);
            index.orientation=static_cast<unsigned>(orientation);
        }
        if (const auto it=tags.find(271); it!=tags.end() && maker_.empty()) {
            const auto f=it->second;
            for (U64 i=0; i<(std::min)(f.value.bytes,U64(128)); ++i) {
                auto c=static_cast<char>(data_.byte(f.value.offset+i));
                if (!c) break;
                maker_+=static_cast<char>(c>='a' && c<='z' ? c-'a'+'A' : c);
            }
        }
        if (const auto it=tags.find(50706); it!=tags.end()) {
            require(it->second.type==1 && it->second.count==4);
            supported(value(it->second)==1);
            dng_=true;
        }
        const auto photo=number(262,0), codec=number(259,1);
        const bool mosaic=photo==32803 || photo==34892;
        cfa_|=mosaic;
        identify(codec);
        const bool rw2=index.family=="RW2";
        const auto segments=[&](unsigned offsetTag,unsigned sizeTag,bool jpeg) {
            if (!tags.contains(offsetTag) && !tags.contains(sizeTag)) return;
            require(tags.contains(offsetTag) && tags.contains(sizeTag));
            const auto& offsets=tags.at(offsetTag);
            const auto& sizes=tags.at(sizeTag);
            require(offsets.count && offsets.count==sizes.count);
            budget(offsets.count<=maxRanges-index.ranges.size());
            for (U64 i=0; i<offsets.count; ++i) {
                const Range span{value(offsets,i),value(sizes,i)};
                require(span.offset>=field_*2 && span.Fits(data_.size));
                const bool ownJpeg=!mosaic && (codec==6 || codec==7) && offsets.count==1 &&
                    !tags.contains(347) && span.bytes>=2 && data_.number(span.offset,2)==0xffd8;
                data_.add(jpeg || ownJpeg ? Part::preview : Part::image,offsetTag,span);
            }
        };
        segments(rw2 && !tags.contains(273) && tags.contains(280) ? 280u : 273u,279,false);
        segments(324,325,false);
        segments(513,514,true);
        if (rw2 && tags.contains(46)) data_.add(Part::preview,46,tags.at(46).value);

        std::vector<U64> children;
        for (auto tag:{330u,34665u,34853u,40965u}) {
            const auto it=tags.find(tag);
            if (it==tags.end()) continue;
            const auto& f=it->second;
            budget(f.count<=4096-edges_);
            edges_+=static_cast<std::size_t>(f.count);
            for (U64 j=0; j<f.count; ++j) if (auto child=value(f,j)) children.push_back(child);
        }
        if (auto next=get(at+bytes-field_,field_)) {
            budget(edges_<4096);
            ++edges_;
            children.push_back(next);
        }
        return children;
    }
public:
    explicit TiffIndex(Source& source) : data_(source), le_(source.is(0,"II")) {}
    void run() {
        const auto magic=get(2,2);
        big_=magic==43;
        auto& index=data_.index;
        if (big_) {
            supported(get(4,2)==8 && !get(6,2));
            count_=field_=8;
        } else if (magic==85) index.family="RW2";
        else if (magic==0x4f52 || magic==0x5352) index.family="ORF";
        else if (magic!=42) throw Rejection{Reason::UNKNOWN_FORMAT};
        else if (data_.is(8,"CR\x02")) index.family="CR2";
        const auto root=get(field_,field_);
        require(root!=0);
        struct Node { U64 position; bool exit; };
        std::vector<Node> pending;
        if (index.family=="CR2") {
            const auto raw=get(12,4);
            if (raw && raw!=root) pending.push_back({raw,false});
        }
        pending.push_back({root,false});
        while (!pending.empty()) {
            const auto node=pending.back();
            pending.pop_back();
            if (node.exit) { visited_.at(node.position)=true; continue; }
            const auto entry=visited_.emplace(node.position,false);
            if (!entry.second) {
                require(entry.first->second);
                ++index.shared;
                continue;
            }
            const auto children=directory(node.position);
            pending.push_back({node.position,true});
            for (auto it=children.rbegin(); it!=children.rend(); ++it) pending.push_back({*it,false});
        }
        index.family=family();
        require(!index.family.empty(),Reason::UNKNOWN_FORMAT);
    }
};

void raf(Source& src) {
    src.index.family="RAF";
    require(src.size>=108);
    src.add(Part::metadata,0,{0,108});
    for (unsigned at:{84u,92u,100u}) {
        const Range item{src.number(at,4),src.number(at+4,4)};
        if (!item.bytes && !item.offset && at!=100) continue;
        require(item.offset>=108 && item.bytes);
        src.add(at==84 ? Part::preview : at==92 ? Part::metadata : Part::image,at,item);
    }
}

constexpr std::uint32_t code(const char (&s)[5]) {
    return (std::uint32_t(s[0])<<24)|(std::uint32_t(s[1])<<16)|(std::uint32_t(s[2])<<8)|std::uint32_t(s[3]);
}
class Cr3Index {
    Source& src_;
    struct Box { std::uint32_t type; Range body; };
    unsigned count_ = 0;
    std::vector<Range> media_, samples_;
    bool movie_ = false;
    Box box(U64& pos, U64 end) {
        budget(++count_<=8192);
        require(pos<=end && end-pos>=8);
        U64 bytes=src_.number(pos,4), head=8;
        const auto type=static_cast<std::uint32_t>(src_.number(pos+4,4));
        if (bytes==1) {
            require(end-pos>=16);
            bytes=src_.number(pos+8,8);
            head=16;
        }
        supported(bytes!=0);
        require(bytes>=head && bytes<=end-pos);
        const Range body{pos+head,bytes-head};
        pos+=bytes;
        return {type,body};
    }
    bool jpegDescription(Range body) {
        require(body.bytes>=8);
        if (src_.number(body.offset+4,4)!=1) return false;
        auto at=body.offset+8;
        const auto entry=box(at,body.offset+body.bytes);
        if (entry.type==code("jpeg")) return true;
        if (entry.type!=code("CRAW") || entry.body.bytes<82) return false;
        at=entry.body.offset+82;
        const auto end=entry.body.offset+entry.body.bytes;
        while (at<end) if (box(at,end).type==code("JPEG")) return true;
        return false;
    }
    void visit(Range region,std::uint32_t parent,unsigned depth) {
        budget(depth<=12);
        auto pos=region.offset;
        const auto end=pos+region.bytes;
        bool jpeg=false, tableSize=false, tableOffset=false;
        Range sample{};
        while (pos<end) {
            const auto begin=pos;
            const auto [type,b]=box(pos,end);
            const auto at=b.offset;
            if (!depth && begin==0) require(type==code("ftyp") && b.bytes>=8 && src_.is(at,"crx "));
            if (!depth && type==code("ftyp")) require(!begin);
            if (!depth && type==code("mdat")) {
                src_.add(Part::media,type,b);
                media_.push_back(b);
                continue;
            }
            if (!depth && type==code("moov")) {
                require(!movie_ && b.bytes);
                movie_=true;
            }
            if (type==code("moov") || type==code("trak") || type==code("mdia") ||
                type==code("minf") || type==code("stbl")) {
                src_.add(Part::directory,type,{begin,pos-begin});
                ++src_.index.directories;
                visit(b,type,depth+1);
                continue;
            }
            if (type==code("uuid")) {
                require(b.bytes>=16);
                // Canon EXIF and preview UUIDs. Other namespaces stay opaque.
                if (src_.is(at,"\x85\xc0\xb6\x87\x82\x0f\x11\xe0\x81\x11\xf4\xce\x46\x2b\x6a\x48")) {
                    visit({at+16,b.bytes-16},type,depth+1);
                } else if (src_.is(at,"\xea\xf4\x2b\x5e\x1c\x98\x4b\x88\xb9\xfb\xb7\xdc\x40\x6e\x4d\x16")) {
                    require(b.bytes>=24);
                    visit({at+24,b.bytes-24},type,depth+1);
                }
            }
            if (parent==code("uuid") && type==code("PRVW")) {
                require(b.bytes>=16);
                const auto length=src_.number(at+12,4);
                require(length && length<=b.bytes-16);
                src_.add(Part::preview,type,{at+16,length});
            }
            if (parent==code("stbl")) {
                if (type==code("stsd")) jpeg=jpegDescription(b);
                if (type==code("co64") || type==code("stco")) {
                    require(!tableOffset && b.bytes>=8);
                    tableOffset=true;
                    const unsigned unit=type==code("co64") ? 8u : 4u;
                    const auto count=src_.number(at+4,4);
                    require(count<=(b.bytes-8)/unit);
                    if (count==1) sample.offset=src_.number(at+8,unit);
                }
                if (type==code("stsz")) {
                    require(!tableSize && b.bytes>=12);
                    tableSize=true;
                    const auto n=src_.number(at+8,4), fixed=src_.number(at+4,4);
                    require(fixed || n<=(b.bytes-12)/4);
                    if (n==1) sample.bytes=fixed ? fixed : src_.number(at+12,4);
                }
            }
            src_.add(Part::metadata,type,{begin,pos-begin});
        }
        if (jpeg) {
            supported(tableOffset && tableSize && sample.bytes && sample.offset);
            samples_.push_back(sample);
        }
    }
public:
    explicit Cr3Index(Source& src) : src_(src) {}
    void run() {
        src_.index.family="CR3";
        visit({0,src_.size},0,0);
        require(movie_ && !media_.empty());
        budget(samples_.size()<=64);
        for (const auto sample:samples_) {
            const auto inside=[&](Range r) {
                return sample.offset>=r.offset && sample.Fits(r.offset+r.bytes);
            };
            require(std::any_of(media_.begin(),media_.end(),inside));
            src_.add(Part::preview,code("stsz"),sample);
        }
        src_.index.entries=count_;
    }
};

class Slice final : public Reader {
    Reader& file_;
    Range part_;
public:
    Slice(Reader& file,Range part) : file_(file),part_(part) {}
    U64 Size() const noexcept override { return part_.bytes; }
    core::ReadResult ReadAt(U64 at,std::span<std::uint8_t> out) override {
        if (!part_.Fits(file_.Size()) || !Range{at,out.size()}.Fits(part_.bytes))
            return {0,core::IoError::invalid_range};
        return file_.ReadAt(part_.offset+at,out);
    }
};
}

CameraIndex IndexCamera(Reader& input) noexcept {
    Source file(input);
    auto& result=file.index;
    try {
        if (file.is(0,"II") || file.is(0,"MM")) TiffIndex(file).run();
        else if (file.is(0,"FUJIFILMCCD-RAW ")) raf(file);
        else if (file.is(4,"ftypcrx ")) Cr3Index(file).run();
        else throw Rejection{Reason::UNKNOWN_FORMAT};
        require(std::any_of(result.ranges.begin(),result.ranges.end(),[](const CameraRange& part) {
            return part.kind==Part::media || part.kind==Part::image;
        }));
        result.status=Status::STRUCTURE_ONLY;
        result.reason=Reason::PARTIAL_IMAGE_COVERAGE;
        return std::move(result);
    } catch (const Rejection& stop) {
        result.reason=stop.reason;
        if (stop.reason==Reason::MALFORMED_STRUCTURE) result.status=Status::DECODE_FAILED;
    } catch (...) {
        result.reason=Reason::RESOURCE_UNAVAILABLE;
    }
    result.ranges.clear();
    result.extent=0;
    return std::move(result);
}

CameraPreview DecodeCameraPreview(Reader& file,const CameraIndex& index) noexcept {
    CameraPreview result;
    if (!index.Indexed() || index.extent>file.Size()) return result;
    try {
        std::set<std::pair<U64,U64>> visited;
        U64 remaining=64*codecs::MiB;
        codecs::Options options;
        options.limits.input_bytes=32*codecs::MiB;
        options.limits.frame_bytes=64*codecs::MiB;
        for (const auto& entry:index.ranges) {
            if (entry.kind!=Part::preview) continue;
            const auto span=entry.source;
            if (result.attempted>=16) break;
            if (span.bytes>remaining || span.bytes>options.limits.input_bytes || !span.Fits(file.Size()) ||
                !visited.emplace(span.offset,span.bytes).second) continue;
            ++result.attempted;
            remaining-=span.bytes;
            Slice slice(file,span);
            auto candidate=ImageValidation::DecodeJpeg(slice,options);
            if (!candidate.evidence.complete()) continue;
            ++result.decoded;
            if (candidate.pixels.size()>result.jpeg.pixels.size()) {
                result.source=span;
                result.jpeg=std::move(candidate);
            }
        }
    } catch (...) { return {}; }
    return result;
}
} // namespace jpegsnoop::app
