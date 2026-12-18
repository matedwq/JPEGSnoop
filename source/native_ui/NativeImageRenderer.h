// Win32 drawing adapter for an immutable native preview. GPL-2.0-or-later.
#pragma once
#include "NativeImageModel.h"
#include <windows.h>

namespace jpegsnoop::ui {

enum class ImageRenderStatus { ok, invalid_target, invalid_preview, gdi_failure };
struct ImageRenderResult {
    ImageRenderStatus status = ImageRenderStatus::ok;
    DWORD error = ERROR_SUCCESS;
    bool ok() const noexcept { return status == ImageRenderStatus::ok; }
};

// HDC and HFONT are borrowed. The caller supplies the viewport origin and
// background, as CScrollView/OnPrepareDC did. Font, pen, map mode and text
// background mode are restored. COLORONCOLOR and the last line position have
// the original observable persistence. No bitmap, font or DC ownership enters
// the core. The output layout changes only after a successful complete draw.
ImageRenderResult RenderPreview(HDC destination, HFONT font,
                                const forensic::PreviewSnapshot& snapshot,
                                PreviewLayout& layout);

} // namespace jpegsnoop::ui
