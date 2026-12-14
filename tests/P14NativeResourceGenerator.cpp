// Build-time experiment only. The production resource generator is untouched.
#include "../source/EmbeddedImages.h"
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string_view>
#include <vector>
#include <cstdint>
namespace fs=std::filesystem;
using Bytes=std::vector<std::uint8_t>;
static void require(bool ok) { if(!ok) throw std::runtime_error("invalid embedded image data"); }
static Bytes base64(std::string_view s) {
    constexpr std::string_view alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    require(!s.empty() && s.size()%4==0 && s.size()<=2*1024*1024);
    Bytes out; out.reserve(s.size()/4*3);
    for(std::size_t i=0;i<s.size();i+=4) {
        const auto a=alphabet.find(s[i]),b=alphabet.find(s[i+1]);
        require(a<64 && b<64);
        const bool last=i+4==s.size();
        out.push_back(static_cast<std::uint8_t>((a<<2)|(b>>4)));
        if(s[i+2]=='=') { require(last && s[i+3]=='=' && (b&15)==0); continue; }
        const auto c=alphabet.find(s[i+2]);require(c<64);
        out.push_back(static_cast<std::uint8_t>((b<<4)|(c>>2)));
        if(s[i+3]=='=') { require(last && (c&3)==0); continue; }
        const auto d=alphabet.find(s[i+3]);require(d<64);
        out.push_back(static_cast<std::uint8_t>((c<<6)|d));
    }
    return out;
}
static Bytes expand(const Bytes& input,std::size_t size) {
    require(size>0 && size<=1024*1024);
    Bytes out;out.reserve(size);std::size_t p=0;
    auto get=[&] {require(p<input.size());return input[p++];};
    while(out.size()<size) {
        const unsigned flags=get();
        for(unsigned bit=0;bit<8 && out.size()<size;++bit) {
            if(!(flags&(1u<<bit)))out.push_back(get());
            else {
                const unsigned lo=get(),hi=get();
                const unsigned distance=lo|((hi>>4)<<8),length=(hi&15)+3;
                require(distance>0 && distance<=out.size() && length<=size-out.size());
                for(unsigned j=0;j<length;++j) {
                    const auto value=out[out.size()-distance];out.push_back(value);
                }
            }
        }
    }
    require(p==input.size());return out;
}
template<class F> static void reject(F f) {
    bool rejected=false;
    try { f(); } catch(const std::runtime_error&) { rejected=true; }
    require(rejected);
}
static void self_test() {
    require(base64("AA==")==Bytes{0});
    require(base64("YQ==")==Bytes{'a'});
    require(expand(Bytes{2,'a',1,0},4)==Bytes(4,'a'));
    reject([]{base64("AB==");});reject([]{base64("AA=A");});
    reject([]{base64("AAAA====");});reject([]{base64("A");});
    reject([]{expand(Bytes{0},1);});reject([]{expand(Bytes{1,0,0},3);});
    reject([]{expand(Bytes{1,1,0},3);});reject([]{expand(Bytes{2,'a',1,0},3);});
    reject([]{expand(Bytes{0,'a',0},1);});
}
static void write_if_changed(const fs::path& path,const Bytes& bytes) {
    if(fs::exists(path) && fs::file_size(path)==bytes.size()) {
        std::ifstream in(path,std::ios::binary);require(bool(in));
        Bytes previous((std::istreambuf_iterator<char>(in)),{});
        require(!in.bad());if(previous==bytes)return;
    }
    std::ofstream out(path,std::ios::binary|std::ios::trunc);require(bool(out));
    out.write(reinterpret_cast<const char*>(bytes.data()),static_cast<std::streamsize>(bytes.size()));
    out.close();require(bool(out));
}
int wmain(int argc,wchar_t** argv) {
    try {
        if(argc==2 && std::wstring_view(argv[1])==L"--self-test") { self_test();return 0; }
        require(argc==2);
        constexpr std::array<std::string_view,3> names={"JPEGsnoopDoc.ico","Toolbar.bmp","jpegsnoop-prog-icon1-novista.ico"};
        static_assert(std::size(embedded_images::assets)==names.size());
        const fs::path dir(argv[1]);fs::create_directories(dir);
        for(std::size_t i=0;i<names.size();++i) {
            const auto& entry=embedded_images::assets[i];require(names[i]==entry.name);
            write_if_changed(dir/entry.name,expand(base64(entry.packed),entry.size));
        }
        return 0;
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
