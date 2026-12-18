// Frontend-owned preview geometry; no window-system dependency.
// GPL-2.0-or-later.
#pragma once

#include "../native_forensic/PreviewSnapshot.h"
#include <cstdint>
#include <string>

namespace jpegsnoop::ui {

struct PreviewLayout {
    forensic::Rect image, histogramRgb, histogramY;
    forensic::Size page{610, 10};
    std::int32_t imageTitleTop = 0, rgbTitleTop = 0, yTitleTop = 0;
    bool imageShown = false, rgbShown = false, yShown = false;
};

// Preserve valid legacy float multiplication/truncation and spacing. Reject
// invalid geometry before any narrowing or pointer access. Failure leaves the
// supplied output unchanged, so it cannot publish a partially measured page.
bool MeasurePreview(const forensic::PreviewSnapshot& snapshot, PreviewLayout& layout) noexcept;
std::wstring PreviewTitle(const forensic::PreviewSnapshot& snapshot);

bool HitPreview(const forensic::PreviewSnapshot& snapshot, const PreviewLayout& layout,
                forensic::Point clientPoint, forensic::Point scroll,
                forensic::Point& pixel) noexcept;

struct ImageScrollMetrics {
    forensic::Size total{500, 200};
    forensic::Size page{50, 20};
    forensic::Size line{5, 2};
    void SetTotal(forensic::Size size) noexcept;
    forensic::Point Clamp(forensic::Point requested, forensic::Size client) const noexcept;
};

} // namespace jpegsnoop::ui
