// Exact active layout and hit-test rules extracted from ImgDecode/ViewImg.
// Derived from JPEGsnoop, Copyright (C) 2017 Calvin Hass. GPL-2.0-or-later.
#include "NativeImageModel.h"

#include <algorithm>
#include <cmath>
#include <limits>

namespace jpegsnoop::ui {
namespace {
constexpr std::int32_t leftBorder = 10;
constexpr std::int32_t bottomBorder = 10;
constexpr std::int32_t titleHeight = 20;
constexpr auto maximum = (std::numeric_limits<std::int32_t>::max)();

bool Scaled(std::int32_t value, float zoom, std::int32_t& result) noexcept {
    const float scaled = static_cast<float>(value) * zoom;
    if (value < 0 || !std::isfinite(scaled) || scaled < 0 ||
        static_cast<double>(scaled) > static_cast<double>(maximum - 32)) return false;
    result = static_cast<std::int32_t>(scaled);
    return true;
}

bool Place(forensic::Rect base, std::int32_t& cursor, std::int32_t& title,
           forensic::Rect& rectangle) noexcept {
    const auto height = static_cast<std::int64_t>(base.bottom) - base.top;
    if (base.left < 0 || base.top < 0 || base.right < base.left || height < 0) return false;
    const auto newTop = static_cast<std::int64_t>(cursor) + titleHeight;
    const auto next = newTop + height + bottomBorder;
    if (next > maximum || static_cast<std::int64_t>(base.right) + leftBorder > maximum ||
        static_cast<std::int64_t>(base.bottom) + newTop > maximum) return false;
    title = cursor;
    rectangle = {base.left + leftBorder, static_cast<std::int32_t>(base.top + newTop),
                 base.right + leftBorder, static_cast<std::int32_t>(base.bottom + newTop)};
    cursor = static_cast<std::int32_t>(next);
    return true;
}
} // namespace

bool MeasurePreview(const forensic::PreviewSnapshot& snapshot, PreviewLayout& layout) noexcept {
    PreviewLayout next;
    std::int32_t cursor = 10;
    if (snapshot.imageReady) {
        if (!std::isfinite(snapshot.zoom) || snapshot.zoom <= 0 || !snapshot.image.Valid()) return false;
        std::int32_t width = 0, height = 0;
        if (!Scaled(snapshot.imageBase.right, snapshot.zoom, width) ||
            !Scaled(snapshot.imageBase.bottom, snapshot.zoom, height) ||
            !Place({0, 0, width, height}, cursor, next.imageTitleTop, next.image)) return false;
        next.imageShown = true;
        next.page.cx = (std::max)(600, next.image.right) + leftBorder;
    }
    if (snapshot.histogramsEnabled && snapshot.histogramRgbReady) {
        if (!snapshot.histogramRgb.Valid() ||
            !Place(snapshot.histogramRgbBase, cursor, next.rgbTitleTop, next.histogramRgb)) return false;
        next.rgbShown = true;
    }
    if (snapshot.histogramsEnabled && snapshot.histogramYReady) {
        if (!snapshot.histogramY.Valid() ||
            !Place(snapshot.histogramYBase, cursor, next.yTitleTop, next.histogramY)) return false;
        next.yShown = true;
    }
    next.page.cy = cursor;
    layout = next;
    return true;
}

std::wstring PreviewTitle(const forensic::PreviewSnapshot& snapshot) {
    std::wstring title;
    if (!snapshot.imageIsJpeg) title = L"Image";
    else {
        title = L"Image (";
        switch (snapshot.mode) {
        case 1: title += L"RGB"; break;
        case 2: title += L"YCC"; break;
        case 3: title += L"R"; break;
        case 4: title += L"G"; break;
        case 5: title += L"B"; break;
        case 6: title += L"Y"; break;
        case 7: title += L"Cb"; break;
        case 8: title += L"Cr"; break;
        default: title += L"???"; break;
        }
        title += snapshot.decodeAc ? L", DC+AC)" : L", DC)";
    }
    switch (snapshot.zoomMode) {
    case 1: title += L" @ 12.5% (1/8)"; break;
    case 2: title += L" @ 25% (1/4)"; break;
    case 3: title += L" @ 50% (1/2)"; break;
    case 4: title += L" @ 100% (1:1)"; break;
    case 5: title += L" @ 150% (3:2)"; break;
    case 6: title += L" @ 200% (2:1)"; break;
    case 7: title += L" @ 300% (3:1)"; break;
    case 8: title += L" @ 400% (4:1)"; break;
    case 9: title += L" @ 800% (8:1)"; break;
    default: break;
    }
    return title;
}

bool HitPreview(const forensic::PreviewSnapshot& snapshot, const PreviewLayout& layout,
                forensic::Point clientPoint, forensic::Point scroll,
                forensic::Point& pixel) noexcept {
    pixel = {};
    if (!layout.imageShown || !snapshot.imageReady || !snapshot.imageIsJpeg ||
        !std::isfinite(snapshot.zoom) || snapshot.zoom <= 0)
        return false;
    const auto x = static_cast<std::int64_t>(clientPoint.x) + scroll.x - layout.image.left;
    const auto y = static_cast<std::int64_t>(clientPoint.y) + scroll.y - layout.image.top;
    const auto width = static_cast<std::int64_t>(layout.image.right) - layout.image.left;
    const auto height = static_cast<std::int64_t>(layout.image.bottom) - layout.image.top;
    if (x < 0 || y < 0 || x >= width || y >= height) return false;
    const float px = static_cast<float>(x) / snapshot.zoom;
    const float py = static_cast<float>(y) / snapshot.zoom;
    if (!std::isfinite(px) || !std::isfinite(py) || px < 0 || py < 0 ||
        static_cast<double>(px) > maximum || static_cast<double>(py) > maximum ||
        static_cast<double>(px) >= snapshot.image.header.width ||
        static_cast<double>(py) >= snapshot.image.header.height) return false;
    pixel = {static_cast<std::int32_t>(px), static_cast<std::int32_t>(py)};
    return true;
}

void ImageScrollMetrics::SetTotal(forensic::Size size) noexcept {
    total = {(std::max)(0, size.cx), (std::max)(0, size.cy)};
    page = {total.cx / 10, total.cy / 10};
    line = {page.cx / 10, page.cy / 10};
}

forensic::Point ImageScrollMetrics::Clamp(forensic::Point requested, forensic::Size client) const noexcept {
    const auto maximumX = (std::max)(0, total.cx - (std::max)(0, client.cx));
    const auto maximumY = (std::max)(0, total.cy - (std::max)(0, client.cy));
    return {(std::clamp)(requested.x, 0, maximumX), (std::clamp)(requested.y, 0, maximumY)};
}
} // namespace jpegsnoop::ui
