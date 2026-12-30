// Independent Linux oracle. No JPEGsnoop header or object is linked.
// Compares the retained packet from each product probe with libwebp + demux.
#include <webp/decode.h>
#include <webp/demux.h>
#include <array>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <memory>
#include <stdexcept>
#include <vector>

namespace {
namespace fs = std::filesystem;
using Bytes = std::vector<std::uint8_t>;
void check(bool value, const char* why) {
    if (!value) throw std::runtime_error(why);
}
Bytes read(const fs::path& file) {
    std::ifstream input(file, std::ios::binary);
    check(input.good(), "open input");
    return Bytes(std::istreambuf_iterator<char>(input), {});
}
struct Cursor {
    Bytes bytes;
    std::size_t pos{};
    std::uint32_t word() {
        std::uint32_t value = 0;
        for (unsigned i = 0; i < 32; i += 8) value |= std::uint32_t(bytes.at(pos++)) << i;
        return value;
    }
    void compare(const std::uint8_t* p, std::size_t length, const char* label) {
        check(p && pos <= bytes.size() && length <= bytes.size()-pos, "incomplete plane");
        check(std::memcmp(bytes.data()+pos,p,length) == 0, label);
        pos += length;
    }
};
struct Totals {
    std::uint64_t files{}, frames{}, rectangles{}, canvases{}, yuv{}, metadata{}, controls{};
};
void verify(const fs::path& path, Totals& totals) {
    auto source = read(path);
    auto capture = path;
    Cursor c{read(capture.replace_extension(".frames"))};
    const auto w = c.word(), h = c.word(), extended = c.word(), animated = c.word();
    const auto alpha = c.word(), loop = c.word(), bg = c.word(), count = c.word();
    WebPBitstreamFeatures features{};
    check(WebPGetFeatures(source.data(),source.size(),&features) == VP8_STATUS_OK, "features");
    check(unsigned(features.width) == w && unsigned(features.height) == h &&
          unsigned(features.has_animation) == animated, "canvas features");
    WebPData data{source.data(),source.size()};
    WebPAnimDecoderOptions options;
    check(WebPAnimDecoderOptionsInit(&options), "decoder options");
    options.color_mode = MODE_BGRA;
    std::unique_ptr<WebPAnimDecoder, decltype(&WebPAnimDecoderDelete)> decoder(
        WebPAnimDecoderNew(&data,&options),WebPAnimDecoderDelete);
    WebPAnimInfo info{};
    check(decoder && WebPAnimDecoderGetInfo(decoder.get(),&info), "animation header");
    check(info.canvas_width == w && info.canvas_height == h && info.frame_count == count, "frame count");
    if (animated) check(loop == info.loop_count && bg == info.bgcolor, "loop count or background");
    const auto* dm = WebPAnimDecoderGetDemuxer(decoder.get());
    check(dm != nullptr, "demuxer");
    const auto flags = WebPDemuxGetI(dm, WEBP_FF_FORMAT_FLAGS);
    if (extended) check(bool(flags & ALPHA_FLAG) == bool(alpha), "alpha feature");
    for (const auto* tag : {"ICCP","EXIF","XMP "}) {
        const auto offset = c.word(), size = c.word();
        WebPChunkIterator it{};
        if (WebPDemuxGetChunk(dm, tag, 1, &it)) {
            check(it.num_chunks == 1 && it.chunk.size == size && std::uint64_t(offset)+size <= source.size() &&
                  it.chunk.bytes == source.data()+offset, "metadata offset or size");
            WebPDemuxReleaseChunkIterator(&it);
            ++totals.metadata;
        } else check(!offset && !size, "missing metadata");
    }
    int timestamp = 0;
    const auto first = c.pos;
    for (unsigned i = 1; i <= count; ++i) {
        WebPIterator it{};
        check(WebPDemuxGetFrame(dm,static_cast<int>(i),&it) && it.complete, "missing frame");
        const auto x = c.word(), y = c.word(), fw = c.word(), fh = c.word(), ms = c.word();
        const auto dispose = c.word(), replace = c.word(), lossless = c.word(), hint = c.word();
        const auto image = c.word(), size = c.word(), a = c.word(), asize = c.word();
        check(unsigned(it.frame_num)==i && unsigned(it.num_frames)==count && unsigned(it.x_offset)==x &&
              unsigned(it.y_offset)==y && unsigned(it.width)==fw && unsigned(it.height)==fh, "frame geometry");
        if (animated) {
            check(unsigned(it.duration)==ms && unsigned(it.dispose_method)==dispose &&
                  unsigned(it.blend_method)==replace, "ANMF controls");
            ++totals.controls;
        }
        const auto& fragment = it.fragment;
        const auto start = a ? a : image;
        check(start >= 8 && start <= source.size() && fragment.bytes == source.data()+start-8 &&
              std::uint64_t(image)+size <= start-8+fragment.size && (!a || std::uint64_t(a)+asize <= image-8),
              "frame extent");
        WebPBitstreamFeatures frame{};
        check(WebPGetFeatures(fragment.bytes,fragment.size,&frame) == VP8_STATUS_OK &&
              frame.format == (lossless ? 2 : 1) && unsigned(frame.has_alpha) == hint, "frame features");
        int width = 0, height = 0;
        std::unique_ptr<std::uint8_t,decltype(&WebPFree)> pixels(
            WebPDecodeBGRA(fragment.bytes,fragment.size,&width,&height),WebPFree);
        check(pixels && unsigned(width)==fw && unsigned(height)==fh, "decode rectangle");
        c.compare(pixels.get(),4ull*fw*fh,"BGRA rectangle");
        std::uint8_t* displayed{};
        int time{};
        timestamp += static_cast<int>(ms);
        check(WebPAnimDecoderHasMoreFrames(decoder.get()) &&
              WebPAnimDecoderGetNext(decoder.get(),&displayed,&time) && time == timestamp, "presentation time");
        c.compare(displayed,4ull*w*h,"BGRA canvas");
        if (!lossless) {
            for (int k=0; k<8; ++k) (void)c.word(); // Internal mode masks checked in Python.
            std::uint8_t *u{}, *v{};
            int stride{}, uv_stride{};
            std::unique_ptr<std::uint8_t,decltype(&WebPFree)> luma(WebPDecodeYUV(fragment.bytes,fragment.size,
                &width,&height,&u,&v,&stride,&uv_stride), WebPFree);
            check(luma && u && v && unsigned(width)==fw && unsigned(height)==fh, "decode YUV");
            for (const auto* plane : {luma.get(),u,v}) {
                const auto columns = plane==luma.get() ? width : (width+1)/2;
                const auto rows = plane==luma.get() ? height : (height+1)/2;
                const auto pitch = plane==luma.get() ? stride : uv_stride;
                for (int j=0; j<rows; ++j) c.compare(plane+j*pitch,columns,"YUV plane");
                totals.yuv += columns*rows;
            }
        }
        WebPDemuxReleaseIterator(&it);
        totals.rectangles += fw*fh;
        totals.canvases += w*h;
        ++totals.frames;
    }
    check(!WebPAnimDecoderHasMoreFrames(decoder.get()) && c.pos == c.bytes.size(), "excess data");
    if (animated) {
        WebPAnimDecoderReset(decoder.get());
        std::uint8_t* displayed{};
        int time{};
        c.pos = first+8;
        const auto fw = c.word(), fh = c.word(), delay = c.word();
        c.pos = first+52+4ull*fw*fh;
        check(WebPAnimDecoderGetNext(decoder.get(),&displayed,&time) && unsigned(time)==delay, "loop reset");
        c.compare(displayed,4ull*w*h,"loop start");
    }
    ++totals.files;
}
}
int main(int argc, char** argv) {
    std::string id;
    try {
        check(argc == 2, "expected capture folder");
        Totals t;
        while (std::getline(std::cin,id)) verify(fs::path(argv[1])/(id+".webp"),t);
        check(t.files > 0, "empty manifest");
        std::cout << t.files << " " << t.frames << " " << t.rectangles << " " << t.canvases << " "
                  << t.yuv << " " << t.metadata << " " << t.controls << "\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << id << " " << e.what() << '\n';
        return 1;
    }
}
