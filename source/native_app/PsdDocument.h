// Native PSD/PSB document coverage. GPL-2.0-or-later.
#pragma once
#include "../native_codecs/psd/Psd.h"

namespace jpegsnoop::app {

struct PsdChannel {
    int id = 0;
    unsigned width = 0, height = 0, compression = 0;
    std::uint64_t offset = 0, bytes = 0;
    std::vector<std::uint8_t> samples;
};
struct PsdLayer {
    std::int32_t left = 0, top = 0;
    unsigned width = 0, height = 0;
    unsigned opacity = 0;
    bool hidden = false;
    std::vector<PsdChannel> channels;
};
struct PsdThumbnail {
    unsigned id = 0, width = 0, height = 0;
    std::vector<std::uint8_t> pixels;
};
struct PsdDocument {
    codecs::psd::Result merged;
    std::vector<PsdLayer> layers;
    std::vector<PsdThumbnail> thumbnails;
    std::uint64_t layerSampleBytes = 0;
    std::uint32_t layerChannels = 0;
    bool documentCovered = false;
};

// Document coverage is the native merged raster plus each declared pixel
// plane. It does not claim reconstruction of editable Photoshop operations.
[[nodiscard]] PsdDocument DecodePsdDocument(std::span<const std::uint8_t> bytes,
                                          const codecs::psd::Options& options = {}) noexcept;

} // namespace jpegsnoop::app
