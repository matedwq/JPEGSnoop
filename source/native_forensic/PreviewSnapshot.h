// Read-only decoder preview borrowed by a frontend. GPL-2.0-or-later.
#pragma once

#include "Geometry.h"
#include "Raster32.h"
#include <cstdint>
#include <span>

namespace jpegsnoop::forensic {

struct PreviewRaster {
    RasterHeader header;
    std::span<const std::uint8_t> pixels;

    bool Valid() const noexcept {
        if (header.size != sizeof(RasterHeader) || header.width <= 0 || header.height <= 0 ||
            header.planes != 1 || header.bits != 32 || header.compression != 0 ||
            header.colorsUsed != 0) return false;
        const auto bytes = static_cast<std::uint64_t>(header.width) *
                           static_cast<std::uint64_t>(header.height) * 4;
        return bytes <= Raster32::allocation_limit - Raster32::allocation_overhead &&
               bytes <= pixels.size() && pixels.data();
    }

    static PreviewRaster Borrow(const Raster32& raster) noexcept {
        PreviewRaster result;
        if (!raster.Header()) return result;
        result.header = *raster.Header();
        if (result.header.width <= 0 || result.header.height <= 0) return result;
        const auto bytes = static_cast<std::uint64_t>(result.header.width) *
                           static_cast<std::uint64_t>(result.header.height) * 4;
        if (bytes > Raster32::allocation_limit - Raster32::allocation_overhead) return result;
        const auto* data = static_cast<const std::uint8_t*>(raster.GetDIBBitArray());
        if (data) result.pixels = {data, static_cast<std::size_t>(bytes)};
        return result;
    }
};

// Acquire and consume on the UI owner thread while no decoder mutation runs.
// Raster spans are borrowed: any decode, channel/level change or destruction
// can invalidate them. A frontend must not retain this value across that work.
// Placement and scrolling belong to the frontend, never to this snapshot.
struct PreviewSnapshot {
    PreviewRaster image, histogramRgb, histogramY;
    Rect imageBase, histogramRgbBase, histogramYBase;
    bool imageReady = false;
    bool imageIsJpeg = false;
    bool histogramsEnabled = false;
    bool histogramRgbReady = false;
    bool histogramYReady = false;
    bool decodeAc = true;
    bool mcuGrid = false;
    std::uint32_t mode = 1;
    std::uint32_t zoomMode = 1;
    float zoom = 0.125f;
    std::uint32_t validWidth = 0, validHeight = 0;
    std::uint32_t mcuWidth = 1, mcuHeight = 1;
    std::uint32_t mcuColumns = 0, mcuRows = 0;
};

} // namespace jpegsnoop::forensic
