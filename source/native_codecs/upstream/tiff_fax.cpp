#include "tiff_fax.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>
namespace cpv {
namespace {
[[noreturn]] void bad(){throw std::runtime_error("invalid or unsupported TIFF");}
struct Code{unsigned bits,length,run;};
// Standardized T.4 codewords, transcribed from TIFF Rev 4 tables 1/2
// and the common extended makeup table (no third-party decoder code).
constexpr Code white[]={
    {0b00110101,8,0},
    {0b000111,6,1},
    {0b0111,4,2},
    {0b1000,4,3},
    {0b1011,4,4},
    {0b1100,4,5},
    {0b1110,4,6},
    {0b1111,4,7},
    {0b10011,5,8},
    {0b10100,5,9},
    {0b00111,5,10},
    {0b01000,5,11},
    {0b001000,6,12},
    {0b000011,6,13},
    {0b110100,6,14},
    {0b110101,6,15},
    {0b101010,6,16},
    {0b101011,6,17},
    {0b0100111,7,18},
    {0b0001100,7,19},
    {0b0001000,7,20},
    {0b0010111,7,21},
    {0b0000011,7,22},
    {0b0000100,7,23},
    {0b0101000,7,24},
    {0b0101011,7,25},
    {0b0010011,7,26},
    {0b0100100,7,27},
    {0b0011000,7,28},
    {0b00000010,8,29},
    {0b00000011,8,30},
    {0b00011010,8,31},
    {0b00011011,8,32},
    {0b00010010,8,33},
    {0b00010011,8,34},
    {0b00010100,8,35},
    {0b00010101,8,36},
    {0b00010110,8,37},
    {0b00010111,8,38},
    {0b00101000,8,39},
    {0b00101001,8,40},
    {0b00101010,8,41},
    {0b00101011,8,42},
    {0b00101100,8,43},
    {0b00101101,8,44},
    {0b00000100,8,45},
    {0b00000101,8,46},
    {0b00001010,8,47},
    {0b00001011,8,48},
    {0b01010010,8,49},
    {0b01010011,8,50},
    {0b01010100,8,51},
    {0b01010101,8,52},
    {0b00100100,8,53},
    {0b00100101,8,54},
    {0b01011000,8,55},
    {0b01011001,8,56},
    {0b01011010,8,57},
    {0b01011011,8,58},
    {0b01001010,8,59},
    {0b01001011,8,60},
    {0b00110010,8,61},
    {0b00110011,8,62},
    {0b00110100,8,63},
    {0b11011,5,64},
    {0b10010,5,128},
    {0b010111,6,192},
    {0b0110111,7,256},
    {0b00110110,8,320},
    {0b00110111,8,384},
    {0b01100100,8,448},
    {0b01100101,8,512},
    {0b01101000,8,576},
    {0b01100111,8,640},
    {0b011001100,9,704},
    {0b011001101,9,768},
    {0b011010010,9,832},
    {0b011010011,9,896},
    {0b011010100,9,960},
    {0b011010101,9,1024},
    {0b011010110,9,1088},
    {0b011010111,9,1152},
    {0b011011000,9,1216},
    {0b011011001,9,1280},
    {0b011011010,9,1344},
    {0b011011011,9,1408},
    {0b010011000,9,1472},
    {0b010011001,9,1536},
    {0b010011010,9,1600},
    {0b011000,6,1664},
    {0b010011011,9,1728},
    {0b00000001000,11,1792},
    {0b00000001100,11,1856},
    {0b00000001101,11,1920},
    {0b000000010010,12,1984},
    {0b000000010011,12,2048},
    {0b000000010100,12,2112},
    {0b000000010101,12,2176},
    {0b000000010110,12,2240},
    {0b000000010111,12,2304},
    {0b000000011100,12,2368},
    {0b000000011101,12,2432},
    {0b000000011110,12,2496},
    {0b000000011111,12,2560}
};
constexpr Code black[]={
    {0b0000110111,10,0},
    {0b010,3,1},
    {0b11,2,2},
    {0b10,2,3},
    {0b011,3,4},
    {0b0011,4,5},
    {0b0010,4,6},
    {0b00011,5,7},
    {0b000101,6,8},
    {0b000100,6,9},
    {0b0000100,7,10},
    {0b0000101,7,11},
    {0b0000111,7,12},
    {0b00000100,8,13},
    {0b00000111,8,14},
    {0b000011000,9,15},
    {0b0000010111,10,16},
    {0b0000011000,10,17},
    {0b0000001000,10,18},
    {0b00001100111,11,19},
    {0b00001101000,11,20},
    {0b00001101100,11,21},
    {0b00000110111,11,22},
    {0b00000101000,11,23},
    {0b00000010111,11,24},
    {0b00000011000,11,25},
    {0b000011001010,12,26},
    {0b000011001011,12,27},
    {0b000011001100,12,28},
    {0b000011001101,12,29},
    {0b000001101000,12,30},
    {0b000001101001,12,31},
    {0b000001101010,12,32},
    {0b000001101011,12,33},
    {0b000011010010,12,34},
    {0b000011010011,12,35},
    {0b000011010100,12,36},
    {0b000011010101,12,37},
    {0b000011010110,12,38},
    {0b000011010111,12,39},
    {0b000001101100,12,40},
    {0b000001101101,12,41},
    {0b000011011010,12,42},
    {0b000011011011,12,43},
    {0b000001010100,12,44},
    {0b000001010101,12,45},
    {0b000001010110,12,46},
    {0b000001010111,12,47},
    {0b000001100100,12,48},
    {0b000001100101,12,49},
    {0b000001010010,12,50},
    {0b000001010011,12,51},
    {0b000000100100,12,52},
    {0b000000110111,12,53},
    {0b000000111000,12,54},
    {0b000000100111,12,55},
    {0b000000101000,12,56},
    {0b000001011000,12,57},
    {0b000001011001,12,58},
    {0b000000101011,12,59},
    {0b000000101100,12,60},
    {0b000001011010,12,61},
    {0b000001100110,12,62},
    {0b000001100111,12,63},
    {0b0000001111,10,64},
    {0b000011001000,12,128},
    {0b000011001001,12,192},
    {0b000001011011,12,256},
    {0b000000110011,12,320},
    {0b000000110100,12,384},
    {0b000000110101,12,448},
    {0b0000001101100,13,512},
    {0b0000001101101,13,576},
    {0b0000001001010,13,640},
    {0b0000001001011,13,704},
    {0b0000001001100,13,768},
    {0b0000001001101,13,832},
    {0b0000001110010,13,896},
    {0b0000001110011,13,960},
    {0b0000001110100,13,1024},
    {0b0000001110101,13,1088},
    {0b0000001110110,13,1152},
    {0b0000001110111,13,1216},
    {0b0000001010010,13,1280},
    {0b0000001010011,13,1344},
    {0b0000001010100,13,1408},
    {0b0000001010101,13,1472},
    {0b0000001011010,13,1536},
    {0b0000001011011,13,1600},
    {0b0000001100100,13,1664},
    {0b0000001100101,13,1728},
    {0b00000001000,11,1792},
    {0b00000001100,11,1856},
    {0b00000001101,11,1920},
    {0b000000010010,12,1984},
    {0b000000010011,12,2048},
    {0b000000010100,12,2112},
    {0b000000010101,12,2176},
    {0b000000010110,12,2240},
    {0b000000010111,12,2304},
    {0b000000011100,12,2368},
    {0b000000011101,12,2432},
    {0b000000011110,12,2496},
    {0b000000011111,12,2560}
};

struct Bits{
    std::span<const std::uint8_t> data;
    bool reverse;std::size_t pos=0;
    std::size_t remaining()const{return data.size()*8-pos;}
    unsigned bit(){
        if(!remaining())bad();
        auto p=pos++;
        return (data[p/8]>>(reverse?p%8:7-p%8))&1u;
    }
    void align(){while(pos%8)(void)bit();}
    bool padding()const{
        if(remaining()>7)return false;
        auto copy=*this;while(copy.remaining())if(copy.bit())return false;
        return true;
    }
    void eol(bool aligned){
        unsigned n=0;
        while(!bit()){if(++n>18)bad();}
        if(n<11||(!aligned&&n!=11)||(aligned&&pos%8))bad();
    }
};
struct Trie{
    struct Node{int child[2]{-1,-1};int run=-1;};
    std::array<Node,1024> nodes{};unsigned used=1;
    template<std::size_t N>explicit Trie(const Code(&codes)[N]){
        for(auto c:codes){
            unsigned p=0;
            for(unsigned n=c.length;n;--n){
                unsigned b=(c.bits>>(n-1))&1u;
                if(nodes[p].child[b]<0){
                    if(used>=nodes.size())bad();
                    nodes[p].child[b]=static_cast<int>(used++);
                }
                p=static_cast<unsigned>(nodes[p].child[b]);
            }
            nodes[p].run=static_cast<int>(c.run);
        }
    }
    unsigned read(Bits& b)const{
        unsigned p=0;
        for(unsigned n=0;n<13;++n){
            int next=nodes[p].child[b.bit()];if(next<0)bad();
            p=static_cast<unsigned>(next);
            if(nodes[p].run>=0)return static_cast<unsigned>(nodes[p].run);
        }
        bad();
    }
};
unsigned run(Bits& bits,bool color,unsigned remaining){
    static const Trie w(white),b(black);
    unsigned sum=0;
    for(;;){
        const auto n=(color?b:w).read(bits);
        if(n>remaining-sum)bad();
        sum+=n;if(n<64)return sum;
    }
}
void paint(std::span<std::uint8_t> row,unsigned begin,unsigned end,bool blackRun){
    if(!blackRun)return;
    while(begin<end&&begin%8){row[begin/8]|=std::uint8_t(128u>>(begin%8));++begin;}
    while(end-begin>=8){row[begin/8]=255;begin+=8;}
    while(begin<end){row[begin/8]|=std::uint8_t(128u>>(begin%8));++begin;}
}
void one(Bits& b,std::span<std::uint8_t> row,unsigned width){
    unsigned x=0;bool color=false;
    for(unsigned steps=0;x<width;++steps){
        if(steps>width+1)bad();
        auto n=run(b,color,width-x);
        if(!n&&steps!=0)bad();
        paint(row,x,x+n,color);x+=n;color=!color;
    }
}
enum class Mode{vertical,horizontal,pass};
struct Command{Mode mode;int delta;};
Command command(Bits& b){
    if(b.bit())return {Mode::vertical,0};
    if(b.bit())return {Mode::vertical,b.bit()?1:-1};
    if(b.bit())return {Mode::horizontal,0};
    if(b.bit())return {Mode::pass,0};
    if(b.bit())return {Mode::vertical,b.bit()?2:-2};
    if(b.bit())return {Mode::vertical,b.bit()?3:-3};
    // Extension/uncompressed mode and EOL inside a row are unsupported.
    bad();
}
void two(Bits& b,std::span<std::uint8_t> row,unsigned width,const std::vector<unsigned>& ref){
    unsigned x=0;bool color=false,initial=true;
    for(unsigned steps=0;x<width;++steps){
        if(steps>2*width+8)bad();
        auto it=initial?std::lower_bound(ref.begin(),ref.end(),x):std::upper_bound(ref.begin(),ref.end(),x);
        auto idx=static_cast<std::size_t>(it-ref.begin());
        if((idx%2)!=unsigned(color))++idx;
        auto b1=idx<ref.size()?ref[idx]:width;
        auto b2=idx+1<ref.size()?ref[idx+1]:width;
        auto c=command(b);
        if(c.mode==Mode::pass){
            if(b2<=x)bad();
            paint(row,x,b2,color);x=b2;
        }else if(c.mode==Mode::horizontal){
            auto a=run(b,color,width-x),n=run(b,!color,width-x-a);
            if(!a&&!n)bad();
            paint(row,x,x+a,color);paint(row,x+a,x+a+n,!color);x+=a+n;
        }else{
            auto a=static_cast<int>(b1)+c.delta;
            if(a<static_cast<int>(x)||a>static_cast<int>(width))bad();
            if(a==static_cast<int>(x)&&!initial)bad();
            paint(row,x,static_cast<unsigned>(a),color);x=static_cast<unsigned>(a);color=!color;
        }
        initial=false;
    }
}
}
std::vector<std::uint8_t> decode_tiff_fax(std::span<const std::uint8_t> data,
    unsigned width,unsigned rows,unsigned compression,unsigned options,unsigned fill){
    if(data.empty()||data.size()>256u*1024u*1024u||!width||width>262144||!rows||
       std::uint64_t(width)*rows>128u*1024u*1024u||(fill!=1&&fill!=2)||
       (compression!=2&&compression!=3&&compression!=4)||
       (compression==3?(options&~5u)!=0:options!=0))bad();
    const std::size_t stride=(width+7u)/8;
    std::vector<std::uint8_t> result(stride*rows);
    Bits b{data,fill==2};std::vector<unsigned> ref;
    for(unsigned y=0;y<rows;++y){
        auto row=std::span(result).subspan(std::size_t(y)*stride,stride);
        bool isOne=compression==2;
        if(compression==3){
            b.eol((options&4)!=0);
            isOne=!(options&1)||b.bit()!=0;
            if(y==0&&!isOne)bad();
        }
        if(isOne)one(b,row,width);else two(b,row,width,ref);
        if(compression==2)b.align();
        if(compression==4||(compression==3&&(options&1))){
            ref.clear();bool prev=false;
            for(unsigned x=0;x<width;++x){
                bool v=(row[x/8]&(128u>>(x%8)))!=0;
                if(v!=prev){ref.push_back(x);prev=v;}
            }
        }
    }
    if(compression==2){if(b.remaining())bad();}
    else if(!b.padding()){
        if(compression==4){b.eol(false);b.eol(false);}
        else for(unsigned i=0;i<6;++i){
            b.eol((options&4)!=0);
            if((options&1)&&!b.bit())bad();
        }
        if(!b.padding())bad();
    }
    return result;
}
}
