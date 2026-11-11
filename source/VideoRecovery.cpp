// Video containers and elementary streams; originals are never repaired.
// GPL-2.0-or-later.
#include "VideoRecovery.h"
#include "SafeExport.h"
#include <algorithm>
#include <array>
#include <bitset>
#include <chrono>
#include <cstring>
#include <limits>
#include <mutex>

namespace modernvideo {
namespace {
using File = safeexport::detail::File;
using U64 = std::uint64_t;
constexpr std::size_t Block = 1024 * 1024;
bool ReadAt(FILE* f, U64 at, void* out, std::size_t n) {
    return safeexport::detail::Seek(f, at) && std::fread(out, 1, n, f) == n;
}
U64 Number(const unsigned char* p, unsigned n, bool le = false) {
    U64 v = 0;
    for (unsigned i = 0; i < n; ++i) v = (v << 8) | p[le ? n - 1 - i : i];
    return v;
}
class Reader {
    FILE* f_;
    U64 start_, cached_ = ~U64(0);
    std::vector<unsigned char> cache_;
    std::size_t loaded_ = 0;
    std::function<void(U64)> readProgress_;
public:
    U64 limit;
    bool io = false;
    Reader(FILE* f, U64 at, U64 n, std::function<void(U64)> progress = {}) :
        f_(f), start_(at), cache_(65536), readProgress_(std::move(progress)), limit(n) {}
    // Keep the absolute cache between nearby candidate views. Dense false
    // headers must not re-read the same 64-KiB window for every candidate.
    void Reset(U64 at,U64 n) {start_=at;limit=n;io=false;}
    bool Get(U64 at, void* out, std::size_t n) {
        if (at > limit || n > limit - at) return false;
        if (!n) return true;
        const U64 absolute=start_+at;
        if (cached_ == ~U64(0) || absolute < cached_ || absolute - cached_ > loaded_ ||
            n > loaded_ - static_cast<std::size_t>(absolute - cached_)) {
            cached_ = absolute; loaded_ = static_cast<std::size_t>(
                std::min<U64>(cache_.size(), limit - at));
            if (n > cache_.size()) {
                cached_ = ~U64(0); loaded_ = 0;
                if (!ReadAt(f_, start_ + at, out, n)) { io = true; return false; }
                return true;
            }
            if (!ReadAt(f_, start_ + at, cache_.data(), loaded_)) {
                io = true; loaded_ = 0; return false;
            }
            if (readProgress_) readProgress_(at);
        }
        std::memcpy(out, cache_.data() + static_cast<std::size_t>(absolute - cached_), n);
        return true;
    }
    bool Num(U64 at, unsigned n, U64& value, bool le = false) {
        unsigned char p[8] = {};
        if (n > 8 || !Get(at, p, n)) return false;
        value = Number(p, n, le); return true;
    }
    bool Is(U64 at, const char* text, unsigned n) {
        unsigned char p[32] = {};
        return n <= 32 && Get(at, p, n) && !std::memcmp(p, text, n);
    }
    bool Byte(U64 at, unsigned char& b) { return Get(at, &b, 1); }
    // Cached linear search; neither counts nor file size determine RAM use.
    U64 Prefix(U64 at) {
        while (at < limit) {
            unsigned char byte = 0;
            if (!Byte(at, byte)) return limit;
            const auto relative = static_cast<std::size_t>(start_+at - cached_);
            const auto available = loaded_ - relative;
            const auto found = static_cast<const unsigned char*>(
                std::memchr(cache_.data() + relative, 1, available));
            if (!found) { at += available; continue; }
            const U64 one = cached_ + static_cast<U64>(found - cache_.data()) - start_;
            unsigned char before[3] = {};
            if (one >= 2 && Get(one - 2, before, 2) && !before[0] && !before[1]) {
                unsigned char third = 1;
                if (one >= 3 && Byte(one - 3, third) && !third) return one - 3;
                return one - 2;
            }
            at = one + 1;
        }
        return limit;
    }
};
unsigned Fourcc(const unsigned char* p) {
    const std::string s(reinterpret_cast<const char*>(p), 4);
    if (s == "avc1" || s == "avc3" || s == "AVC1" || s == "H264" || s == "h264" || s == "X264" || s == "x264") return AVC;
    if (s == "hvc1" || s == "hev1" || s == "HEVC" || s == "H265" || s == "h265" || s == "X265" || s == "x265") return HEVC;
    if (s == "av01" || s == "AV01" || s == "AV1 ") return AV1;
    if (s == "vp09" || s == "VP90" || s == "vp90") return VP9;
    if (s == "vp08" || s == "VP80" || s == "vp80") return VP8;
    if (s == "mp4v" || s == "MP4V" || s == "XVID" || s == "DIVX" || s == "DX50" || s == "FMP4") return MPEG4;
    if (s == "mp2v" || s == "mp1v" || s == "MPG2" || s == "MPG1") return MPEG2;
    if (s == "vc-1" || s == "WVC1" || s == "WMV3" || s == "WMVA") return VC1;
    if (s == "mjpg" || s == "MJPG" || s == "jpeg" || s == "mjpa" || s == "mjpb") return MJPEG;
    return Other;
}
bool ImageBrand(const unsigned char* p) {
    const std::string s(reinterpret_cast<const char*>(p), 4);
    return s == "avif" || s == "avis" || s == "mif1" || s == "msf1" ||
        s == "heic" || s == "heix" || s == "hevc" || s == "hevx" ||
        s == "heim" || s == "heis" || s == "hevm" || s == "hevs" || s == "crx ";
}
struct Box { U64 begin = 0, data = 0, end = 0; char type[5] = {}; bool truncated = false, open = false; };
bool GetBox(Reader& r, U64 at, U64 end, Box& b) {
    unsigned char h[16] = {};
    if (at > end || end - at < 8 || !r.Get(at, h, 8)) return false;
    U64 n = Number(h, 4), header = 8;
    if (n == 1) { if (end - at < 16 || !r.Get(at, h, 16)) return false; n = Number(h + 8, 8); header = 16; }
    b = Box(); b.begin = at; b.data = at + header;
    std::memcpy(b.type, h + 4, 4); b.open = n == 0;
    if (!n) n = end - at;
    if (n < header) return false;
    b.truncated = n > end - at; b.end = b.truncated ? end : at + n;
    return true;
}
bool Type(const Box& b, const char* name) { return !std::memcmp(b.type, name, 4); }
struct Movie { unsigned codecs = 0; bool video = false, metadata = false, damaged = false, fragment = false; U64 units = 0; };
void MovieBoxes(Reader& r, U64 begin, U64 end, unsigned state, Movie& m) {
    // Only the standard movie/track/media/sample-table and moof/traf paths
    // are descended. Other boxes stay opaque and are still exported intact.
    for (U64 p = begin; p < end;) {
        Box b;
        if (!GetBox(r, p, end, b) || b.truncated) { m.damaged = true; break; }
        ++m.units;
        if ((state == 3 && Type(b, "hdlr")) && b.end - b.data >= 12) {
            m.metadata = true; if (r.Is(b.data + 8, "vide", 4)) m.video = true;
        }
        if (state == 5 && Type(b, "stsd") && b.end - b.data >= 8) {
            U64 n = 0; r.Num(b.data + 4, 4, n);
            U64 q = b.data + 8;
            for (U64 i = 0; i < n && q < b.end; ++i) {
                Box entry;
                if (!GetBox(r, q, b.end, entry) || entry.truncated) { m.damaged = true; break; }
                const unsigned code = Fourcc(reinterpret_cast<const unsigned char*>(entry.type));
                if (code != Other) m.codecs |= code;
                q = entry.end;
            }
        }
        if (state == 11 && Type(b, "trun") && b.end - b.data >= 8) m.fragment = true;
        unsigned next = 99;
        if (state == 0 && Type(b, "moov")) next = 1;
        if (state == 1 && Type(b, "trak")) next = 2;
        if (state == 2 && Type(b, "mdia")) next = 3;
        if (state == 3 && Type(b, "minf")) next = 4;
        if (state == 4 && Type(b, "stbl")) next = 5;
        if (state == 0 && Type(b, "moof")) next = 10;
        if (state == 10 && Type(b, "traf")) next = 11;
        if (next != 99) MovieBoxes(r, b.data, b.end, next, m);
        if (b.end <= p) break;
        p = b.end;
    }
}
Inspection Mp4(Reader& r, bool fragment, bool quicktime = false) {
    Inspection out; Movie movie;
    Box first;
    if (!GetBox(r, 0, r.limit, first)) return out;
    if (fragment) { if (!Type(first, "moof") || first.truncated) return out; }
    else if (quicktime) {
        if (!(Type(first,"moov") || Type(first,"mdat") || Type(first,"wide") || Type(first,"free"))) return out;
        out.format = "MOV";
    } else {
        unsigned char brand[4] = {};
        if (!Type(first, "ftyp") || first.truncated || first.end - first.data < 8 ||
            (first.end - first.data) % 4 || !r.Get(first.data, brand, 4) || ImageBrand(brand)) return out;
        // Known movie brands. Unknown brands are left to their own carvers.
        const std::string s(reinterpret_cast<char*>(brand), 4);
        if (!(s == "isom" || s == "iso2" || s == "iso3" || s == "iso4" || s == "iso5" ||
            s == "iso6" || s == "iso7" || s == "iso8" || s == "iso9" || s == "mp41" || s == "mp42" ||
            s == "avc1" || s == "hvc1" || s == "hev1" || s == "av01" || s == "qt  " ||
            s == "M4V " || s == "M4VH" || s == "M4VP" || s == "dash" || s == "msdh" ||
            s == "msix" || s.compare(0, 3, "3gp") == 0 || s.compare(0, 3, "3g2") == 0)) return out;
        out.format = s == "qt  " ? "MOV" : "MP4";
    }
    U64 end = 0; bool media = false, moov = false, damaged = false, open = false;
    for (U64 p = 0; p < r.limit;) {
        Box b; if (!GetBox(r, p, r.limit, b)) break;
        const bool accepted = Type(b,"ftyp") || Type(b,"moov") || Type(b,"moof") ||
            Type(b,"mdat") || Type(b,"free") || Type(b,"skip") || Type(b,"wide") ||
            Type(b,"sidx") || Type(b,"styp") || Type(b,"mfra") || Type(b,"uuid") || Type(b,"pdin");
        if (!accepted || (p && Type(b,"ftyp"))) break;
        if (Type(b,"mdat")) media = true;
        if (Type(b,"moov")) moov = true;
        if (!b.truncated && (Type(b,"moov") || Type(b,"moof"))) MovieBoxes(r, p, b.end, 0, movie);
        end = b.end; damaged |= b.truncated; open |= b.open;
        if (b.truncated || b.open || b.end <= p) break;
        p = b.end;
    }
    if (fragment && !movie.fragment) return Inspection();
    if (!fragment && !media && !moov) return Inspection();
    if (movie.metadata && !movie.video && !fragment) return Inspection();
    if (quicktime && (!moov || !movie.video)) return Inspection(); // complete audio-only metadata
    if (out.format.empty()) out.format = "MP4";
    out.bytes = end; out.codecs = movie.codecs; out.units = movie.units;
    out.complete = media && moov && movie.video && !damaged && !movie.damaged && !open;
    out.trustedSpan = !damaged && !open && (movie.video || movie.fragment);
    return out;
}
struct Element { U64 id = 0, data = 0, end = 0; bool open = false, truncated = false; };
bool Vint(Reader& r, U64 at, bool id, U64& value, unsigned& n) {
    unsigned char b = 0; if (!r.Byte(at, b) || !b) return false;
    unsigned mask = 128; n = 1;
    while (!(b & mask)) { mask >>= 1; ++n; }
    if (n > (id ? 4u : 8u)) return false;
    unsigned char p[8] = {}; if (!r.Get(at, p, n)) return false;
    value = id ? b : (b & (mask - 1));
    for (unsigned i = 1; i < n; ++i) value = (value << 8) | p[i];
    if (!id && value == ((U64(1) << (7 * n)) - 1)) value = ~U64(0);
    return true;
}
bool Ebml(Reader& r, U64 at, U64 end, Element& e) {
    unsigned a = 0, b = 0; U64 size = 0;
    if (!Vint(r, at, true, e.id, a) || !Vint(r, at + a, false, size, b) ||
        at > end || a + b > end - at) return false;
    e.data = at + a + b; e.open = size == ~U64(0);
    e.truncated = !e.open && size > end - e.data;
    e.end = e.open || e.truncated ? end : e.data + size;
    return true;
}
unsigned MatroskaCodec(Reader& r, const Element& e) {
    const U64 n = e.end - e.data;
    if (n == 15 && r.Is(e.data, "V_MPEG4/ISO/AVC", 15)) return AVC;
    if (n == 16 && r.Is(e.data, "V_MPEGH/ISO/HEVC", 16)) return HEVC;
    if (n == 5 && r.Is(e.data, "V_AV1", 5)) return AV1;
    if (n == 5 && r.Is(e.data, "V_VP9", 5)) return VP9;
    if (n == 5 && r.Is(e.data, "V_VP8", 5)) return VP8;
    if (n == 7 && r.Is(e.data, "V_MPEG2", 7)) return MPEG2;
    if (n >= 11 && r.Is(e.data, "V_MPEG4/ISO", 11)) return MPEG4;
    if (n == 7 && r.Is(e.data, "V_MJPEG", 7)) return MJPEG;
    return Other;
}
void Track(Reader& r, U64 begin, U64 end, bool& video, unsigned& codecs) {
    unsigned code = 0; bool isVideo = false;
    for (U64 p = begin; p < end;) {
        Element e; if (!Ebml(r, p, end, e) || e.open || e.truncated || e.end <= p) break;
        if (e.id == 0x83 && e.end - e.data <= 8) {
            U64 type = 0; if (r.Num(e.data, static_cast<unsigned>(e.end-e.data), type) && type == 1) isVideo = true;
        }
        if (e.id == 0x86) code |= MatroskaCodec(r,e);
        p = e.end;
    }
    if (isVideo) { video = true; codecs |= code; }
}
Inspection Mkv(Reader& r) {
    Inspection out; Element header;
    if (!Ebml(r,0,r.limit,header) || header.id != 0x1a45dfa3 || header.open || header.truncated) return out;
    bool known = false, webm = false;
    for (U64 p = header.data; p < header.end;) {
        Element e; if (!Ebml(r,p,header.end,e) || e.open || e.truncated || e.end <= p) return out;
        if (e.id == 0x4282) {
            webm = e.end-e.data == 4 && r.Is(e.data,"webm",4);
            known = webm || (e.end-e.data == 8 && r.Is(e.data,"matroska",8));
        }
        p=e.end;
    }
    Element segment;
    if (!known || !Ebml(r,header.end,r.limit,segment) || segment.id != 0x18538067) return out;
    bool tracks = false, video = false, cluster = false;
    U64 end = segment.end;
    for (U64 p = segment.data; p < segment.end;) {
        Element e;
        if (!Ebml(r,p,segment.end,e) || e.end <= p) { end = p; break; }
        ++out.units;
        if (e.id == 0x1654ae6b && !e.open && !e.truncated) {
            tracks=true;
            for (U64 q=e.data;q<e.end;) {
                Element entry; if (!Ebml(r,q,e.end,entry) || entry.open || entry.truncated || entry.end<=q) break;
                if (entry.id==0xae) Track(r,entry.data,entry.end,video,out.codecs);
                q=entry.end;
            }
        }
        if (e.id == 0x1f43b675) cluster=true;
        if (e.open || e.truncated) break;
        p=e.end;
    }
    if ((tracks && !video) || (!tracks && !cluster)) return Inspection();
    out.format=webm?"WEBM":"MKV"; out.bytes=end;
    out.complete=!segment.open && !segment.truncated && end==segment.end && video && cluster;
    out.trustedSpan=out.complete;
    return out;
}
void AviLists(Reader& r,U64 begin,U64 end,unsigned state, bool& video,unsigned& codecs) {
    for(U64 p=begin;p<end;) {
        unsigned char h[12]={}; if(end-p<8 || !r.Get(p,h,8)) break;
        U64 n=Number(h+4,4,true), data=p+8;
        if(n>end-data) break;
        if(!std::memcmp(h,"strh",4) && n>=8 && r.Is(data,"vids",4)) {
            video=true; unsigned char c[4]={}; if(r.Get(data+4,c,4)) codecs|=Fourcc(c);
        }
        if(!std::memcmp(h,"LIST",4) && n>=4 && r.Get(data,h+8,4)) {
            if((state==0 && !std::memcmp(h+8,"hdrl",4)) ||
                (state==1 && !std::memcmp(h+8,"strl",4))) AviLists(r,data+4,data+n,state+1,video,codecs);
        }
        U64 next=data+n;
        if(n&1) { if(next==end) break; ++next; }
        if(next<=p) break;
        p=next;
    }
}
Inspection Avi(Reader& r) {
    Inspection out; unsigned char h[12]={};
    if(!r.Get(0,h,12) || std::memcmp(h,"RIFF",4) || std::memcmp(h+8,"AVI ",4)) return out;
    U64 n=Number(h+4,4,true); if(n<4) return out;
    bool video=false; U64 end=std::min<U64>(r.limit,n+8);
    AviLists(r,12,end,0,video,out.codecs);
    if(!video) return out;
    bool truncated=n+8>r.limit;
    while(!truncated && r.limit-end>=12 && r.Get(end,h,12) &&
        !std::memcmp(h,"RIFF",4) && !std::memcmp(h+8,"AVIX",4)) {
        U64 next=Number(h+4,4,true)+8;
        if(next<12) break;
        if(next>r.limit-end) { end=r.limit; truncated=true; break; }
        end+=next; ++out.units;
    }
    out.format="AVI"; out.bytes=end; out.complete=!truncated; out.trustedSpan=!truncated; return out;
}
Inspection Ivf(Reader& r) {
    Inspection out; unsigned char h[32]={};
    if(!r.Get(0,h,32) || std::memcmp(h,"DKIF",4) || Number(h+4,2,true)!=0 || Number(h+6,2,true)!=32 ||
        !Number(h+12,2,true) || !Number(h+14,2,true) || !Number(h+16,4,true) || !Number(h+20,4,true)) return out;
    const unsigned codec=Fourcc(h+8);
    if(codec!=AV1 && codec!=VP9 && codec!=VP8) return out;
    const U64 frames=Number(h+24,4,true);
    U64 p=32;
    while(p<r.limit && (!frames || out.units<frames)) {
        U64 bytes=0; if(r.limit-p<12 || !r.Num(p,4,bytes,true) || !bytes) break;
        if(bytes>r.limit-p-12) { p=r.limit; break; }
        p+=12+bytes; ++out.units;
    }
    if(!out.units) return Inspection();
    out.format="IVF"; out.codecs=codec; out.bytes=p;
    out.complete=frames && out.units==frames; out.trustedSpan=out.complete; return out;
}
unsigned StreamType(unsigned type) {
    switch(type) { case 0x1b:return AVC;case 0x24:return HEVC;
        case 1:case 2:return MPEG2;case 0x10:return MPEG4;case 0xea:return VC1;default:return 0; }
}
Inspection Ts(Reader& r) {
    Inspection out; unsigned stride=0;
    for(unsigned s: {188u,192u,204u}) {
        bool valid=true;
        for(unsigned k=0;k<5;++k) {
            unsigned char h[5]={};
            if(!r.Get(U64(k)*s,h,5) || h[0]!=0x47 || !(h[3]&0x30) ||
                ((h[3]&0x20) && h[4]>183)) {valid=false;break;}
        }
        if(valid) {stride=s;break;}
    }
    if(!stride) return out;
    std::bitset<8192> pmt;
    const unsigned required = stride == 192 ? 188u : stride;
    for(U64 pos=0; r.limit-pos>=required; pos+=stride) {
        unsigned char h[188]={};
        if(!r.Get(pos,h,188) || h[0]!=0x47 || !(h[3]&0x30)) break;
        ++out.units; out.bytes=pos+required;
        const unsigned pid=((h[1]&31u)<<8)|h[2];
        unsigned payload=4;
        if(h[3]&0x20) { payload=5u+h[4]; if(payload>188) {out.bytes=pos;break;} }
        if(!(h[3]&0x10) || !(h[1]&0x40) || payload>=188) continue;
        payload+=1u+h[payload];
        if(payload+3>188) continue;
        const unsigned length=((h[payload+1]&15u)<<8)|h[payload+2];
        if(length>1021 || length+3>188-payload || length<9) continue;
        if(pid==0 && h[payload]==0) {
            for(unsigned q=payload+8;q+4<=payload+3+length-4;q+=4)
                if(h[q]||h[q+1]) pmt.set(((h[q+2]&31u)<<8)|h[q+3]);
        } else if(pmt[pid] && h[payload]==2 && length>=13) {
            unsigned q=payload+12+(((h[payload+10]&15u)<<8)|h[payload+11]);
            const unsigned end=payload+3+length-4;
            while(q+5<=end) {
                out.codecs|=StreamType(h[q]);
                const unsigned extra=((h[q+3]&15u)<<8)|h[q+4];
                if(extra>end-q-5) break;
                for(unsigned d=q+5;d+2<=q+5+extra;) {
                    unsigned n=h[d+1];
                    if(n>q+5+extra-d-2) break;
                    if(h[d]==5 && n>=4) { const unsigned code=Fourcc(h+d+2); if(code!=Other) out.codecs|=code; }
                    d+=2+n;
                }
                q+=5+extra;
            }
        }
    }
    if(out.units<5) return Inspection();
    out.format=stride==192?"M2TS":"TS"; out.trustedSpan=true; return out;
}
Inspection Ps(Reader& r) {
    Inspection out; U64 p=0; bool video=false; unsigned packs=0;
    while(r.limit-p>=4) {
        unsigned char h[16]={}; if(!r.Get(p,h,4) || h[0] || h[1] || h[2]!=1) break;
        const unsigned type=h[3];
        if(type==0xb9) {p+=4;out.complete=true;break;}
        if(type==0xba) {
            if(!r.Get(p,h,12)) break;
            if((h[4]&0xc0)==0x40) {
                if(!r.Get(p,h,14) || !(h[4]&4) || !(h[6]&4) || !(h[8]&4) || !(h[9]&1)) break;
                unsigned n=14+(h[13]&7u);if(n>r.limit-p) break;p+=n;
            } else if((h[4]&0xf0)==0x20 && (h[4]&1) && (h[6]&1) && (h[8]&1)) p+=12;
            else break;
            ++packs;continue;
        }
        if(type<0xbb || !r.Get(p,h,6)) break;
        U64 n=Number(h+4,2);
        if(type>=0xe0 && type<=0xef) video=true;
        if(!n && type>=0xe0 && type<=0xef) {
            U64 q=p+6;
            for(;;) {
                q=r.Prefix(q);
                if(q>=r.limit) break;
                unsigned char b=0;U64 prefix=q;
                if(r.Is(q,"\0\0\0\1",4)) ++prefix;
                if(!r.Byte(prefix+3,b)) break;
                if(b>=0xb9) break;
                q=prefix+4;
            }
            p=q; ++out.units; continue;
        }
        if(n>r.limit-p-6) {p=r.limit;break;}
        if(type==0xbc && n>=10) {
            U64 info=0; if(r.Num(p+8,2,info) && info<=n-10) {
                U64 q=p+10+info,map=0;
                if(r.Num(q,2,map) && map<=p+6+n-q-2) {
                    const U64 end=q+2+map;q+=2;
                    while(q+4<=end) {
                        unsigned char e[4]={};if(!r.Get(q,e,4))break;
                        const U64 extra=Number(e+2,2);
                        if(extra>end-q-4)break;
                        out.codecs|=StreamType(e[0]);q+=4+extra;
                    }
                }
            }
        }
        p+=6+n;++out.units;
    }
    if(!packs || !video || !out.units) return Inspection();
    out.format="MPEG";out.bytes=p;out.trustedSpan=true;return out;
}
Inspection Flv(Reader& r) {
    Inspection out; unsigned char h[11]={};
    if(!r.Get(0,h,9) || std::memcmp(h,"FLV",3) || h[3]!=1 || (h[4]&~5u)) return out;
    U64 p=Number(h+5,4), previous=0;
    if(p<9 || !r.Num(p,4,previous) || previous) return out;
    p+=4;bool video=false;
    while(r.limit-p>=15) {
        if(!r.Get(p,h,11) || (h[0]!=8 && h[0]!=9 && h[0]!=18) || h[8] || h[9] || h[10]) break;
        U64 n=Number(h+1,3);
        if(n>r.limit-p-15 || !r.Num(p+11+n,4,previous) || previous!=11+n) break;
        if(h[0]==9 && n) {
            unsigned char tag[5]={};if(!r.Get(p+11,tag,static_cast<std::size_t>(std::min<U64>(n,5))))break;
            video=true;
            if((tag[0]&0x80) && n>=5) out.codecs|=Fourcc(tag+1);
            else switch(tag[0]&15u) {case 7:out.codecs|=AVC;break;case 12:out.codecs|=HEVC;break;default:out.codecs|=Other;}
        }
        p+=15+n;++out.units;
    }
    if(!video) return Inspection();
    out.format="FLV";out.bytes=p;out.complete=p==r.limit;out.trustedSpan=true;return out;
}
const unsigned char AsfHeader[16]={0x30,0x26,0xb2,0x75,0x8e,0x66,0xcf,0x11,0xa6,0xd9,0,0xaa,0,0x62,0xce,0x6c};
const unsigned char AsfFile[16]={0xa1,0xdc,0xab,0x8c,0x47,0xa9,0xcf,0x11,0x8e,0xe4,0,0xc0,0x0c,0x20,0x53,0x65};
const unsigned char AsfStream[16]={0x91,0x07,0xdc,0xb7,0xb7,0xa9,0xcf,0x11,0x8e,0xe6,0,0xc0,0x0c,0x20,0x53,0x65};
const unsigned char AsfVideo[16]={0xc0,0xef,0x19,0xbc,0x4d,0x5b,0xcf,0x11,0xa8,0xfd,0,0x80,0x5f,0x5c,0x44,0x2b};
Inspection Asf(Reader& r) {
    Inspection out;unsigned char h[32]={};
    if(!r.Get(0,h,30) || std::memcmp(h,AsfHeader,16) || h[28]!=1 || h[29]!=2) return out;
    U64 end=Number(h+16,8,true),n=Number(h+24,4,true), declared=0,p=30;
    if(end<30 || end>r.limit) return out;
    bool video=false,streams=false;
    for(U64 i=0;i<n && p<end;++i) {
        if(end-p<24 || !r.Get(p,h,24)) return Inspection();
        U64 size=Number(h+16,8,true);if(size<24 || size>end-p)return Inspection();
        if(!std::memcmp(h,AsfFile,16) && size>=104) r.Num(p+40,8,declared,true);
        if(!std::memcmp(h,AsfStream,16) && size>=78) {
            streams=true;unsigned char type[16]={};r.Get(p+24,type,16);
            if(!std::memcmp(type,AsfVideo,16)) {
                video=true;unsigned char code[4]={};
                if(size>=109 && r.Get(p+105,code,4)) out.codecs|=Fourcc(code);
            }
        }
        p+=size;++out.units;
    }
    if(!video || !streams || declared<end) return Inspection();
    out.format="WMV";out.bytes=std::min(declared,r.limit);
    out.complete=declared<=r.limit;out.trustedSpan=out.complete;return out;
}
class Bits {
    std::array<unsigned char,512> data_{};unsigned n_=0,bit_=0;
public:
    bool Load(Reader& r,U64 pos,U64 bytes) {
        unsigned zeros=0;bytes=std::min<U64>(bytes,512);
        for(U64 i=0;i<bytes;++i) {
            unsigned char c=0;if(!r.Byte(pos+i,c))return false;
            if(zeros>=2 && c==3) {zeros=0;continue;}
            data_[n_++]=c;zeros=c==0?zeros+1:0;
        }
        return true;
    }
    bool Take(unsigned n,unsigned& v) {
        if(n>32 || bit_>n_*8 || n>n_*8-bit_)return false;
        v=0;for(unsigned i=0;i<n;++i) {v=(v<<1)|((data_[bit_/8]>>(7-bit_%8))&1u);++bit_;}
        return true;
    }
    bool UE(unsigned& v) {
        unsigned zeros=0,b=0;
        while(Take(1,b) && !b) {if(++zeros>30)return false;}
        if(!b)return false;
        unsigned suffix=0;if(!Take(zeros,suffix))return false;
        v=((1u<<zeros)-1)+suffix;return true;
    }
};
bool AvcSps(Reader& r,U64 p,U64 n) {
    // Only profile/constraint/level and seq_parameter_set_id are read here.
    // Valid id <=31 needs at most 35 RBSP bits total (with escaping <16 bytes).
    unsigned char first[3]={};
    if(n<4 || !r.Get(p,first,3) || !first[0] || (first[1]&3) || !first[2])return false;
    Bits b;if(!b.Load(r,p,std::min<U64>(n,16)))return false;
    unsigned profile=0,reserved=0,level=0,id=0;
    return b.Take(8,profile) && b.Take(8,reserved) && !(reserved&3) &&
        b.Take(8,level) && level && profile && b.UE(id) && id<=31;
}
bool Pps(Reader& r,U64 p,U64 n,bool hevc) {
    Bits b;unsigned id=0,sps=0;
    // Largest allowed ids need at most 28 RBSP bits, including both fields.
    return n && b.Load(r,p,std::min<U64>(n,16)) && b.UE(id) && b.UE(sps) &&
        id<=(hevc?63u:255u) && sps<=(hevc?15u:31u);
}
Inspection Annex(Reader& r,bool hevc,U64& examined) {
    Inspection out;U64 p=0,last=0;bool sps=false,pps=false,frame=false;
    for(;;) {
        U64 header=p+3;
        if(r.Is(p,"\0\0\0\1",4))++header;
        else if(!r.Is(p,"\0\0\1",3))break;
        unsigned char h[2]={};if(!r.Get(header,h,hevc?2:1) || (h[0]&0x80))break;
        unsigned type=hevc?(h[0]>>1)&63u:h[0]&31u;
        if((hevc && !(h[1]&7)) || (!hevc && (!type || type>=24)))break;
        const U64 payload=header+(hevc?2:1);
        const U64 preview=std::min<U64>(512,r.limit-payload);
        if(!hevc && type==7 && !AvcSps(r,payload,preview))break;
        if((!hevc && type==8) || (hevc && type==34))
            if(!Pps(r,payload,preview,hevc))break;
        if(hevc && type==32) {
            unsigned char v[4]={};if(!r.Get(payload,v,4) || v[2]!=0xff || v[3]!=0xff)break;
        }
        if(hevc && type==33) {
            Bits profile; unsigned firstByte=0,discard=0,level=0;
            // The general profile/level prefix is 104 unescaped bits; 32 raw
            // bytes cover every legal emulation-prevention expansion.
            if(!profile.Load(r,payload,std::min<U64>(preview,32)) || !profile.Take(8,firstByte) ||
                (!(firstByte&14) && !(firstByte&1)) || !profile.Take(32,discard) ||
                !profile.Take(32,discard) || !profile.Take(24,discard) ||
                !profile.Take(8,level) || !level)break;
        }
        U64 next=r.Prefix(payload);
        U64 size=next-payload;
        if(hevc) {
            if(type==33) {if(size<13)break;sps=true;}
            if(type==34) {if(!Pps(r,payload,size,true))break;pps=true;}
            if(type<=31)frame=true;
        } else {
            if(type==7) {if(!AvcSps(r,payload,size))break;sps=true;}
            if(type==8) {if(!Pps(r,payload,size,false))break;pps=true;}
            if(type>=1 && type<=5)frame=true;
        }
        ++out.units;last=next;
        if(next>=r.limit)break;
        p=next;
    }
    // Every inner start reaches the same contiguous NAL boundary. If the
    // whole interval lacks a required header/frame, no suffix can acquire it.
    // The invalid boundary itself stays eligible for the outer scanner.
    examined=last;
    if(!sps || !pps || !frame || out.units<3) return Inspection();
    out.format=hevc?"H265":"H264";out.codecs=hevc?HEVC:AVC;out.bytes=last;
    out.elementary=true;return out;
}
Inspection MpegElementary(Reader& r,unsigned first,U64& examined) {
    Inspection out; bool config=false,frame=false;U64 p=0,last=0;
    const bool vc=first==0x0f,mp4=first==0xb0;
    for(;;) {
        U64 at=p+(r.Is(p,"\0\0\0\1",4)?4:3);unsigned char type=0;
        if(!r.Byte(at,type))break;
        bool accepted=vc?(type>=0x0a && type<=0x0f):
            mp4?(type<=0x2f || (type>=0xb0 && type<=0xb6)):
                (type<=0xaf || (type>=0xb2 && type<=0xb8));
        if(!accepted)break;
        U64 next=r.Prefix(at+1);
        if(vc && type==0x0f) {unsigned char v=0;if(!r.Byte(at+1,v) || (v>>6)!=3)break;config=true;}
        if(vc && (type==0x0d || type==0x0c))frame=true;
        if(mp4 && type>=0x20 && type<=0x2f)config=true;
        if(mp4 && type==0xb6)frame=true;
        if(!vc && !mp4 && type==0xb3) {
            unsigned char h[4]={};if(!r.Get(at+1,h,4))break;
            if(!((unsigned(h[0])<<4)|(h[1]>>4)) || !(((h[1]&15u)<<8)|h[2]) || !(h[3]&15u) || (h[3]&15u)>8)break;
            config=true;
        }
        if(!vc && !mp4 && type==0)frame=true;
        ++out.units;last=next;
        if(next>=r.limit)break;
        p=next;
    }
    examined=last;
    if(!config || !frame || out.units<2)return Inspection();
    out.format=vc?"VC1":mp4?"M4V":"M2V";out.codecs=vc?VC1:mp4?MPEG4:MPEG2;
    out.bytes=last;out.elementary=true;return out;
}
std::wstring Wide(const std::string& s) {return std::wstring(s.begin(),s.end());}
struct Reporter {
    ProgressCallback fn;void* context;
    std::chrono::steady_clock::time_point last;
    void Send(const char* stage,const std::string& format,U64 candidate,U64 position,U64 total,U64 part=0,bool force=false) {
        if(!fn)return;
        const auto now=std::chrono::steady_clock::now();
        if(!force && now-last<std::chrono::seconds(1))return;
        last=now;
        try {fn({stage,format.c_str(),candidate,position,total,part},context);}catch(...){}
    }
};
bool CopyPart(FILE* source,U64 start,U64 bytes,const std::wstring& wanted,
    std::wstring& written,const std::function<void(U64)>& progress) {
    written.clear();
    if(!source || !bytes || !safeexport::detail::Seek(source,start))return false;
    const auto target=safeexport::detail::FitComponentName(wanted);
    std::wstring temporary;
    safeexport::detail::TemporaryCleanup cleanup(temporary);
    File output(nullptr,&std::fclose);
    for(unsigned attempt=0;attempt<1000000;++attempt) {
        temporary=safeexport::detail::NativePath(safeexport::detail::ShortTemporaryName(target,attempt));
        int error=0;output=safeexport::detail::OpenNew(temporary,error);
        if(output){cleanup.owned=true;break;}
        if(error!=EEXIST)return false;
    }
    if(!output)return false;
    auto& buffer=safeexport::detail::CopyScratch();
    U64 copied=0;
    while(copied<bytes) {
        const auto n=static_cast<std::size_t>(std::min<U64>(buffer.size(),bytes-copied));
        if(std::fread(buffer.data(),1,n,source)!=n || std::fwrite(buffer.data(),1,n,output.get())!=n)return false;
        copied+=n;
        if(progress) {try{progress(copied);}catch(...){}}
    }
    bool okay=std::fflush(output.get())==0;
    FILE* handle=output.release();
    if(std::fclose(handle)!=0)okay=false;
    if(!okay)return false;
    for(unsigned attempt=0;attempt<1000000;++attempt) {
        const auto candidate=safeexport::detail::CandidateName(target,attempt);
        bool exists=false;
        if(safeexport::detail::Publish(temporary,candidate,exists)) {
            cleanup.owned=false;written=candidate;return true;
        }
        if(!exists)break;
    }
    return false;
}
} // namespace
bool NextPartSize(U64 remaining,U64 maximum,U64 minimum,U64& take) {
    if (maximum && minimum > maximum) return false;
    take=maximum?std::min(remaining,maximum):remaining;
    if(take<minimum)return false;
    const U64 tail=remaining-take;
    if(tail && tail<minimum) {
        const U64 delta=minimum-tail;
        if(delta>take || take-delta<minimum)return false;
        take-=delta;
    }
    return take>0;
}

struct ExactIndex::Impl {
    struct Record {std::mutex mutex;U64 bytes=0,hash=0;std::wstring path;};
    std::array<Record,1024> records;
};
ExactIndex::ExactIndex():impl_(new Impl){}
ExactIndex::~ExactIndex()=default;
bool ExactIndex::Copy(FILE* source,U64 start,U64 bytes,const std::wstring& wanted,std::wstring& written,bool& reused,
    const std::function<void(U64)>& progress) {
    reused=false;written.clear();
    std::array<unsigned char,65536> sample{};
    U64 hash=14695981039346656037ULL;
    const auto append=[&](U64 at,std::size_t n) {
        if(!ReadAt(source,at,sample.data(),n))return false;
        for(std::size_t i=0;i<n;++i){hash^=sample[i];hash*=1099511628211ULL;}return true;
    };
    const std::size_t first=static_cast<std::size_t>(std::min<U64>(bytes,sample.size()));
    if(!bytes || !append(start,first))return false;
    if(bytes>first && !append(start+bytes-std::min<U64>(bytes-first,sample.size()),
        static_cast<std::size_t>(std::min<U64>(bytes-first,sample.size()))))return false;
    auto& record=impl_->records[static_cast<std::size_t>((hash^(bytes*0x9e3779b97f4a7c15ULL))%impl_->records.size())];
    std::lock_guard<std::mutex> lock(record.mutex);
    if(record.bytes==bytes && record.hash==hash && !record.path.empty()) {
        auto old=safeexport::detail::OpenRead(record.path);U64 size=0;
        if(old && safeexport::detail::Size(old.get(),size) && size==bytes &&
            safeexport::detail::Seek(source,start)) {
            std::array<unsigned char,65536> other{};U64 remain=bytes;bool same=true;
            while(remain) {
                auto n=static_cast<std::size_t>(std::min<U64>(remain,sample.size()));
                if(std::fread(sample.data(),1,n,source)!=n)return false;
                if(std::fread(other.data(),1,n,old.get())!=n){same=false;break;}
                if(std::memcmp(sample.data(),other.data(),n)){same=false;break;}remain-=n;
                if(progress){try{progress(bytes-remain);}catch(...){}}
            }
            if(same){written=record.path;reused=true;return true;}
        }
    }
    if(!CopyPart(source,start,bytes,wanted,written,progress))return false;
    record.bytes=bytes;record.hash=hash;record.path=written;return true;
}
unsigned SelectedCodecs(const std::vector<std::string>& formats) {
    unsigned mask=0;
    for(const auto& f:formats) {
        if(f=="*" || f=="VIDEO")return 1023;
        if(f=="H264" || f=="X264" || f=="AVC")mask|=AVC;
        if(f=="H265" || f=="X265" || f=="HEVC")mask|=HEVC;
        if(f=="AV1" || f=="AV01")mask|=AV1;
        if(f=="VP9" || f=="VP90")mask|=VP9;
        if(f=="VP8")mask|=VP8;
        if(f=="MPEG2" || f=="MPEG1")mask|=MPEG2;
        if(f=="MPEG4")mask|=MPEG4;
        if(f=="VC1" || f=="WMV")mask|=VC1;
        if(f=="MJPEG")mask|=MJPEG;
        if(f=="OTHER_VIDEO")mask|=Other;
    }
    return mask;
}
std::string CodecNames(unsigned mask) {
    const char* names[]={"H264","H265","AV1","VP9","VP8","MPEG1_2","MPEG4","VC1","MJPEG","OTHER"};
    std::string s;
    for(unsigned i=0;i<10;++i)if(mask&(1u<<i)){if(!s.empty())s+=",";s+=names[i];}
    return s.empty()?"UNKNOWN":s;
}
bool CarveFile(const std::wstring& input,const std::wstring& prefix,const std::vector<std::string>& formats,
    Statistics& stats,U64 maximum,U64 minimum,const Observer& observer,ExactIndex* exact,
    ProgressCallback progress,void* context) {
    stats=Statistics();const unsigned selected=SelectedCodecs(formats);
    if(!selected)return true;
    auto scan=safeexport::detail::OpenRead(input);
    if(!scan || !safeexport::detail::Size(scan.get(),stats.inputBytes)) {stats.error="Cannot open video source";return false;}
    if(maximum && minimum>maximum){stats.error="Video minimum exceeds maximum";return false;}
    if(stats.inputBytes<minimum || !stats.inputBytes)return true;
    auto probe=safeexport::detail::OpenRead(input);
    if(!probe){stats.error="Cannot open video source for inspection";return false;}
    std::unique_ptr<ExactIndex> local;
    if(!exact){local.reset(new ExactIndex);exact=local.get();}
    Reporter report{progress,context,{}};
    std::vector<unsigned char> data(Block+1024);
    U64 currentCandidate=0;
    Reader reader(probe.get(),0,stats.inputBytes,[&](U64 at) {
        report.Send("parse","",currentCandidate,currentCandidate+at,stats.inputBytes);
    });
    static const unsigned char zeros[16]={};
    U64 covered=0;
    // A negative proof is specific to AVC, HEVC, MPEG-1/2, MPEG-4 or VC-1.
    // Keep the existing accepted-span ownership unchanged.
    std::array<U64,3> rawCovered{};
    std::array<U64,5> rawRejected{};
    bool observerOkay=true;
    for(U64 base=0;base<stats.inputBytes;base+=Block) {
        const auto n=static_cast<std::size_t>(std::min<U64>(data.size(),stats.inputBytes-base));
        if(!ReadAt(scan.get(),base,data.data(),n)){stats.error="Video source read failed";return false;}
        report.Send("scan","",0,base,stats.inputBytes);
        const auto valid=static_cast<std::size_t>(std::min<U64>(Block,n));
        for(std::size_t i=0;i<valid;++i) {
            const U64 absolute=base+i;
            if(absolute<covered)continue; // bytes already retained in a trusted container span
            const unsigned char* p=data.data()+i;const auto left=n-i;
            // Preserve twelve candidate starts, including their four-byte
            // lookahead, only when all sixteen bytes are provably zero.
            if(left>=16 && !std::memcmp(p,zeros,16)) {i+=11;continue;}
            enum Kind{None,Bmff,Fragment,QuickTime,Matroska,Riff,IvfKind,Transport,Program,Flash,WindowsMedia,Avc,Hevc,MpegEs};
            Kind kind=None;unsigned first=0;
            if(left>=12 && !std::memcmp(p+4,"ftyp",4))kind=Bmff;
            else if(left>=8 && !std::memcmp(p+4,"moof",4))kind=Fragment;
            else if(left>=8 && (!std::memcmp(p+4,"moov",4) || !std::memcmp(p+4,"mdat",4) ||
                (absolute==0 && !std::memcmp(p+4,"wide",4))))kind=QuickTime;
            else if(left>=4 && !std::memcmp(p,"\x1a\x45\xdf\xa3",4))kind=Matroska;
            else if(left>=12 && !std::memcmp(p,"RIFF",4) && !std::memcmp(p+8,"AVI ",4))kind=Riff;
            else if(left>=4 && !std::memcmp(p,"DKIF",4))kind=IvfKind;
            else if(p[0]==0x47) {
                for(unsigned stride: {188u,192u,204u}) {
                    bool valid=true;
                    for(unsigned k=0;k<5;++k) {
                        const auto offset=static_cast<std::size_t>(k)*stride;
                        if(offset+5>left || p[offset]!=0x47 || !(p[offset+3]&0x30) ||
                            ((p[offset+3]&0x20) && p[offset+4]>183)) {valid=false;break;}
                    }
                    if(valid) {kind=Transport;break;}
                }
            }
            else if(left>=3 && !std::memcmp(p,"FLV",3))kind=Flash;
            else if(left>=16 && !std::memcmp(p,AsfHeader,16))kind=WindowsMedia;
            else if(left>=5) {
                unsigned h=0;
                if(!p[0] && !p[1] && p[2]==1)h=3;
                else if(!p[0] && !p[1] && !p[2] && p[3]==1)h=4;
                if(h && left>h) {
                    first=p[h];
                    if(first==0xba)kind=Program;
                    else if((first&0x9f)==7 || (first&0x9f)==8)kind=Avc;
                    else if(!(first&0x80) && (first>>1)>=32 && (first>>1)<=34)kind=Hevc;
                    else if(first==0xb3 || first==0xb0 || first==0x0f)kind=MpegEs;
                }
            }
            const bool raw=kind==Avc || kind==Hevc || kind==MpegEs;
            const unsigned rawSlot=kind==Avc?0u:kind==Hevc?1u:first==0xb0?3u:first==0x0f?4u:2u;
            const unsigned owner=kind==Avc?0u:kind==Hevc?1u:2u;
            if(kind==None || (raw && (absolute<rawCovered[owner] || absolute<rawRejected[rawSlot])))continue;
            ++stats.candidates;
            currentCandidate=absolute;
            reader.Reset(absolute,stats.inputBytes-absolute);
            Reader& r=reader;
            report.Send("parse","",absolute,absolute,stats.inputBytes);
            Inspection info;U64 examined=0;
            switch(kind) {
                case Bmff:info=Mp4(r,false);break;case Fragment:info=Mp4(r,true);break;case QuickTime:info=Mp4(r,false,true);break;
                case Matroska:info=Mkv(r);break;case Riff:info=Avi(r);break;
                case IvfKind:info=Ivf(r);break;case Transport:info=Ts(r);break;
                case Program:info=Ps(r);break;case Flash:info=Flv(r);break;
                case WindowsMedia:info=Asf(r);break;case Avc:info=Annex(r,false,examined);break;
                case Hevc:info=Annex(r,true,examined);break;case MpegEs:info=MpegElementary(r,first,examined);break;
                default:break;
            }
            if(r.io){stats.error="Video parser read failed";return false;}
            if(info.format.empty() || !info.bytes ||
                (info.codecs && !(info.codecs&Other) && !(info.codecs&selected))) {
                if(raw)rawRejected[rawSlot]=std::max(rawRejected[rawSlot],absolute+examined);
                ++stats.rejected;continue;
            }
            U64 origin=absolute;
            if(info.format=="M2TS" && absolute>=4) {origin-=4;info.bytes+=4;}
            if(info.bytes<minimum){
                if(raw)rawRejected[rawSlot]=std::max(rawRejected[rawSlot],absolute+examined);
                ++stats.skippedSize;continue;
            }
            U64 partSize=0;
            if(!NextPartSize(info.bytes,maximum,minimum,partSize)){
                stats.error="Video cannot be partitioned within the selected range";return false;
            }
            const U64 parts=maximum?info.bytes/maximum+(info.bytes%maximum!=0):1;
            // Greedy splitting may need redistribution when custom minimums
            // approach the maximum. Refuse an impossible partition explicitly.
            if(minimum && parts>info.bytes/minimum){stats.error="Video cannot be partitioned within the selected range";return false;}
            info.sourceOffset=origin;const U64 group=++stats.streams;
            U64 done=0,part=0;
            while(done<info.bytes) {
                U64 take=0;if(!NextPartSize(info.bytes-done,maximum,minimum,take)){
                    stats.error="Video partition failed";return false;
                }
                ++part;std::wstring extension=Wide(info.format);
                for(auto& c:extension)if(c>=L'A'&&c<=L'Z')c+=32;
                wchar_t suffix[160]={};
                // swprintf %ls is explicit for both MSVC and POSIX.
                std::swprintf(suffix,160,L".video.%06llu.%llu%ls.part%06llu.%ls%ls",
                    static_cast<unsigned long long>(group),static_cast<unsigned long long>(origin),
                    info.complete?L"":L".partial",static_cast<unsigned long long>(part),
                    extension.c_str(),parts>1?L".bin":L"");
                Recovered entry;entry.inspection=info;entry.group=group;entry.part=part;entry.parts=parts;
                entry.partOffset=done;entry.bytes=take;
                report.Send("copy",info.format,absolute,absolute+done,stats.inputBytes,part,true);
                if(!exact->Copy(probe.get(),origin+done,take,prefix+suffix,entry.path,entry.reused,[&](U64 copied) {
                    report.Send("copy",info.format,origin,origin+done+copied,stats.inputBytes,part);
                })){
                    stats.error="Cannot save video part";return false;
                }
                ++stats.parts;
                if(entry.reused)++stats.reused;else stats.exportedBytes+=take;
                if(observer) {try {if(!observer(entry))observerOkay=false;} catch(...) {observerOkay=false;}}
                done+=take;
            }
            if(info.trustedSpan)covered=std::max(covered,origin+info.bytes);
            if(info.elementary)rawCovered[owner]=std::max(rawCovered[owner],origin+info.bytes);
            report.Send("saved",info.format,origin,origin+info.bytes,stats.inputBytes,part,true);
        }
    }
    if(!observerOkay){stats.error="Video files saved, but fragment manifest write failed";return false;}
    return true;
}
} // namespace modernvideo
