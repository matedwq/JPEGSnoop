// Compare the product dispatcher with the retained scalar implementation.
// The separate N13 probe and independent libwebp job verify the full rasters.
#include "../source/native_codecs/upstream/webp_vp8.hpp"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#endif

namespace {
using namespace cpv;
using Bytes = std::vector<std::uint8_t>;
namespace fs = std::filesystem;
void require(bool ok) {
    if (!ok) throw std::runtime_error("VP8 dispatch invariant");
}
Vp8Plane plane(unsigned w,unsigned h,unsigned extra=0) {
    return {w,h,w+extra,h,Bytes(std::size_t(w+extra)*h)};
}
Vp8Yuv planes(unsigned w,unsigned h,unsigned extra=0) {
    return {plane(w,h,extra),plane((w+1)/2,(h+1)/2,extra),plane((w+1)/2,(h+1)/2,extra)};
}
const char* mode() {
    switch (vp8_color_path(257)) {
        case Vp8Path::neon: return "NEON";
        case Vp8Path::avx2: return "AVX2";
        default: return "SCALAR";
    }
}
void exhaustive() {
    auto p = planes(257,1);
    for (unsigned i=0; i<256; ++i) p.y.pixels[i+1] = static_cast<std::uint8_t>(i);
    for (unsigned cb=0; cb<256; ++cb) {
        std::fill(p.u.pixels.begin(),p.u.pixels.end(),static_cast<std::uint8_t>(cb));
        for (unsigned cr=0; cr<256; ++cr) {
            std::fill(p.v.pixels.begin(),p.v.pixels.end(),static_cast<std::uint8_t>(cr));
            require(vp8_to_bgra_scalar(p).pixels == vp8_to_bgra(p).pixels);
        }
    }
    unsigned state = 913790;
    for (unsigned width=1; width<=129; ++width) {
        require(vp8_color_path(width) == (width<17?Vp8Path::scalar:vp8_color_path(257)));
        for (unsigned h : {1u,2u,3u,16u,17u,63u}) {
            for (unsigned pad : {0u,1u,31u}) {
                auto q = planes(width,h,pad);
                for (auto* c : {&q.y,&q.u,&q.v})
                    for (auto& value : c->pixels) {
                        state = 1664525u*state+1013904223u;
                        value = static_cast<std::uint8_t>(state >> 24);
                    }
                require(vp8_to_bgra_scalar(q).pixels == vp8_to_bgra(q).pixels);
            }
        }
    }
    for (unsigned channel=0; channel<3; ++channel) {
        auto q = planes(257,31);
        (channel==0?q.y:channel==1?q.u:q.v).pixels.pop_back();
        try { (void)vp8_to_bgra(q); }
        catch (const std::runtime_error&) { continue; }
        throw std::runtime_error("short VP8 plane admitted");
    }
}

struct Packet {
    Bytes image;
    Vp8Yuv filtered;
};
std::vector<Packet> load(const fs::path& root) {
    std::vector<Packet> result;
    unsigned partitions = 0;
    for (unsigned id=1; id<224; id+=2) {
        const auto name = "encoded-"+std::to_string(id+1000).substr(1)+".webp";
        std::ifstream input(root/name,std::ios::binary);
        require(input.good());
        const Bytes source(std::istreambuf_iterator<char>(input),{});
        const auto parsed = parse_webp(source);
        const auto& f = parsed.frames.at(0);
        require(!parsed.animated && f.codec==WebpCodec::vp8);
        const auto stream = std::span(source).subspan(f.image.offset,f.image.size);
        auto yuv = decode_vp8_filtered(stream);
        require(vp8_to_bgra_scalar(yuv).pixels==decode_vp8(stream).pixels);
        partitions |= static_cast<unsigned>(read_vp8_header(stream).coefficients.size());
        result.push_back({Bytes(stream.begin(),stream.end()),std::move(yuv)});
    }
    require(partitions==15 && result.size()==112);
    return result;
}
void speed(const fs::path& root) {
#ifdef _WIN32
    // Pin just this benchmark thread to the first permitted processor.
    // A pair must never compare unlike cores on a heterogeneous ARM system.
    DWORD_PTR process{}, systemMask{};
    require(GetProcessAffinityMask(GetCurrentProcess(),&process,&systemMask) && process);
    const auto cpu = process & (~process+1);
    require(SetThreadAffinityMask(GetCurrentThread(),cpu)!=0);
#endif
    const auto packets = load(root);
    for (bool complete : {false,true}) {
        // A single dispatched color position was only 271 ms on x64.
        // Triplicate the work in every color position on both architectures.
        // Keep the full decoder series, ordering and all 64 blocks unchanged.
        const unsigned passes = complete ? 32u : 3u * 384u;
        const auto measure = [&](bool dispatch,unsigned repeats) {
            using Clock = std::chrono::steady_clock;
            std::uint64_t proof = 0;
            const auto start = Clock::now();
            for (unsigned i=0; i<repeats; ++i) {
                for (const auto& p : packets) {
                    const auto image = complete ? (dispatch ? decode_vp8(p.image) :
                        vp8_to_bgra_scalar(decode_vp8_filtered(p.image))) :
                        (dispatch ? vp8_to_bgra(p.filtered) : vp8_to_bgra_scalar(p.filtered));
                    const auto offset = (4ull*(17u*i+7u)) % image.pixels.size();
                    proof = proof*17u + image.pixels[offset];
                }
            }
            const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
            if (repeats==passes)
                std::cout << (complete?"decode":"color") << ' ' << (dispatch?"candidate":"reference")
                          << ' ' << repeats << ' ' << ns << ' ' << proof << '\n';
            return proof;
        };
        require(measure(false,passes/2)==measure(true,passes/2));
        for (unsigned block=0; block<64; ++block) {
            const bool first=(block&1u)!=0;
            const auto proof = measure(first,passes);
            for (bool role : {!first,!first,first}) require(measure(role,passes)==proof);
        }
    }
}
}
#ifdef _WIN32
int wmain(int argc,wchar_t** argv) {
#else
int main(int argc,char** argv) {
#endif
    try {
        require(argc==1 || argc==2);
        exhaustive();
        std::cout << mode() << " 16777216 2322 3\n";
        if (argc==2) speed(fs::path(argv[1]));
        return 0;
    } catch (const std::exception& e) {std::cerr << e.what() << '\n'; return 1;}
}
