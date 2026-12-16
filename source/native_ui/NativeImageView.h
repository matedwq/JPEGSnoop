// Native owner-thread Win32 preview child. GPL-2.0-or-later.
#pragma once
#include "NativeImageRenderer.h"
#include <functional>
#include <string_view>

namespace jpegsnoop::ui {

enum class ImageStatusPart { general, mcu, file_position, ycc };
struct ImageReadout {
    std::uint32_t mcuX = 0, mcuY = 0, byte = 0, bit = 0;
    std::int32_t y = 0, cb = 0, cr = 0;
};

struct ImageViewHost {
    // All callbacks run synchronously on the view's UI owner thread. They and
    // their captured session must outlive the window. No callback runs during
    // destruction. A snapshot is borrowed only for this callback/paint turn.
    // Callbacks must not destroy the C++ view owner reentrantly; a host can
    // schedule that operation through its normal posted-message dispatch.
    std::function<forensic::PreviewSnapshot()> preview;
    std::function<bool(forensic::Point, ImageReadout&)> inspect;
    std::function<void(forensic::Point)> markPixel;
    std::function<void(ImageStatusPart, std::wstring_view)> status;
    std::function<void()> activate;
    std::function<void(DWORD)> failure;
};

class NativeImageView final {
public:
    NativeImageView() = default;
    ~NativeImageView();
    NativeImageView(const NativeImageView&) = delete;
    NativeImageView& operator=(const NativeImageView&) = delete;

    // Create, close, refresh, scrolling and final destruction belong to the
    // creating UI thread. Destroying the parent first is supported: WM_NCDESTROY
    // detaches this object. The parent HWND is borrowed and is never destroyed.
    bool Create(HWND parent, HINSTANCE instance, int controlId, RECT rectangle,
                ImageViewHost host, DWORD extendedStyle = 0);
    bool Close() noexcept;
    bool Refresh() noexcept;
    bool ScrollTo(forensic::Point position) noexcept;
    HWND Window() const noexcept { return window_; }
    forensic::Point ScrollPosition() const noexcept;
    const PreviewLayout& Layout() const noexcept { return layout_; }
    const ImageScrollMetrics& ScrollMetrics() const noexcept { return metrics_; }
    DWORD LastError() const noexcept { return error_; }

private:
    static LRESULT CALLBACK WindowProcedure(HWND, UINT, WPARAM, LPARAM) noexcept;
    LRESULT Message(UINT, WPARAM, LPARAM);
    void Paint(HDC borrowed = nullptr);
    void UpdateScrollBars();
    void MouseMove(forensic::Point point);
    void LeftButtonUp(forensic::Point point);
    bool BaseMouseWheel(UINT flags, short delta);
    void ScrollCommand(bool vertical, UINT command, int thumb);
    void Status(ImageStatusPart part, std::wstring_view text);
    void Failure(DWORD error) noexcept;
    bool OwnerThread() const noexcept;

    HWND window_ = nullptr;
    HFONT font_ = nullptr;
    DWORD ownerThread_ = 0;
    DWORD error_ = ERROR_SUCCESS;
    bool updatingBars_ = false;
    PreviewLayout layout_;
    ImageScrollMetrics metrics_;
    ImageViewHost host_;
};

} // namespace jpegsnoop::ui
