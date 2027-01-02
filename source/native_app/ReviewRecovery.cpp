// Conservative recovery of review copies and embedded Windows resources.
// GPL-2.0-or-later.
#include "ReviewRecovery.h"
#include "Admission.h"
#include "NativePaths.h"
#include "ValidationEvidence.h"
#include "../ExportSizeRange.h"
#include "../native_codecs/Webp.h"
#include "../native_codecs/upstream/gif.hpp"
#include <algorithm>
#include <array>
#include <cstring>
#include <span>

namespace jpegsnoop::app::review {
namespace {
namespace io=safeexport::detail;
using Byte=std::uint8_t;
using Buffer=std::vector<Byte>;
using View=std::span<const Byte>;
using codecs::MiB;
constexpr Size inputLimit=16*MiB;
constexpr Size pixelLimit=8*MiB;
constexpr admission::Charge charge{320*MiB,128*MiB};
unsigned get(View b,std::size_t p,unsigned n=2) {
    unsigned v=0;
    for (unsigned i=0;i<n;++i) v|=unsigned(b[p+i])<<(8*i);
    return v;
}
void set(Buffer& b,std::size_t p,unsigned v,unsigned n=4) {
    for (unsigned i=0;i<n;++i) b[p+i]=static_cast<Byte>(v>>(8*i));
}
bool tag(View data,std::size_t at,const char* name) {
    return at<=data.size() && data.size()-at>=4 && !std::memcmp(data.data()+at,name,4);
}
bool read(FILE* f,Size offset,std::span<Byte> dst) {
    return io::Seek(f,offset) && std::fread(dst.data(),1,dst.size(),f)==dst.size();
}
bool load(const std::wstring& path,Size size,Buffer& data) {
    auto file=io::OpenRead(io::NativePath(path));
    Size n=0;
    if (!file || !io::Size(file.get(),n) || n!=size) return false;
    data.resize(static_cast<std::size_t>(size));
    return read(file.get(),0,data) && io::Size(file.get(),n) && n==size;
}
codecs::Options profile() {
    codecs::Options o;
    o.limits.input_bytes=inputLimit+1024;
    o.limits.frame_bytes=4*pixelLimit;
    o.limits.retained_animation_bytes=32*MiB;
    o.limits.composited_bytes=64*MiB;
    o.limits.frames=256;
    return o;
}
bool proof(const codecs::Result& r,codecs::Format type,unsigned w,unsigned h,unsigned frames) {
    return r.format==type && HasCompletePixelEvidence(r) && r.coverage.container_extent_known &&
        r.width==w && r.height==h && r.coverage.decoded_frames==frames;
}
Result failure() {
    Result result;
    result.state=State::ioError;
    return result;
}

// Check bytes and pixels on a closed private file before a no-replace move.
// A digest is only an index. Even under contention reuse requires a complete
// byte comparison with the previously validated on-disk resource.
template<class Check>
Result publish(const Buffer& data,const std::wstring& requested,Range range,Result r,
               Check check,Index* index=nullptr) {
    if (modernexport::OutsideRange(data.size(),range.minimum,range.maximum)) {
        r.state=State::outside;
        return r;
    }
    std::unique_lock<std::mutex> lock;
    std::vector<std::wstring>* bucket=nullptr;
    Buffer actual;
    if (index) {
        Size hash=14695981039346656037ULL;
        for (auto v:data) hash=(hash^v)*1099511628211ULL;
        // Identical candidates always serialize through the same shard,
        // including disk re-read, validation and no-replace publication.
        auto& shard=index->shards[(hash^(hash>>32))%index->shards.size()];
        lock=std::unique_lock(shard.guard);
        auto found=shard.entries.find({data.size(),hash});
        if (found!=shard.entries.end()) {
            for (const auto& file:found->second) {
                if (load(file,data.size(),actual) && actual==data) {
                    r.path=file;
                    r.state=State::reused;
                    return r;
                }
            }
        }
        // Do not retain entries for rejected probes.
        if (!check(data)) return r;
        bucket=&shard.entries[{data.size(),hash}];
    }
    const auto target=io::FitComponentName(requested);
    std::error_code ec;
    std::filesystem::create_directories(FilePath(target).parent_path(),ec);
    if (ec) return failure();
    std::wstring temp;
    io::TemporaryCleanup cleanup(temp);
    io::File file(nullptr,&std::fclose);
    for (unsigned attempt=0;attempt<1024;++attempt) {
        temp=io::ShortTemporaryName(target,attempt);
        int error=0;
        file=io::OpenNew(temp,error);
        if (file) { cleanup.owned=true; break; }
        if (error!=EEXIST) return failure();
    }
    if (!file || std::fwrite(data.data(),1,data.size(),file.get())!=data.size() ||
        std::fflush(file.get()) || std::fclose(file.release())) return failure();
    if (!load(temp,data.size(),actual) || actual!=data) return failure();
    if (!check(actual)) return r;
    for (unsigned i=0;i<1000000;++i) {
        auto path=io::CandidateName(target,i);
        bool exists=false;
        if (io::Publish(temp,path,exists)) {
            cleanup.owned=false;
            r.path=std::move(path);
            r.state=State::saved;
            if (bucket) bucket->push_back(r.path);
            return r;
        }
        if (!exists) break;
    }
    return failure();
}

// Only absent metadata bits may be cleared. Never infer a missing image,
// animation control or frame from the declared VP8X flags.
bool correctFeatures(Buffer& bytes) {
    if (bytes.size()<38 || !tag(bytes,0,"RIFF") || !tag(bytes,8,"WEBP") ||
        !tag(bytes,12,"VP8X") || get(bytes,16,4)!=10) return false;
    unsigned absent=0x2c;
    for (std::size_t p=30;p<bytes.size();) {
        if (bytes.size()-p<8) return false;
        const Size n=get(bytes,p+4,4);
        if (n+(n&1)>bytes.size()-p-8) return false;
        if (tag(bytes,p,"EXIF")) absent&=~8u;
        if (tag(bytes,p,"XMP ")) absent&=~4u;
        if (tag(bytes,p,"ICCP")) absent&=~32u;
        p+=static_cast<std::size_t>(8+n+(n&1));
    }
    if (!(bytes[20]&absent)) return false;
    set(bytes,4,static_cast<unsigned>(bytes.size()-8));
    bytes[20]&=static_cast<Byte>(~absent);
    try {
        const auto parsed=cpv::parse_webp(bytes);
        if (parsed.alpha_flag && std::all_of(parsed.frames.begin(),parsed.frames.end(),
            [](const auto& f) {return f.codec==cpv::WebpCodec::vp8 && !f.alpha;}))
            bytes[20]&=static_cast<Byte>(~16u);
    } catch (const std::runtime_error&) { return false; }
    return true;
}

// Store only consecutive, fully decoded image blocks. No synthetic LZW
// codes, skipping a failed frame or retaining a dangling graphic control.
bool gifPrefix(const Buffer& b,Buffer& out,unsigned& frames) {
    if (b.size()<14 || (std::memcmp(b.data(),"GIF89a",6) && std::memcmp(b.data(),"GIF87a",6))) return false;
    const unsigned width=get(b,6),height=get(b,8);
    if (!width || !height || Size(width)*height>pixelLimit) return false;
    auto palette=[](unsigned flags) {return flags&128 ? 6u<<(flags&7) : 0u;};
    std::size_t p=13+palette(b[10]),start=0;
    Size total=0;
    bool corrected=false;
    while (p<b.size() && b[p]!=59 && frames<256) {
        const bool image=b[p]==44;
        unsigned minimum=0,w=0,h=0;
        if (b[p]==33) {
            if (b.size()-p<3) break;
            p+=2;
        } else if (image) {
            if (b.size()-p<11) break;
            w=get(b,p+5);h=get(b,p+7);
            if (!w || !h || w+get(b,p+1)>width || h+get(b,p+3)>height ||
                (total+=Size(w)*h)>pixelLimit) break;
            p+=10+palette(b[p+9]);
            if (p>=b.size()) break;
            minimum=b[p++];
        } else break;
        const auto first=p;
        Buffer packed;
        std::size_t last=p;
        while (p<b.size() && b[p]) {
            last=p;
            const auto n=b[p++];
            if (n>b.size()-p) { p=b.size(); break; }
            if (image) packed.insert(packed.end(),b.begin()+p,b.begin()+p+n);
            p+=n;
        }
        if (p>=b.size()) break;
        ++p;
        if (!image) continue;
        if (packed.empty() || minimum<2 || minimum>8) break;
        bool trim=false;
        try {
            try {
                (void)cpv::decode_gif_lzw(packed,minimum,std::size_t(w)*h);
            } catch (const cpv::GifDataAfterEnd&) {
                if (packed.back()!=0) break;
                packed.pop_back();
                (void)cpv::decode_gif_lzw(packed,minimum,std::size_t(w)*h);
                trim=corrected=true;
            }
        } catch (const std::runtime_error&) { break; }
        if (first>last) break;
        out.insert(out.end(),b.begin()+start,b.begin()+last);
        if (b[last]>unsigned(trim)) {
            out.push_back(static_cast<Byte>(b[last]-unsigned(trim)));
            out.insert(out.end(),b.begin()+last+1,b.begin()+p-1-unsigned(trim));
        }
        out.push_back(0);
        start=p;
        ++frames;
    }
    if (!frames || (!corrected && (start==b.size() || (start+1==b.size() && b[start]==59)))) return false;
    out.push_back(59);
    return true;
}
} // namespace

Result Webp(const modernwebp::Recovered& image,const std::wstring& target,Range range) {
    const auto& in=image.inspection;
    if (!in.webpHeader || !in.containerOk || !in.hasImageData || in.bytes<38 ||
        in.bytes>inputLimit || !in.width || !in.height || Size(in.width)*in.height>pixelLimit) return {};
    admission::Permit permit;
    if (!permit.Wait(admission::Decoders(),charge)) return failure();
    Buffer b;
    if (!load(image.path,in.bytes,b)) return failure();
    if (in.missingPad) b.push_back(0);
    if (!correctFeatures(b)) return {};
    Result r;
    r.frames=in.animated ? in.frames : 1;
    r.sourceBytes=in.bytes;
    return publish(b,target,range,r,[&](View bytes) {
        const auto decoded=codecs::decode_webp(bytes,profile());
        return proof(decoded.evidence,codecs::Format::WEBP,in.width,in.height,r.frames) &&
            decoded.info.animated==in.animated && decoded.info.frames.size()==r.frames;
    });
}

Result Gif(const modernextra::Recovered& image,const std::wstring& target,Range range) {
    const auto size=image.inspection.bytes;
    if (size<14 || size>inputLimit || image.inspection.format!="GIF") return {};
    admission::Permit permit;
    if (!permit.Wait(admission::Decoders(),charge)) return failure();
    Buffer b,candidate;
    if (!load(image.path,size,b)) return failure();
    Result r;
    r.sourceBytes=size;
    if (!gifPrefix(b,candidate,r.frames)) return {};
    return publish(candidate,target,range,r,[&](View bytes) {
        return proof(codecs::validate(bytes,profile()),codecs::Format::GIF,get(b,6),get(b,8),r.frames);
    });
}
namespace {
// Some resource compilers encoded a literal zero index for the single
// alignment byte of every RLE8 row. Accept only that exact layout. Decode
// all rows to BI_RGB without reading across any RLE boundary.
bool alignedRows(Buffer& bmp,std::size_t start,unsigned w,unsigned h) {
    const auto stride=w+1;
    if (stride%4 || Size(stride)*h>inputLimit) return false;
    Buffer plain(bmp.begin(),bmp.begin()+start);
    plain.reserve(start+std::size_t(stride)*h);
    unsigned x=0,y=0;
    for (std::size_t p=start;bmp.size()-p>=2;) {
        const unsigned count=bmp[p++],v=bmp[p++];
        if (!count && v<=1) {
            if (x || !v) {
                if (x!=stride || plain.back()!=0 || y>=h) return false;
                ++y;
                x=0;
            }
            if (!v) continue;
            if (y!=h || p!=bmp.size()) return false;
            set(plain,2,static_cast<unsigned>(plain.size()));
            set(plain,30,0);
            set(plain,34,stride*h);
            bmp.swap(plain);
            return true;
        }
        const auto n=count ? count : v;
        if (y>=h || n>stride-x) return false;
        if (count) plain.insert(plain.end(),n,static_cast<Byte>(v));
        else {
            if (v==2 || v+(v&1)>bmp.size()-p) return false;
            plain.insert(plain.end(),bmp.begin()+p,bmp.begin()+p+v);
            p+=v+(v&1);
        }
        x+=n;
    }
    return false;
}

// Decode the XOR bitmap independently as a BMP of the true height. Check
// the directory, DIB and every AND mask row. A mask is never optional.
bool checkIcon(View data,unsigned w,unsigned depth,unsigned palette) {
    const unsigned stride=((w*depth+31)/32)*4,mask=((w+31)/32)*4;
    const unsigned size=40+4*palette+w*(stride+mask);
    if (data.size()!=22+size || get(data,0)!=0 || get(data,2)!=1 || get(data,4)!=1 ||
        data[6]!=(w&255) || data[7]!=(w&255) || data[8]!=(palette&255) || data[9] ||
        get(data,10)!=1 || get(data,12)!=depth || get(data,14,4)!=size || get(data,18,4)!=22 ||
        get(data,22,4)!=40 || get(data,26,4)!=w || get(data,30,4)!=2*w ||
        get(data,34)!=1 || get(data,36)!=depth || get(data,38,4)!=0) return false;
    const auto end=data.size()-mask*w;
    Buffer bmp(14);
    bmp.insert(bmp.end(),data.begin()+22,data.begin()+end);
    set(bmp,0,0x4d42,2);
    set(bmp,2,static_cast<unsigned>(bmp.size()));
    set(bmp,10,54+4*palette);
    set(bmp,22,w);
    set(bmp,34,w*stride);
    if (!proof(codecs::validate(bmp,profile()),codecs::Format::BMP,w,w,1)) return false;
    bool visible=false,alpha=false;
    for (unsigned y=0;y<w;++y) {
        for (unsigned x=0;x<w;++x) {
            const bool transparent=(data[end+mask*y+x/8]&(128u>>(x%8)))!=0;
            if (!transparent) visible=true;
            if (depth==32 && data[62+4*palette+y*stride+x*4+3]) alpha=true;
        }
    }
    return visible || alpha;
}
} // namespace

Result Dib(FILE* f,Size offset,Size remaining,const std::wstring& bmp,
           const std::wstring& ico,Range range,Index& index) {
    if (!f || remaining<40) return {};
    std::array<Byte,40> header{};
    if (offset>=14) {
        if (!read(f,offset-14,std::span(header).first(14))) return failure();
        if (header[0]=='B' && header[1]=='M') return {}; // owned by the regular carver
    }
    if (!read(f,offset,header)) return failure();
    const unsigned w=get(header,4,4),signedH=get(header,8,4),depth=get(header,14);
    const bool topDown=(signedH>>31)!=0;
    const unsigned h=topDown ? 0u-signedH : signedH;
    const unsigned codec=get(header,16,4),size=get(header,20,4),used=get(header,32,4);
    if (get(header,0,4)!=40 || get(header,12)!=1 || !w || !h ||
        Size(w)*h>pixelLimit || w>65535 || h>65535 ||
        !(depth==1 || depth==4 || depth==8 || depth==16 || depth==24 || depth==32) ||
        !(codec==0 || (codec==1 && depth==8 && !topDown)) ||
        used>(depth<=8 ? 1u<<depth : 0u)) return {};
    const unsigned colors=used ? used : (depth<=8 ? 1u<<depth : 0u);
    if (get(header,36,4)>colors) return {};
    const unsigned start=40+4*colors,stride=((w*depth+31)/32)*4;
    const unsigned mask=((w+31)/32)*4;
    const bool icon=!topDown && !codec && w<=256 && h==w*2 && depth!=16 &&
        (size==stride*w || size==(stride+mask)*w);
    const Size pixels=icon ? (stride+mask)*w : codec ? size : Size(stride)*h;
    if (!pixels || (!icon && !codec && pixels!=size && (size || offset)) ||
        pixels+start>remaining || pixels+start>inputLimit) return {};
    Result r;
    r.icon=icon;
    r.sourceBytes=pixels+start;
    r.frames=1;
    const auto prefix=icon ? 22u : 14u;
    // RLE normalization can change the output length. For fixed-size
    // resources count the same valid headers and palettes as publish(),
    // without allocating the raster or entering the pixel decoder queue.
    if (!codec && modernexport::OutsideRange(prefix+r.sourceBytes,range.minimum,range.maximum)) {
        std::array<Byte,40+4*256> fields;
        if (!read(f,offset,std::span(fields).first(start)) ||
            !std::equal(header.begin(),header.end(),fields.begin())) return failure();
        for (unsigned i=0;i<colors;++i) if (fields[40+4*i+3]) return {};
        r.state=State::outside;
        return r;
    }
    admission::Permit permit;
    // Fixed-size BI_RGB has no RLE scratch. Bound both copies, the icon
    // wrapper and the BGRA frame, with headroom for headers and palettes.
    const bool compactBitmap=!codec && r.sourceBytes<=MiB && Size(w)*h<=MiB/4;
    if (!permit.Wait(admission::Decoders(),compactBitmap ? admission::Charge{16*MiB,8*MiB} :
                                               admission::Charge{128*MiB,64*MiB})) return failure();
    Buffer data(static_cast<std::size_t>(prefix+r.sourceBytes));
    if (!read(f,offset,std::span(data).subspan(prefix)) ||
        !std::equal(header.begin(),header.end(),data.begin()+prefix)) return failure();
    for (unsigned i=0;i<colors;++i)
        if (data[prefix+40+4*i+3]) return {}; // reserved RGBQUAD bytes
    if (icon) {
        set(data,2,1,2);
        set(data,4,1,2);
        data[6]=data[7]=static_cast<Byte>(w);
        data[8]=static_cast<Byte>(colors);
        set(data,10,1,2);
        set(data,12,depth,2);
        set(data,14,static_cast<unsigned>(r.sourceBytes));
        set(data,18,22);
        return publish(data,ico,range,r,[&](View out) {return checkIcon(out,w,depth,colors);},&index);
    }
    set(data,0,0x4d42,2);
    set(data,2,static_cast<unsigned>(data.size()));
    set(data,10,prefix+start);
    const auto valid=[&](View out) {
        return proof(codecs::validate(out,profile()),codecs::Format::BMP,w,h,1);
    };
    if (codec && !valid(data) && !alignedRows(data,prefix+start,w,h)) return {};
    return publish(data,bmp,range,r,valid,&index);
}
} // namespace jpegsnoop::app::review
