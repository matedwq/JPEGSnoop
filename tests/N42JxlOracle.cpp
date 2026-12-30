// Offline synthetic libjxl encoder and independent frame decoder. Tests only.
#include <jxl/decode.h>
#ifdef GENERATE_JXL
#include <jxl/encode.h>
#endif
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <vector>
namespace fs=std::filesystem;
using Bytes=std::vector<std::uint8_t>;
void check(bool ok) { if (!ok) throw std::runtime_error("libjxl conformance check"); }

#ifdef GENERATE_JXL
void create(const fs::path& dest,unsigned pattern,unsigned channels,unsigned depth,unsigned orientation,
            bool lossless,unsigned frames,unsigned loops,bool crop) {
    auto handle=std::unique_ptr<JxlEncoder,decltype(&JxlEncoderDestroy)>(JxlEncoderCreate(nullptr),JxlEncoderDestroy);
    auto* enc=handle.get();
    check(enc);
    JxlBasicInfo info{};
    JxlEncoderInitBasicInfo(&info);
    info.xsize=57;info.ysize=39;
    info.bits_per_sample=depth;
    info.num_color_channels=channels>=3 ? 3u : 1u;
    info.num_extra_channels=channels-info.num_color_channels;
    info.alpha_bits=info.num_extra_channels ? depth : 0;
    info.uses_original_profile=lossless;
    info.orientation=static_cast<JxlOrientation>(orientation);
    if (frames>1) {
        info.have_animation=JXL_TRUE;
        info.animation.tps_numerator=1000;
        info.animation.tps_denominator=1;
        info.animation.num_loops=loops;
    }
    check(JxlEncoderSetBasicInfo(enc,&info)==JXL_ENC_SUCCESS);
    JxlColorEncoding color{};
    JxlColorEncodingSetToSRGB(&color,channels<=2);
    check(JxlEncoderSetColorEncoding(enc,&color)==JXL_ENC_SUCCESS);
    const JxlPixelFormat fmt{channels,depth==16 ? JXL_TYPE_UINT16 : JXL_TYPE_UINT8,JXL_LITTLE_ENDIAN,0};
    for (unsigned frame=0;frame<frames;++frame) {
        auto* settings=JxlEncoderFrameSettingsCreate(enc,nullptr);
        check(settings);
        check(JxlEncoderFrameSettingsSetOption(settings,JXL_ENC_FRAME_SETTING_EFFORT,5)==JXL_ENC_SUCCESS);
        check(JxlEncoderFrameSettingsSetOption(settings,JXL_ENC_FRAME_SETTING_MODULAR,lossless ? 1 : 0)==JXL_ENC_SUCCESS);
        if (lossless) {
            check(JxlEncoderSetFrameLossless(settings,JXL_TRUE)==JXL_ENC_SUCCESS);
            if (info.num_extra_channels)
                check(JxlEncoderFrameSettingsSetOption(settings,JXL_ENC_FRAME_SETTING_KEEP_INVISIBLE,1)==JXL_ENC_SUCCESS);
        } else check(JxlEncoderSetFrameDistance(settings,1.75f)==JXL_ENC_SUCCESS);
        unsigned width=info.xsize,height=info.ysize;
        if (frames>1) {
            JxlFrameHeader f{};
            JxlEncoderInitFrameHeader(&f);
            f.duration=std::array<unsigned,4>{50,70,120,20}[frame];
            if (crop && frame>0 && frame<3) {
                auto& layer=f.layer_info;
                layer.have_crop=JXL_TRUE;
                layer.crop_x0=static_cast<int>(frame)*6;
                layer.crop_y0=static_cast<int>(frame)*3;
                layer.xsize=width=31;layer.ysize=height=23;
                layer.blend_info.blendmode=frame==2 ? JXL_BLEND_BLEND : JXL_BLEND_REPLACE;
                layer.blend_info.alpha=0;
                layer.blend_info.source=0;
            }
            check(JxlEncoderSetFrameHeader(settings,&f)==JXL_ENC_SUCCESS);
        }
        Bytes data;
        for (unsigned y=0;y<height;++y) for (unsigned x=0;x<width;++x) {
            for (unsigned k=0;k<channels;++k) {
                const unsigned v=13*pattern+frame*73+x*9+y*3+k*47+((x*y+pattern*k)%67);
                if (depth==16) data.push_back(static_cast<std::uint8_t>(x*y+k));
                data.push_back(static_cast<std::uint8_t>(v));
            }
        }
        check(JxlEncoderAddImageFrame(settings,&fmt,data.data(),data.size())==JXL_ENC_SUCCESS);
    }
    JxlEncoderCloseInput(enc);
    Bytes output(1<<20);
    std::uint8_t* pos=output.data();
    std::size_t available=output.size();
    check(JxlEncoderProcessOutput(enc,&pos,&available)==JXL_ENC_SUCCESS);
    output.resize(output.size()-available);
    std::ofstream out(dest,std::ios::binary);
    out.write(reinterpret_cast<const char*>(output.data()),static_cast<std::streamsize>(output.size()));
    out.close();check(out.good());
}
int main(int argc,char** argv) {
    check(argc==2);
    const fs::path root=argv[1];
    fs::create_directories(root);
    unsigned id=0;
    for (auto depth:{8u,16u}) for (unsigned channels=1;channels<=4;++channels) {
        for (auto lossless:{true,false}) {
            ++id;
            create(root/(std::string(lossless ? "mod-" : "dct-")+std::to_string(depth)+"-"+std::to_string(channels)+".jxl"),
                   id,channels,depth,(id-1)%8+1,lossless,1,1,false);
        }
    }
    for (unsigned n=0;n<4;++n) {
        create(root/("animation-"+std::to_string(n)+".jxl"),21+n,4,8,1+n,n!=3,4,n,n==2);
    }
}
#else
void decode(const fs::path& file) {
    std::ifstream in(file,std::ios::binary);
    check(in.good());
    const Bytes input{std::istreambuf_iterator<char>(in),{}};
    auto handle=std::unique_ptr<JxlDecoder,decltype(&JxlDecoderDestroy)>(JxlDecoderCreate(nullptr),JxlDecoderDestroy);
    auto* dec=handle.get();
    check(dec);
    check(JxlDecoderSubscribeEvents(dec,JXL_DEC_BASIC_INFO|JXL_DEC_FRAME|JXL_DEC_FULL_IMAGE)==JXL_DEC_SUCCESS);
    check(JxlDecoderSetCoalescing(dec,JXL_TRUE)==JXL_DEC_SUCCESS);
    check(JxlDecoderSetUnpremultiplyAlpha(dec,JXL_TRUE)==JXL_DEC_SUCCESS);
    check(JxlDecoderSetInput(dec,input.data(),input.size())==JXL_DEC_SUCCESS);
    JxlDecoderCloseInput(dec);
    // The 8-bit convenience API can dither high-precision values.
    // Inspect the individual sRGB samples before display quantization.
    JxlPixelFormat fmt{4,JXL_TYPE_FLOAT,JXL_LITTLE_ENDIAN,0};
    JxlBasicInfo info{};
    Bytes pixels;
    std::ofstream out(file.string()+".rgba",std::ios::binary);
    std::vector<unsigned> delays;
    unsigned count=0;
    for (;;) {
        const auto status=JxlDecoderProcessInput(dec);
        if (status==JXL_DEC_SUCCESS) break;
        if (status==JXL_DEC_BASIC_INFO) {
            check(JxlDecoderGetBasicInfo(dec,&info)==JXL_DEC_SUCCESS);
            check(info.xsize && info.ysize && info.xsize<4096 && info.ysize<4096);
        } else if (status==JXL_DEC_FRAME) {
            JxlFrameHeader frame{};
            check(JxlDecoderGetFrameHeader(dec,&frame)==JXL_DEC_SUCCESS);
            delays.push_back(frame.duration);
        } else if (status==JXL_DEC_NEED_IMAGE_OUT_BUFFER) {
            std::size_t n=0;
            check(JxlDecoderImageOutBufferSize(dec,&fmt,&n)==JXL_DEC_SUCCESS && n==16ull*info.xsize*info.ysize);
            pixels.resize(n);
            check(JxlDecoderSetImageOutBuffer(dec,&fmt,pixels.data(),n)==JXL_DEC_SUCCESS);
        } else if (status==JXL_DEC_FULL_IMAGE) {
            ++count;
            check(!pixels.empty() && count==delays.size());
            out.write(reinterpret_cast<const char*>(pixels.data()),static_cast<std::streamsize>(pixels.size()));
        } else check(false);
    }
    out.close();check(out.good() && count==delays.size() && count);
    std::cout << info.xsize << ' ' << info.ysize << ' ' << info.bits_per_sample << ' ' << info.alpha_bits
              << ' ' << info.animation.num_loops << ' ' << info.animation.tps_numerator << ' ' << info.animation.tps_denominator;
    for (unsigned d:delays) std::cout << ' ' << d;
    std::cout << '\n';
}
int main(int argc,char** argv) {
    check(argc==2);
    decode(argv[1]);
}
#endif
