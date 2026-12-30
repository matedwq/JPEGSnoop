// Fixture producer only. libwebp 1.5.0, never linked to JPEGsnoop.
// g++ -std=c++23 -O2 tests/N13WebpEncode.cpp -lwebp -o make-webp
// ./make-webp tests/N13WebpStreams.dat
#include <webp/encode.h>
#include <array>
#include <cstdint>
#include <fstream>
#include <stdexcept>
#include <vector>

static void require(bool condition) {
    if (!condition) throw std::runtime_error("fixture encoding failed");
}
int main(int argc, char** argv) {
    require(argc == 2 && WebPGetEncoderVersion() == 0x010500);
    std::ofstream out(argv[1], std::ios::binary);
    using Size = std::array<unsigned, 2>;
    constexpr Size sizes[]{{1,1},{1,19},{17,1},{3,5},{7,9},{16,16},{17,17},{31,22},
                           {33,31},{13,19},{64,65},{127,63},{128,129},{257,34}};
    for (unsigned i = 0; i < 112; ++i) {
        const auto [w, h] = sizes[i % 14];
        const auto pattern = i / 14;
        std::vector<std::uint8_t> rgba;
        std::uint32_t state = 38137 + i;
        for (unsigned y = 0; y < h; ++y) for (unsigned x = 0; x < w; ++x) {
            state = (1664525 * state + 1013904223u);
            const auto n = x + 13*y;
            const auto k = pattern == 0 ? n % 2 : pattern == 1 ? n % 4 : pattern == 2 ? n % 17 :
                           pattern == 3 ? n % 251 : pattern == 4 ? x*11+y*3 :
                           pattern == 5 ? (x^y) : pattern == 6 ? (x/5 + y/3)*29 : state >> 8;
            const unsigned a[]{0,1,2,63,127,128,129,191,253,254,255};
            const unsigned alpha = pattern == 0 || pattern == 4 || pattern == 7 ? 255 :
                                   pattern == 5 ? (x+y*2)%256 : a[k%11];
            for (const auto value : {k*23+1, k*11+73, k*37+117, alpha})
                rgba.push_back(static_cast<std::uint8_t>(value));
        }
        for (unsigned lossless : {1u, 0u}) {
            WebPConfig config;
            require(WebPConfigInit(&config) != 0);
            config.lossless = lossless;
            config.exact = 1;
            config.method = static_cast<int>((i + pattern) % 7);
            config.quality = static_cast<float>((i * 31) % 101);
            config.alpha_compression = (i % 5) != 0;
            config.alpha_filtering = static_cast<int>(i % 3);
            config.partitions = static_cast<int>((i / 2) % 4);
            config.low_memory = 1; // Keep partitioning even for high methods.
            config.filter_type = static_cast<int>(i % 2);
            config.filter_strength = static_cast<int>((i*7)%101);
            config.filter_sharpness = static_cast<int>(i%8);
            config.segments = 1+static_cast<int>((i/3)%4);
            require(WebPValidateConfig(&config) != 0);
            WebPPicture image;
            require(WebPPictureInit(&image) != 0);
            image.width = w; image.height = h; image.use_argb = 1;
            WebPMemoryWriter encoded;
            WebPMemoryWriterInit(&encoded);
            image.writer = WebPMemoryWrite; image.custom_ptr = &encoded;
            require(WebPPictureImportRGBA(&image, rgba.data(), static_cast<int>(w*4)) != 0);
            require(WebPEncode(&config, &image) != 0);
            out.write(reinterpret_cast<const char*>(encoded.mem), static_cast<std::streamsize>(encoded.size));
            WebPMemoryWriterClear(&encoded);
            WebPPictureFree(&image);
        }
    }
    out.close();
    require(out.good());
}
