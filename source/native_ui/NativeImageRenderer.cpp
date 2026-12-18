// Active ViewOnDraw/overlay behavior, with real Win32 GDI resources.
// Derived from JPEGsnoop, Copyright (C) 2017 Calvin Hass. GPL-2.0-or-later.
#include "NativeImageRenderer.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>

namespace jpegsnoop::ui {
namespace {
template<class Handle> class OwnedGdi final {
public:
    explicit OwnedGdi(Handle value) noexcept : value_(value) {}
    ~OwnedGdi() { if (value_) ::DeleteObject(value_); }
    OwnedGdi(const OwnedGdi&) = delete;
    OwnedGdi& operator=(const OwnedGdi&) = delete;
    Handle Get() const noexcept { return value_; }
private:
    Handle value_;
};

class SelectedObject final {
public:
    SelectedObject(HDC dc, HGDIOBJ value) noexcept : dc_(dc), old_(::SelectObject(dc, value)) {}
    ~SelectedObject() { if (Valid()) ::SelectObject(dc_, old_); }
    bool Valid() const noexcept { return old_ && old_ != HGDI_ERROR; }
private:
    HDC dc_;
    HGDIOBJ old_;
};

class TransparentText final {
public:
    explicit TransparentText(HDC dc) noexcept : dc_(dc), old_(::SetBkMode(dc, TRANSPARENT)) {}
    ~TransparentText() { if (old_) ::SetBkMode(dc_, old_); }
    bool Valid() const noexcept { return old_ != 0; }
private:
    HDC dc_;
    int old_;
};

RECT Rectangle(forensic::Rect value) noexcept {
    return {value.left, value.top, value.right, value.bottom};
}

ImageRenderResult GdiFailure() noexcept {
    const auto error = ::GetLastError();
    return {ImageRenderStatus::gdi_failure, error ? error : ERROR_GEN_FAILURE};
}

bool CopyRaster(HDC dc, const forensic::PreviewRaster& raster,
                std::int32_t x, std::int32_t y, float zoom = 1.0f) noexcept {
    const float width = static_cast<float>(raster.header.width) * zoom;
    const float height = static_cast<float>(raster.header.height) * zoom;
    const auto maximum = static_cast<double>((std::numeric_limits<int>::max)());
    if (!raster.Valid() || !std::isfinite(width) || !std::isfinite(height) ||
        width < 0 || height < 0 || width > maximum || height > maximum) return false;
    BITMAPINFO information{};
    static_assert(sizeof(information.bmiHeader) == sizeof(raster.header));
    std::memcpy(&information.bmiHeader, &raster.header, sizeof(raster.header));
    const int oldMap = ::SetMapMode(dc, MM_TEXT);
    if (!oldMap) return false;
    const int stretch = ::SetStretchBltMode(dc, COLORONCOLOR);
    const int destinationWidth = static_cast<int>(width);
    const int destinationHeight = static_cast<int>(height);
    const int lines = !stretch ? -1 : (!destinationWidth || !destinationHeight) ? 0 :
        ::StretchDIBits(dc, x, y, destinationWidth, destinationHeight,
            0, 0, raster.header.width, raster.header.height, raster.pixels.data(), &information,
            DIB_RGB_COLORS, SRCCOPY);
    ::SetMapMode(dc, oldMap);
    // A fully clipped or zero-pixel downscaled image can legitimately report
    // zero lines. The original ViewOnDraw still draws its title and frame.
    return lines != -1;
}

bool Label(HDC dc, HBRUSH brush, const wchar_t* title, RECT rectangle) noexcept {
    if (!::FillRect(dc, &rectangle, brush)) return false;
    TransparentText transparent(dc);
    if (!transparent.Valid()) return false;
    ::OffsetRect(&rectangle, 5, 0);
    ::DrawTextW(dc, title, -1, &rectangle, DT_TOP | DT_NOPREFIX | DT_SINGLELINE);
    return true;
}

bool Frame(HDC dc, HBRUSH brush, forensic::Rect rectangle) noexcept {
    RECT bounds = Rectangle(rectangle);
    ::InflateRect(&bounds, 1, 1);
    return ::FrameRect(dc, &bounds, brush) != 0;
}

bool Line(HDC dc, int x0, int y0, int x1, int y1) noexcept {
    return ::MoveToEx(dc, x0, y0, nullptr) && ::LineTo(dc, x1, y1);
}

bool Grid(HDC dc, HPEN pen, const forensic::PreviewSnapshot& state, forensic::Rect rectangle) noexcept {
    SelectedObject selected(dc, pen);
    TransparentText transparent(dc);
    if (!selected.Valid() || !transparent.Valid()) return false;
    for (std::uint32_t column = 0; column < state.mcuColumns; ++column) {
        const auto x = static_cast<int>(static_cast<float>(column * state.mcuWidth) * state.zoom);
        if (!Line(dc, rectangle.left + x, rectangle.top, rectangle.left + x, rectangle.bottom)) return false;
    }
    for (std::uint32_t row = 0; row < state.mcuRows; ++row) {
        const auto y = static_cast<int>(static_cast<float>(row * state.mcuHeight) * state.zoom);
        if (!Line(dc, rectangle.left, rectangle.top + y, rectangle.right, rectangle.top + y)) return false;
    }
    return true;
}

bool GridBounds(const forensic::PreviewSnapshot& state, const PreviewLayout& layout) noexcept {
    if (!layout.imageShown) return true;
    const auto width = static_cast<std::uint64_t>(state.mcuColumns) * state.mcuWidth;
    const auto height = static_cast<std::uint64_t>(state.mcuRows) * state.mcuHeight;
    const auto maximum = static_cast<double>((std::numeric_limits<int>::max)());
    // All valid decoder grids fit their padded raster. Reject malformed
    // snapshots before unsigned multiplication, excessive loops or narrowing.
    if (state.mcuGrid && state.zoomMode >= 2 &&
        (width > static_cast<std::uint32_t>(state.image.header.width) ||
         height > static_cast<std::uint32_t>(state.image.header.height) ||
         (state.mcuColumns && !state.mcuWidth) || (state.mcuRows && !state.mcuHeight))) return false;
    const auto x = static_cast<float>(state.validWidth) * state.zoom;
    const auto y = static_cast<float>(state.validHeight) * state.zoom;
    return std::isfinite(x) && std::isfinite(y) &&
           static_cast<double>(x) + layout.image.left <= maximum &&
           static_cast<double>(y) + layout.image.top <= maximum;
}
} // namespace

ImageRenderResult RenderPreview(HDC destination, HFONT font,
                                const forensic::PreviewSnapshot& snapshot,
                                PreviewLayout& layout) {
    if (!destination || !font) return {ImageRenderStatus::invalid_target, ERROR_INVALID_HANDLE};
    PreviewLayout measured;
    if (!MeasurePreview(snapshot, measured) || !GridBounds(snapshot, measured))
        return {ImageRenderStatus::invalid_preview, ERROR_INVALID_DATA};
    OwnedGdi<HBRUSH> gray(::CreateSolidBrush(RGB(128, 128, 128)));
    OwnedGdi<HBRUSH> shadow(::CreateSolidBrush(RGB(210, 210, 210)));
    OwnedGdi<HBRUSH> shadowEdge(::CreateSolidBrush(RGB(240, 240, 240)));
    OwnedGdi<HBRUSH> label(::CreateSolidBrush(RGB(240, 240, 255)));
    OwnedGdi<HPEN> red(::CreatePen(PS_DOT, 1, RGB(255, 0, 0)));
    OwnedGdi<HPEN> grid(::CreatePen(PS_DOT, 1, RGB(32, 32, 32)));
    if (!gray.Get() || !shadow.Get() || !shadowEdge.Get() || !label.Get() || !red.Get() || !grid.Get())
        return GdiFailure();

    // Original ordering: all image shadows and histogram frames precede any
    // title/image drawing. This matters when a caller clips the supplied DC.
    if (measured.imageShown) {
        RECT rectangle = Rectangle(measured.image);
        ::OffsetRect(&rectangle, 4, 4);
        if (rectangle.right > rectangle.left && rectangle.bottom > rectangle.top &&
            !::FillRect(destination, &rectangle, shadow.Get())) return GdiFailure();
        ::InflateRect(&rectangle, 1, 1);
        if (!::FrameRect(destination, &rectangle, shadowEdge.Get())) return GdiFailure();
    }
    if (measured.rgbShown && !Frame(destination, gray.Get(), measured.histogramRgb)) return GdiFailure();
    if (measured.yShown && !Frame(destination, gray.Get(), measured.histogramY)) return GdiFailure();
    SelectedObject selectedFont(destination, font);
    if (!selectedFont.Valid()) return GdiFailure();

    if (measured.imageShown) {
        const auto title = PreviewTitle(snapshot);
        RECT calculated{};
        ::DrawTextW(destination, title.c_str(), -1, &calculated,
                    DT_CALCRECT | DT_TOP | DT_NOPREFIX | DT_SINGLELINE);
        const auto titleRight = static_cast<std::int64_t>(measured.image.left) + calculated.right - calculated.left + 10;
        if (titleRight > (std::numeric_limits<LONG>::max)())
            return {ImageRenderStatus::invalid_preview, ERROR_ARITHMETIC_OVERFLOW};
        RECT rectangle{measured.image.left, measured.imageTitleTop,
            (std::max)(static_cast<LONG>(measured.image.right), static_cast<LONG>(titleRight)), measured.image.top - 3};
        if (!Label(destination, label.Get(), title.c_str(), rectangle) ||
            !CopyRaster(destination, snapshot.image, measured.image.left, measured.image.top, snapshot.zoom))
            return GdiFailure();
        if (snapshot.validWidth && snapshot.validHeight) {
            SelectedObject selectedPen(destination, red.Get());
            if (!selectedPen.Valid()) return GdiFailure();
            const auto x = static_cast<int>(static_cast<float>(snapshot.validWidth) * snapshot.zoom);
            const auto y = static_cast<int>(static_cast<float>(snapshot.validHeight) * snapshot.zoom);
            if (!Line(destination, measured.image.left + x, measured.image.top,
                      measured.image.left + x, measured.image.top + y) ||
                !Line(destination, measured.image.left, measured.image.top + y,
                      measured.image.left + x, measured.image.top + y)) return GdiFailure();
        }
        // The real code uses zoom >= 25%, despite its older >100% comment.
        if (snapshot.mcuGrid && snapshot.zoomMode >= 2 && !Grid(destination, grid.Get(), snapshot, measured.image))
            return GdiFailure();
        // ViewMcuMarkedOverlay currently has no active drawing instructions.
        // Marker commands and their log output remain in the decoder owner.
        if (!Frame(destination, gray.Get(), measured.image)) return GdiFailure();
    }
    if (measured.rgbShown) {
        RECT rectangle{measured.histogramRgb.left, measured.rgbTitleTop,
                       measured.histogramRgb.right, measured.histogramRgb.top - 3};
        if (!Label(destination, label.Get(), L"Histogram (RGB)", rectangle) ||
            !CopyRaster(destination, snapshot.histogramRgb, measured.histogramRgb.left, measured.histogramRgb.top))
            return GdiFailure();
    }
    if (measured.yShown) {
        RECT rectangle{measured.histogramY.left, measured.yTitleTop,
                       measured.histogramY.right, measured.histogramY.top - 3};
        if (!Label(destination, label.Get(), L"Histogram (Y)", rectangle) ||
            !CopyRaster(destination, snapshot.histogramY, measured.histogramY.left, measured.histogramY.top))
            return GdiFailure();
    }
    layout = measured;
    return {};
}
} // namespace jpegsnoop::ui
