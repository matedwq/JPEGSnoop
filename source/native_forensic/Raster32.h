// JPEGsnoop bounded bottom-up BGRX storage. GPL-2.0-or-later.
// Layout and allocation contract match the P2.4 qualified 32-bit DIB service.
// Rendering is supplied by the frontend; this header has no GDI dependency.
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <memory>
#include <new>

namespace jpegsnoop::forensic {
struct RasterHeader {
    std::uint32_t size = 40;
    std::int32_t width = 0, height = 0;
    std::uint16_t planes = 1, bits = 32;
    std::uint32_t compression = 0, imageBytes = 0;
    std::int32_t xPixelsPerMeter = 1000, yPixelsPerMeter = 1000;
    std::uint32_t colorsUsed = 0, colorsImportant = 0;
};
static_assert(sizeof(RasterHeader) == 40);

class Raster32 final {
public:
    static constexpr std::uint64_t allocation_limit = 512ULL * 1024 * 1024;
    static constexpr std::size_t allocation_overhead = 48;
    bool CreateDIB(std::uint32_t width, std::uint32_t height, unsigned short bits) noexcept {
        if (storage_ || !width || !height || bits != 32 || width > INT32_MAX || height > INT32_MAX) return false;
        const std::uint64_t row = static_cast<std::uint64_t>(width) * 4;
        if (height > (allocation_limit - allocation_overhead) / row) return false;
        const auto bytes = static_cast<std::size_t>(allocation_overhead + row * height);
        std::unique_ptr<std::uint8_t[]> data(new (std::nothrow) std::uint8_t[bytes]);
        if (!data) return false;
        std::memset(data.get(), 0, bytes);
        RasterHeader header;
        header.width = static_cast<std::int32_t>(width);
        header.height = static_cast<std::int32_t>(height);
        std::memcpy(data.get(), &header, sizeof(header));
        storage_ = std::move(data);
        return true;
    }
    void Kill() noexcept { storage_.reset(); }
    int GetDIBCols() const noexcept { return 0; }
    void* GetDIBBitArray() const noexcept { return storage_ ? storage_.get() + sizeof(RasterHeader) : nullptr; }
    const RasterHeader* Header() const noexcept { return reinterpret_cast<const RasterHeader*>(storage_.get()); }
private:
    std::unique_ptr<std::uint8_t[]> storage_;
};
} // namespace jpegsnoop::forensic
