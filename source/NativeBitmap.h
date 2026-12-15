// JPEGsnoop native bitmap service, independent of MFC/ATL.
// SPDX-License-Identifier: GPL-2.0-or-later
// Provenance: tests/P24NativeBitmap.h at 7014162fd9c5cb6ba8859ef4ace8e2d57f93d897.
// Implementation from #pragma once onward is byte-identical to that trial.
// Supported contract: live 32-bpp bottom-up BI_RGB preview buffers.
// Original Dib.h/Dib.cpp and their attribution remain unchanged in source/.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <memory>
#include <new>
#include <utility>

namespace jpeg_bitmap {

struct Layout32 {
    std::size_t stride = 0;
    std::size_t pixel_bytes = 0;
    std::size_t allocation_bytes = 0;
};

class Dib32 final {
    std::unique_ptr<BYTE[]> storage_;
    BITMAPINFO* info() const noexcept {
        return reinterpret_cast<BITMAPINFO*>(storage_.get());
    }
public:
    static constexpr std::uint64_t allocation_limit = 512ULL * 1024 * 1024;
    static constexpr std::size_t allocation_overhead = sizeof(BITMAPINFOHEADER) + sizeof(RGBQUAD) + 4;

    Dib32() noexcept = default;
    ~Dib32() = default;
    Dib32(const Dib32&) = delete;
    Dib32& operator=(const Dib32&) = delete;
    Dib32(Dib32&&) noexcept = default;
    Dib32& operator=(Dib32&&) noexcept = default;

    // Validate without allocating. Rejected dimensions leave the output intact.
    // Division before multiplication prevents wraparound even for hostile DWORDs.
    static bool Describe(DWORD width, DWORD height, unsigned short bits, Layout32& result) noexcept {
        static_assert(sizeof(BITMAPINFOHEADER) == 40 && sizeof(RGBQUAD) == 4);
        if (!width || !height || bits != 32 ||
            width > static_cast<DWORD>((std::numeric_limits<LONG>::max)()) ||
            height > static_cast<DWORD>((std::numeric_limits<LONG>::max)())) return false;
        const std::uint64_t row = static_cast<std::uint64_t>(width) * sizeof(RGBQUAD);
        const std::uint64_t budget = allocation_limit - allocation_overhead;
        if (height > budget / row) return false;
        const auto pixels = row * height;
        result = {static_cast<std::size_t>(row), static_cast<std::size_t>(pixels),
                  static_cast<std::size_t>(allocation_overhead + pixels)};
        return true;
    }

    bool CreateDIB(DWORD width, DWORD height, unsigned short bits) noexcept {
        if (storage_) return false;
        Layout32 layout;
        if (!Describe(width, height, bits, layout)) return false;
        std::unique_ptr<BYTE[]> data(new (std::nothrow) BYTE[layout.allocation_bytes]);
        if (!data) return false;
        std::memset(data.get(), 0, layout.allocation_bytes);
        auto& header = reinterpret_cast<BITMAPINFO*>(data.get())->bmiHeader;
        header.biSize = sizeof(BITMAPINFOHEADER);
        header.biWidth = static_cast<LONG>(width);
        header.biHeight = static_cast<LONG>(height);
        header.biPlanes = 1;
        header.biBitCount = 32;
        header.biCompression = BI_RGB;
        header.biXPelsPerMeter = 1000;
        header.biYPelsPerMeter = 1000;
        // biSizeImage, biClrUsed, biClrImportant and all BGRX pixels stay zero.
        // Keep the historical allocation cap/overhead, although there is no
        // color table in this supported format and pixels begin at byte 40.
        storage_ = std::move(data);
        return true;
    }

    void Kill() noexcept { storage_.reset(); }
    int GetDIBCols() const noexcept { return 0; }
    void* GetDIBBitArray() const noexcept {
        return storage_ ? static_cast<void*>(storage_.get() + sizeof(BITMAPINFOHEADER)) : nullptr;
    }

    // The HDC is borrowed. Match the existing full-image SRCCOPY behavior:
    // bottom-up BGRX, float multiplication/truncation and COLORONCOLOR sampling.
    // Restore the map mode only; the old caller-visible stretch mode persists.
    bool CopyDIB(HDC destination, int x, int y, float scale = 1.0f) const noexcept {
        if (!storage_ || !destination || !std::isfinite(scale) || scale < 0.0f) return false;
        const auto& header = info()->bmiHeader;
        const float width = static_cast<float>(header.biWidth) * scale;
        const float height = static_cast<float>(header.biHeight) * scale;
        const double maximum = static_cast<double>((std::numeric_limits<int>::max)());
        if (!std::isfinite(width) || !std::isfinite(height) || width > maximum || height > maximum) return false;
        const int destination_width = static_cast<int>(static_cast<unsigned>(width));
        const int destination_height = static_cast<int>(static_cast<unsigned>(height));
        const int old_map = ::SetMapMode(destination, MM_TEXT);
        if (!old_map) return false;
        ::SetStretchBltMode(destination, COLORONCOLOR);
        const int lines = ::StretchDIBits(destination, x, y, destination_width, destination_height,
            0, 0, header.biWidth, header.biHeight, GetDIBBitArray(), info(), DIB_RGB_COLORS, SRCCOPY);
        ::SetMapMode(destination, old_map);
        return lines > 0;
    }
};

} // namespace jpeg_bitmap
