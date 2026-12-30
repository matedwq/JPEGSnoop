#pragma once
#include "jxl.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstring>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
namespace cpv::jxl {
using Bytes=std::span<const uint8_t>;
using u64=std::uint64_t;
using i64=std::int64_t;
template<class T> using List=std::vector<T>;
inline void require(bool ok,const char* reason){if(!ok)throw std::runtime_error(reason);}
inline int sign(unsigned v){return int(v>>1)^-int(v&1);}
struct Field{unsigned base,bits;constexpr Field(unsigned v,unsigned n=0):base(v),bits(n){}};
struct Bits {
    Bytes data;
    size_t pos{};
    unsigned get(unsigned n=1){
        require(n<=32 && pos+n<=data.size()*8,"Truncated JPEG XL bits");
        if(!n)return 0;
        const size_t i=pos/8;
        u64 v=0;
        if(data.size()-i>=8)std::memcpy(&v,data.data()+i,8);
        else std::memcpy(&v,data.data()+i,data.size()-i);
        const unsigned x=unsigned((v>>(pos&7))&((u64(1)<<n)-1));
        pos+=n;
        return x;
    }
    void align(){require(!get(unsigned(-pos&7)),"Invalid JPEG XL alignment");}
    void end(bool padding=true){
        align();
        if(padding)while(pos<data.size()*8)require(!get(8),"Invalid JPEG XL section padding");
        require(pos==data.size()*8,"Unused JPEG XL codestream data");
    }
    unsigned choice(Field a,Field b,Field c,Field d){
        Field f[]={a,b,c,d};auto k=f[get(2)];return k.base+get(k.bits);
    }
    unsigned enumeration(){return choice(0,1,{2,4},{18,6});}
    unsigned variable(unsigned n){if(!get())return 0;unsigned k=get(n);return (1u<<k)+get(k);}
    u64 wide(){
        switch(get(2)){case 0:return 0;case 1:return 1+get(4);case 2:return 17+get(8);}
        u64 value=get(12);
        for(unsigned i=12;i<64&&get();i+=8)value|=u64(get(std::min(8u,64-i)))<<i;
        return value;
    }
    float half(){
        unsigned m=get(10),e=get(5),s=get();
        require(e<31,"Invalid JPEG XL float");
        return std::ldexp(float(e?m+1024:m),int(e?e:1)-25)*(s?-1.f:1.f);
    }
    void name(){unsigned n=choice(0,{0,4},{16,5},{48,10});while(n--)get(8);}
    void extensions(){require(!wide(),"Unsupported JPEG XL extensions");}
};
struct Hybrid {
    unsigned split{},hi{},lo{};
    void read(Bits&,unsigned);
    unsigned expand(Bits&,unsigned)const;
};
struct Code {
    Hybrid cfg;
    // Non-constant ANS histograms have at most 256 symbols, with
    // frequency and offset below 4096. Keep one 16 KiB table per context.
    struct Entry {
        unsigned bits{};
        Entry()=default;
        Entry(unsigned symbol,unsigned frequency,unsigned offset)
            :bits((symbol<<24)|(frequency<<12)|offset){}
        unsigned decode(unsigned& state,Bits& stream)const{
            state=((bits>>12)&4095)*(state>>12)+(bits&4095);
            if(state<65536)state=state*65536+stream.get(16);
            return bits>>24;
        }
    };
    List<Entry> lookup;
    int constant=-1;
    std::array<unsigned,16> first{},begin{},count{};
    List<unsigned> values;
    // Packed canonical symbol and bit count for low-bit-first lookahead.
    List<unsigned> prefixTable;
    void prefix(Bits&,unsigned);
    void build(const List<unsigned>&);
    unsigned huff(Bits&)const;
    void ans(Bits&,unsigned);
};
struct Model {
    bool prefix{};
    unsigned threshold=~0u,minimum{};
    Hybrid length;
    List<unsigned> map;
    List<Code> codes;
    explicit Model(Bits&,unsigned,unsigned depth=0);
};
List<unsigned> clusters(Bits&,unsigned,unsigned depth=0);
struct Stream {
    Bits& b;
    const Model& model;
    unsigned state{},left{},distance{},written{};
    List<unsigned> history;
    Stream(Bits&,const Model&);
    unsigned token(unsigned);
    unsigned take(unsigned,unsigned width=0);
    // Plain ANS symbols have no copy state. The caller checks the model
    // once per plane. Only a hybrid integer suffix needs the general reader.
    unsigned plain(unsigned context){
        const auto& c=model.codes[model.map.at(context)];
        const unsigned sym=c.constant>=0?unsigned(c.constant):c.lookup[state&4095].decode(state,b);
        return sym<(1u<<c.cfg.split)?sym:c.cfg.expand(b,sym);
    }
    void finish()const;
};
struct Plane {
    unsigned w{},h{};
    List<int> data;
    unsigned sx{},sy{};
    int& at(unsigned x,unsigned y){return data.at(size_t(y)*w+x);}
    void allocate(){require(u64(w)*h<=67108864,"JPEG XL plane size limit");data.resize(size_t(w)*h);}
};
using Planes=List<Plane>;
struct Node {int property=-1,split{},bias{};unsigned next{},predictor{},multiplier{},context{};};
struct Tree {
    List<Node> nodes;
    std::unique_ptr<Model> model;
    bool weighted{};
    explicit Tree(Bits&);
};
using Pixel=std::array<float,3>;
using Grid=List<Pixel>;
struct Reference {
    Planes planes;
    Pixel dq{};
    bool nativeXYB{},floating{};
};
struct Patch {
    unsigned ref,sx,sy,w,h;
    int dx,dy;
    struct Op {uint8_t mode{},channel{};bool clamp{};};
    std::array<Op,9> ops{};
};
using PatchPixel=std::array<float,11>;
// Input channels are normalised, unbounded values in the source colour space.
// All operations read the same two pixels, even when an earlier channel is
// itself the opacity used by another operation.
void blendPatch(const Patch&,const JxlInfo&,unsigned colors,const PatchPixel& top,PatchPixel& bottom);
struct Stroke {List<std::array<float,2>> nodes;float coeff[4][32]{};};
struct Blend {unsigned mode{},source{};bool clamp{};};
struct Frame {
    List<Stroke> strokes;u64 seed{};
    int x{},y{};
    unsigned level{},scale{1},outputW{},outputH{};float sigma{1};
    std::array<unsigned,3> band{10,10,10};
    bool encoded{},useLF{},noise{},splines{};
    Blend color,opacity,black;
    bool composited{};
    Grid *lowIn{},*lowOut{};
    bool firstPassOnly{};
    unsigned lowStride{};
    std::array<float,8> noiseLut{};
    bool reference{},patches{},ycbcr{};
    unsigned subX{},subY{},passes{1};
    std::array<unsigned,8> extraShift{};
    std::array<unsigned,11> shifts{};
    unsigned slot{};
    std::array<Reference,4>* sources{};
    List<Patch> copies;
    bool modular{},last{true},gab{true},skipSmooth{};
    unsigned group=256,xScale=3,bScale=2,epf=2,duration{};
    unsigned w{},h{},gx{},gy{},lx{},ly{};
    List<Bytes> sections;
    unsigned lfCount()const{return lx*ly;}
    unsigned count()const{return gx*gy;}
};
void sizeExtras(Planes&,unsigned,const Frame&,const JxlInfo&);
void expandExtras(Planes&,unsigned,const Frame&,const JxlInfo&);
void readStrokes(Bits&,Frame&);
void effects(Grid&,unsigned,const Frame&,float,float);
struct Modular {
    struct Transform {unsigned type,begin,n{},colors{},delta{},pred{};};
    List<Transform> transforms;
    std::array<int,11> weights{16,10,7,7,7,0,0,13,12,12,12};
    unsigned meta{},decoded{};
    void group(Bits&,Planes&,const Tree*,const Frame&,unsigned,bool,unsigned,unsigned pass=0,Image* packed=nullptr);
    void squeeze(Bits&,Planes&);
    void read(Bits&,Planes&,const Tree*,unsigned stream,unsigned group=0);
    void invert(Planes&,unsigned);
};
List<uint8_t> profile(Bits&);
struct Reader {
    List<uint8_t> icc;
    List<uint8_t> assembled;
    Bits bits;
    JxlInfo info;
    std::array<Reference,4> refs;
    std::unique_ptr<Frame> previewFrame;
    void finish();
    std::array<Image,4> canvas;
    std::array<Planes,4> channelCanvas;
    Image composeChannels(const Frame&,Planes);
    std::array<Grid,5> low;
    u64 area{};
    Image compose(const Frame&,Image);
    explicit Reader(Bytes);
    Frame frame();
    Image image(Frame&,Planes* sensor=nullptr);
};
float unbounded(int v,unsigned depth,unsigned exponent);
float sample(int v,unsigned depth,unsigned exponent);
Image colorDisplay(const JxlInfo&,const Planes&,Bytes icc);
Image vardct(const Frame&,const JxlInfo&,Bits&,const std::array<float,3>&);
}
