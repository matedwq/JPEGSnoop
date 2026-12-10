// Research probe: serialize exact RGBA pixels and animation timing.
#include <cstdio>
#include <chrono>
#include <cstring>
#include <fstream>
#include <vector>
#include <iterator>
#include "../third_party/libwebp/include/webp/decode.h"
#include "../third_party/libwebp/include/webp/demux.h"
int main(int argc,char**argv){
    if(argc!=3 && (argc!=4 || std::strcmp(argv[3],"--benchmark")!=0))return 64;
    std::ifstream f(argv[1],std::ios::binary);
    std::vector<unsigned char> bytes((std::istreambuf_iterator<char>(f)),{});
    if(bytes.empty())return 65;
    FILE*out=nullptr;if(fopen_s(&out,argv[2],"wb")||!out)return 66;
    auto number=[&](unsigned n){return fwrite(&n,4,1,out)==1;};
    WebPBitstreamFeatures feat{};
    if(WebPGetFeatures(bytes.data(),bytes.size(),&feat)!=VP8_STATUS_OK){fclose(out);return 67;}
    if(argc==4){
        if(feat.has_animation){fclose(out);return 71;}
        std::vector<uint8_t> pixels(size_t(feat.width)*feat.height*4);
        auto decode=[&](){return WebPDecodeRGBAInto(bytes.data(),bytes.size(),pixels.data(),pixels.size(),feat.width*4)!=nullptr;};
        if(!decode()){fclose(out);return 72;}
        constexpr unsigned rounds=16;
        unsigned long long checksum=0;
        const auto start=std::chrono::steady_clock::now();
        for(unsigned i=0;i<rounds;++i){
            if(!decode()){fclose(out);return 73;}
            checksum+=pixels[(size_t(i)*104729)%pixels.size()];
        }
        const double elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
        const bool ok=fprintf(out,"%.12f %llu\n",elapsed,checksum)>0;
        return fclose(out)==0&&ok?0:74;
    }
    bool ok=number(feat.width)&&number(feat.height)&&number(feat.has_alpha)&&number(feat.has_animation)&&number(feat.format);
    if(feat.has_animation){
        WebPData data{bytes.data(),bytes.size()};WebPAnimDecoderOptions opt{};
        if(!WebPAnimDecoderOptionsInit(&opt)){fclose(out);return 68;}
        WebPAnimDecoder*d=WebPAnimDecoderNew(&data,&opt);WebPAnimInfo info{};
        if(!d||!WebPAnimDecoderGetInfo(d,&info)){if(d)WebPAnimDecoderDelete(d);fclose(out);return 69;}
        ok=ok&&number(info.canvas_width)&&number(info.canvas_height)&&number(info.loop_count)&&number(info.bgcolor)&&number(info.frame_count);
        size_t size=size_t(info.canvas_width)*info.canvas_height*4;
        unsigned count=0;
        while(ok&&WebPAnimDecoderHasMoreFrames(d)){uint8_t*p=nullptr;int ts=0;ok=WebPAnimDecoderGetNext(d,&p,&ts)&&p&&number(ts)&&fwrite(p,1,size,out)==size;++count;}
        ok=ok&&count==info.frame_count;WebPAnimDecoderDelete(d);
    }else{
        std::vector<uint8_t> pixels(size_t(feat.width)*feat.height*4);
        ok=ok&&WebPDecodeRGBAInto(bytes.data(),bytes.size(),pixels.data(),pixels.size(),feat.width*4)&&fwrite(pixels.data(),1,pixels.size(),out)==pixels.size();
    }
    return fclose(out)==0&&ok?0:70;
}
