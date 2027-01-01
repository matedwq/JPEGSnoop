// GPL-2.0-or-later. Bounded secondary inspection of damaged repair copies.
// A proof refers only to a private reconstruction. The original verifier
// and its diagnostics remain authoritative for the supplied bytes.
#pragma once
#include "Admission.h"
#include "RecoveredMedia.h"
#include "ValidationEvidence.h"
#include "../native_codecs/Jpeg.h"
#include "../native_core/ReadOnlyInput.h"
#include <algorithm>
#include <array>
#include <span>
#include <vector>

namespace jpegsnoop::app::recovery {
using Buffer = std::vector<std::uint8_t>;
using View = std::span<const std::uint8_t>;
constexpr std::size_t fileLimit=16*codecs::MiB;
constexpr std::uint64_t pixelLimit=16*codecs::MiB;

inline bool read(const std::wstring& path, std::uint64_t size, Buffer& bytes) {
    core::ReadOnlyFileReader file;
    core::IoError error{};
    if (!size || size>fileLimit || !file.Open({path,size},error) || file.Size()!=size) return false;
    bytes.resize(static_cast<std::size_t>(size));
    const auto result=file.ReadAt(0,bytes);
    return result.error==core::IoError::none && result.bytes==size && file.Size()==size;
}

inline unsigned word(View data, std::size_t at) {
    return unsigned(data[at])*256+data[at+1];
}

// Read the exact codes independently of the accelerated decoder. Count
// only whole, consecutive MCU rows. A bad run ends the trusted prefix,
// even when the next block boundary can still be located for diagnostics.
struct Entropy {
    View data;
    std::size_t cursor;
    unsigned bits=0, value=0;
    struct End {};
    unsigned take(unsigned n) {
        unsigned v=0;
        while (n--) {
            if (!bits) {
                if (cursor==data.size()) throw End{};
                value=data[cursor++];
                if (value==255 && (cursor==data.size() || data[cursor++]!=0)) throw End{};
                bits=8;
            }
            v=(v<<1)|((value>>--bits)&1);
        }
        return v;
    }
    void close(Buffer& scratch) const {
        scratch.resize(cursor);
        if (bits) {
            if (value==255) scratch.pop_back(); // Remove the last stuffing byte first.
            scratch.back()|=static_cast<std::uint8_t>((1u<<bits)-1);
            if (scratch.back()==255) scratch.push_back(0);
        }
        scratch.push_back(255);
        scratch.push_back(217);
    }
};

struct Codes {
    View counts, values;
    struct Missing {};
    struct Bad {};
    unsigned next(Entropy& input) const {
        if (counts.empty()) throw Missing{};
        unsigned code=0,first=0,offset=0;
        for (const unsigned count:counts) {
            code=code*2+input.take(1);
            if (code>=first && code-first<count) return values[offset+code-first];
            first=(first+count)*2;
            offset+=count;
        }
        throw Bad{};
    }
};

struct Baseline {
    struct Channel {
        unsigned id=0,blocks=0,dc=0,ac=0;
        int predictor=0;
    };
    std::array<Channel,4> channels{};
    std::array<Codes,4> dc{},ac{};
    unsigned count=0, cols=0, rows=0, rowHeight=0;
    std::size_t heightField=0;
    bool tables(View data) {
        while (!data.empty()) {
            if (data.size()<17 || (data[0]&0xec)) return false;
            auto& t=(data[0]&16?ac:dc)[data[0]&3];
            t.counts=data.subspan(1,16);
            unsigned length=0,space=1;
            for (unsigned n:t.counts) {
                if (n>=space*2) return false;
                space=space*2-n;
                length+=n;
            }
            if (!length || length>256 || length>data.size()-17) return false;
            t.values=data.subspan(17,length);
            data=data.subspan(17+length);
        }
        return true;
    }
    bool frame(View v, std::size_t position, unsigned w, unsigned h) {
        if (v.size()<9 || v[0]!=8 || !h || !w || word(v,1)!=h || word(v,3)!=w ||
            !v[5] || v[5]>4 || v.size()!=6u+3u*v[5]) return false;
        heightField=position+1;
        count=v[5];
        unsigned mx=0,my=0,blocks=0;
        for (unsigned i=0;i<count;++i) {
            const unsigned f=v[7+3*i],x=f>>4,y=f&15;
            if (!x || !y || x>4 || y>4) return false;
            mx=std::max(mx,x);
            my=std::max(my,y);
            channels[i]={v[6+3*i],x*y};
            blocks+=x*y;
        }
        if (blocks>10 || (count==1 && blocks!=1)) return false;
        cols=(w+8*mx-1)/(8*mx);
        rowHeight=8*my;
        rows=(h+rowHeight-1)/rowHeight;
        return true;
    }
    void block(Entropy& input, Channel& channel, bool& intact) {
        const auto n=dc[channel.dc].next(input);
        if (n>11) throw Codes::Bad{};
        const auto v=input.take(n);
        channel.predictor+=n && v<(1u<<(n-1)) ? int(v)-int((1u<<n)-1) : int(v);
        if (channel.predictor < -1024 || channel.predictor>=1024) {
            intact=false;
            channel.predictor=0;
        }
        for (unsigned k=1;k<64;) {
            const auto symbol=ac[channel.ac].next(input);
            if (!symbol) break;
            const auto size=symbol&15;
            if (size>10 || (!size && symbol!=240)) throw Codes::Bad{};
            k+=1+(symbol>>4);
            input.take(size);
            if (k>64) intact=false;
        }
    }
    JpegDamage scan(Buffer& data, std::size_t begin, unsigned w, unsigned h, bool checkRows) {
        JpegDamage result;
        if (data.size()<begin+2 || data[data.size()-2]!=255 || data.back()!=217) return result;
        const View stream=View(data).first(data.size()-2);
        // No restart, auxiliary scans or markers in the region being shortened.
        for (auto p=begin;p<stream.size();++p) if (stream[p]==255) {
            if (++p==stream.size()) return result;
            if (stream[p]==1) return {JpegDamage::truncated};
            if (stream[p]) return result;
        }
        Entropy input{stream,begin}, endpoint=input;
        unsigned full=0;
        bool intact=true;
        try {
            for (unsigned y=0;y<rows;++y) {
                for (unsigned x=0;x<cols;++x) for (unsigned j=0;j<count;++j)
                    for (unsigned b=0;b<channels[j].blocks;++b) block(input,channels[j],intact);
                if (intact) {
                    ++full;
                    endpoint=input;
                }
            }
        } catch (Entropy::End&) {
            result.warning=JpegDamage::truncated;
        } catch (Codes::Bad&) {
            return {JpegDamage::badCode};
        } catch (Codes::Missing&) {
            return {};
        }
        // Only an unbroken raster followed by excess bytes or a genuine
        // premature end with at least half of the rows is recoverable here.
        const unsigned prefix=std::min(h,full*rowHeight);
        if (!checkRows || !prefix || prefix*2<h || stream.size()-endpoint.cursor>65536 ||
            (full<rows && result.warning!=JpegDamage::truncated) ||
            (full==rows && endpoint.cursor==stream.size())) return result;
        endpoint.close(data);
        data[heightField]=static_cast<std::uint8_t>(prefix>>8);
        data[heightField+1]=static_cast<std::uint8_t>(prefix);
        codecs::Options options;
        options.limits.frame_bytes=std::uint64_t(w)*prefix*4;
        const auto cropped=codecs::decode_jpeg(data,options);
        const auto& r=cropped.evidence;
        if (HasCompletePixelEvidence(r) && r.format==codecs::Format::JPEG &&
            r.width==w && r.height==prefix && cropped.scans==1 && r.coverage.container_extent_known &&
            r.coverage.container_bytes==data.size() && r.decoded_pixel_bytes==cropped.pixels.size() &&
            cropped.pixels.size()==std::uint64_t(w)*prefix*4) result.prefixRows=prefix;
        return result;
    }
};

inline JpegDamage jpeg(Buffer& data, unsigned w, unsigned h, bool checkRows) {
    if (data.size()<4 || word(data,0)!=0xffd8) return {};
    Baseline image;
    bool progressive=false, singleScan=true, scanned=false;
    std::size_t p=2;
    while (p<data.size()) {
        if (data[p++]!=255) return {};
        while (p<data.size() && data[p]==255) ++p;
        if (p==data.size()) return {};
        const auto marker=data[p++];
        if (marker==217) break;
        if (marker==1) continue;
        if (p+2>data.size()) return {};
        const auto length=word(data,p);
        if (length<2 || length>data.size()-p) return {};
        const auto v=View(data).subspan(p+2,length-2);
        p+=length;
        if (marker==0xc0 || marker==0xc2) {
            if (v.size()<6) return {};
            // A streaming reader cannot allocate the raster at this point.
            // A later DNL may resolve the height in the strict decoder.
            if (!word(v,1)) return {JpegDamage::deferredHeight};
            progressive=marker==0xc2;
            if (!progressive && !image.frame(v,p-v.size(),w,h)) return {};
        } else if (marker==0xc4) {
            if (!image.tables(v)) return {};
        } else if (marker==0xdd) {
            singleScan=false;
        } else if (marker==0xf7 && progressive && scanned) {
            return {JpegDamage::unsupportedMarker,marker};
        } else if (marker==0xda) {
            if (v.size()<6 || v[0]>4 || !v[0] || v.size()!=4u+2u*v[0]) return {};
            singleScan=singleScan && !scanned && v[0]==image.count;
            scanned=true;
            for (unsigned i=0;i<v[0];++i) {
                const unsigned selector=v[i*2+2];
                const auto dc=selector>>4,ac=selector&15;
                if (dc>3 || ac>3) return {JpegDamage::undefinedTable,dc>3?dc:ac};
                auto& channel=image.channels[i];
                if (v[i*2+1]!=channel.id) singleScan=false;
                channel.dc=dc;
                channel.ac=ac;
            }
            if (!progressive && singleScan && !v[v.size()-3] && v[v.size()-2]==63 && !v.back())
                return image.scan(data,p,w,h,checkRows);
            while (p+1<data.size()) {
                if (data[p]!=255) ++p;
                else if (data[p+1]==0 || (data[p+1]>=208 && data[p+1]<=215)) p+=2;
                else break;
            }
        }
    }
    return {};
}

inline std::uint32_t wide(View data, std::size_t at) {
    return (std::uint32_t(word(data,at))<<16)|word(data,at+2);
}
inline void write(Buffer& data, std::size_t at, std::uint32_t v) {
    for (unsigned i=0;i<4;++i) data[at+i]=static_cast<std::uint8_t>(v>>(24-8*i));
}
inline std::uint32_t crc(View v) {
    std::uint32_t state=0xffffffffu;
    for (auto byte:v) {
        state^=byte;
        for (unsigned bit=0;bit<8;++bit)
            state=(state>>1)^((state&1u)?0xedb88320u:0u);
    }
    return ~state;
}

// Require a unique single-byte difference inside a stored DEFLATE
// payload. Undo the IEEE CRC transition one byte at a time. The original
// Adler checksum and a full decode must independently confirm the result.
inline bool png(Buffer& data, unsigned w, unsigned h, unsigned frames,
                std::size_t end, std::uint32_t original) {
    if (data.size()<33 || end>data.size()-4) return false;
    std::size_t start=0;
    for (std::size_t p=8;p+12<=data.size();) {
        const auto n=wide(data,p);
        if (n>data.size()-p-12) return false;
        if (wide(data,p+4)==0x49444154) {
            if (start || p+8+n!=end || n<11) return false;
            start=p+8;
        }
        p+=12+n;
    }
    // The single-byte reconstruction below requires only stored blocks.
    // Reject a compressed first block before the reverse CRC walk.
    if (!start || (data[start+2]&6)) return false;
    const auto stream=View(data).subspan(start-4,end-start+4);
    const auto current=wide(data,end);
    if (original==current || current!=crc(stream)) return false;
    std::uint32_t syndrome=current^original;
    std::size_t change=0;
    std::uint8_t delta=0;
    for (auto p=end;p>start;) {
        --p;
        for (unsigned bit=0;bit<8;++bit) {
            const auto low=syndrome>>31;
            syndrome=((syndrome^(low?0xedb88320u:0u))<<1)|low;
        }
        if (syndrome && syndrome<256) {
            if (change) return false;
            change=p;
            delta=static_cast<std::uint8_t>(syndrome);
        }
    }
    if (!change) return false;
    std::size_t p=start+2;
    bool found=false,final=false;
    std::uint32_t a=1,b=0;
    while (!final) {
        if (end-p<9 || (data[p]&6)) return false;
        final=(data[p++]&1)!=0;
        const unsigned n=data[p]+256u*data[p+1];
        if (n+(data[p+2]+256u*data[p+3])!=65535 || n>end-p-8) return false;
        p+=4;
        if (p<=change && change<p+n) found=true;
        for (const auto byte:View(data).subspan(p,n)) {
            a=(a+byte)%65521;
            b=(b+a)%65521;
        }
        p+=n;
    }
    const auto adler=(b<<16)|a;
    if (!found || p!=end-4 || wide(data,p)==adler) return false;
    auto complete=[&] {
        codecs::Options options;
        options.limits.frame_bytes=pixelLimit*4;
        options.limits.composited_bytes=pixelLimit*8;
        const auto result=codecs::validate(data,options);
        return HasCompletePixelEvidence(result) && result.width==w && result.height==h &&
            result.coverage.container_extent_known && result.coverage.container_bytes==data.size() &&
            result.format==(frames ? codecs::Format::APNG : codecs::Format::PNG) &&
            result.coverage.expected_frames==(frames ? frames : 1);
    };
    // First validate the byte restored from the original CRC, including
    // the original Adler. Then prove the actual exported samples, changing
    // only the zlib and chunk checksums in private memory. Check all frames.
    data[change]^=delta;
    write(data,end,original);
    if (crc(stream)!=original || !complete()) return false;
    data[change]^=delta;
    write(data,p,adler);
    write(data,end,crc(stream));
    return complete();
}
} // namespace jpegsnoop::app::recovery
