// Plain Win32 replacement for the active CJPEGsnoopViewImg responsibilities.
// Derived from JPEGsnoop, Copyright (C) 2017 Calvin Hass. GPL-2.0-or-later.
#include "NativeImageView.h"

#include <windowsx.h>
#include <algorithm>
#include <array>
#include <cwchar>
#include <exception>
#include <iterator>
#include <limits>
#include <new>
#include <stdexcept>
#include <utility>

namespace jpegsnoop::ui {
namespace {
constexpr wchar_t windowClass[] = L"JPEGsnoop.NativeImageView";

class Painting final {
public:
    explicit Painting(HWND window) noexcept : window_(window), dc_(::BeginPaint(window, &state_)) {}
    ~Painting() { if (dc_) ::EndPaint(window_, &state_); }
    HDC Get() const noexcept { return dc_; }
private:
    HWND window_;
    PAINTSTRUCT state_{};
    HDC dc_;
};

std::int32_t Bounded(std::int64_t value) noexcept {
    return static_cast<std::int32_t>((std::clamp)(value,
        static_cast<std::int64_t>((std::numeric_limits<std::int32_t>::min)()),
        static_cast<std::int64_t>((std::numeric_limits<std::int32_t>::max)())));
}
} // namespace

NativeImageView::~NativeImageView() {
    // A Win32 window cannot retain a pointer to a destroyed C++ owner.
    if (window_ && !OwnerThread()) std::terminate();
    if (!Close() && window_) {
        ::SetWindowLongPtrW(window_, GWLP_USERDATA, 0);
        window_ = nullptr;
    }
    if (font_) ::DeleteObject(font_);
}

bool NativeImageView::OwnerThread() const noexcept {
    return !ownerThread_ || ownerThread_ == ::GetCurrentThreadId();
}

bool NativeImageView::Create(HWND parent, HINSTANCE instance, int controlId,
                             RECT rectangle, ImageViewHost host, DWORD extendedStyle) {
    const auto width = static_cast<std::int64_t>(rectangle.right) - rectangle.left;
    const auto height = static_cast<std::int64_t>(rectangle.bottom) - rectangle.top;
    if (window_ || !parent || !instance || !::IsWindow(parent) ||
        width < 0 || height < 0 || width > (std::numeric_limits<int>::max)() ||
        height > (std::numeric_limits<int>::max)() || !host.preview) {
        error_ = ERROR_INVALID_PARAMETER;
        return false;
    }
    DWORD parentProcess = 0;
    const auto parentThread = ::GetWindowThreadProcessId(parent, &parentProcess);
    if (parentThread != ::GetCurrentThreadId() || parentProcess != ::GetCurrentProcessId()) {
        error_ = ERROR_INVALID_THREAD_ID;
        return false;
    }
    WNDCLASSEXW type{};
    type.cbSize = sizeof(type);
    type.style = CS_DBLCLKS | CS_HREDRAW | CS_VREDRAW;
    type.lpfnWndProc = &WindowProcedure;
    type.hInstance = instance;
    type.hCursor = ::LoadCursorW(nullptr, IDC_ARROW);
    type.hbrBackground = ::GetSysColorBrush(COLOR_WINDOW);
    type.lpszClassName = windowClass;
    if (!::RegisterClassExW(&type)) {
        const auto error = ::GetLastError();
        WNDCLASSEXW existing{};
        existing.cbSize = sizeof(existing);
        if (error != ERROR_CLASS_ALREADY_EXISTS || !::GetClassInfoExW(instance, windowClass, &existing) ||
            existing.lpfnWndProc != &WindowProcedure) {
            error_ = error;
            return false;
        }
    }
    HDC desktop = ::GetDC(nullptr);
    if (!desktop) { error_ = ERROR_INVALID_HANDLE; return false; }
    LOGFONTW definition{};
    definition.lfHeight = ::MulDiv(120, ::GetDeviceCaps(desktop, LOGPIXELSY), 720);
    definition.lfPitchAndFamily = FIXED_PITCH;
    const wchar_t name[] = L"Arial";
    std::copy(std::begin(name), std::end(name), std::begin(definition.lfFaceName));
    ::ReleaseDC(nullptr, desktop);
    HFONT font = ::CreateFontIndirectW(&definition);
    if (!font) { error_ = ::GetLastError(); return false; }
    if (font_) ::DeleteObject(font_);
    font_ = font;
    host_ = std::move(host);
    ownerThread_ = ::GetCurrentThreadId();
    error_ = ERROR_SUCCESS;
    layout_ = {};
    metrics_ = {};
    const auto created = ::CreateWindowExW(extendedStyle, windowClass, L"",
        WS_CHILD | WS_VISIBLE | WS_HSCROLL | WS_VSCROLL,
        rectangle.left, rectangle.top, static_cast<int>(width), static_cast<int>(height),
        parent, reinterpret_cast<HMENU>(static_cast<INT_PTR>(controlId)), instance, this);
    if (!created) { error_ = ::GetLastError(); return false; }
    return true;
}

bool NativeImageView::Close() noexcept {
    if (!window_) return true;
    if (!OwnerThread()) { error_ = ERROR_INVALID_THREAD_ID; return false; }
    if (!::DestroyWindow(window_)) { error_ = ::GetLastError(); return false; }
    return true;
}

bool NativeImageView::Refresh() noexcept {
    if (!window_ || !OwnerThread()) return false;
    return ::InvalidateRect(window_, nullptr, TRUE) != FALSE;
}

forensic::Point NativeImageView::ScrollPosition() const noexcept {
    if (!window_) return {};
    return {::GetScrollPos(window_, SB_HORZ), ::GetScrollPos(window_, SB_VERT)};
}

bool NativeImageView::ScrollTo(forensic::Point requested) noexcept {
    if (!window_ || !OwnerThread()) return false;
    RECT client{};
    if (!::GetClientRect(window_, &client)) return false;
    const auto position = metrics_.Clamp(requested, {client.right, client.bottom});
    const auto previous = ScrollPosition();
    ::SetScrollPos(window_, SB_HORZ, position.x, TRUE);
    ::SetScrollPos(window_, SB_VERT, position.y, TRUE);
    if (position.x != previous.x || position.y != previous.y)
        ::ScrollWindowEx(window_, previous.x - position.x, previous.y - position.y,
                         nullptr, nullptr, nullptr, nullptr, SW_INVALIDATE | SW_ERASE);
    return true;
}

void NativeImageView::UpdateScrollBars() {
    if (updatingBars_ || !window_) return;
    updatingBars_ = true;
    const auto requested = ScrollPosition();
    // Start from the available area without either standard bar. Starting
    // only from today's smaller client can leave both bars stuck after zooming
    // down to an image that would fit if both bars were removed.
    RECT client{};
    ::GetClientRect(window_, &client);
    const auto style = static_cast<DWORD>(::GetWindowLongPtrW(window_, GWL_STYLE));
    const auto verticalWidth = ::GetSystemMetrics(SM_CXVSCROLL);
    const auto horizontalHeight = ::GetSystemMetrics(SM_CYHSCROLL);
    const auto availableWidth = Bounded(static_cast<std::int64_t>(client.right) +
        ((style & WS_VSCROLL) ? verticalWidth : 0));
    const auto availableHeight = Bounded(static_cast<std::int64_t>(client.bottom) +
        ((style & WS_HSCROLL) ? horizontalHeight : 0));
    bool horizontalNeeded = metrics_.total.cx > availableWidth;
    bool verticalNeeded = metrics_.total.cy > availableHeight;
    if (verticalNeeded && metrics_.total.cx > availableWidth - verticalWidth) horizontalNeeded = true;
    if (horizontalNeeded && metrics_.total.cy > availableHeight - horizontalHeight) verticalNeeded = true;
    if (verticalNeeded && metrics_.total.cx > availableWidth - verticalWidth) horizontalNeeded = true;
    ::ShowScrollBar(window_, SB_HORZ, horizontalNeeded);
    ::ShowScrollBar(window_, SB_VERT, verticalNeeded);
    ::GetClientRect(window_, &client);
    // The original CScrollView only publishes a new range/page for a bar
    // that is needed. A hidden bar retains its last range and page (or the
    // system's initial 0..100 range), while its position returns to zero.
    // Keep this observable state as well as the visible scrollbar geometry.
    if (horizontalNeeded) {
        SCROLLINFO horizontal{sizeof(SCROLLINFO), SIF_RANGE | SIF_PAGE | SIF_POS,
            0, metrics_.total.cx - 1, static_cast<UINT>((std::max)(0L, client.right)), requested.x, 0};
        ::SetScrollInfo(window_, SB_HORZ, &horizontal, TRUE);
    } else ::SetScrollPos(window_, SB_HORZ, 0, TRUE);
    if (verticalNeeded) {
        SCROLLINFO vertical{sizeof(SCROLLINFO), SIF_RANGE | SIF_PAGE | SIF_POS,
            0, metrics_.total.cy - 1, static_cast<UINT>((std::max)(0L, client.bottom)), requested.y, 0};
        ::SetScrollInfo(window_, SB_VERT, &vertical, TRUE);
    } else ::SetScrollPos(window_, SB_VERT, 0, TRUE);
    updatingBars_ = false;
    const auto now = ScrollPosition();
    if (now.x != requested.x || now.y != requested.y) ::InvalidateRect(window_, nullptr, TRUE);
}

void NativeImageView::Paint(HDC borrowed) {
    const auto draw = [&](HDC dc) {
        if (!dc) { Failure(ERROR_INVALID_HANDLE); return; }
        const auto snapshot = host_.preview();
        const auto scroll = ScrollPosition();
        const int previousMap = ::SetMapMode(dc, MM_TEXT);
        POINT previousOrigin{};
        if (!previousMap || !::SetViewportOrgEx(dc, -scroll.x, -scroll.y, &previousOrigin)) {
            if (previousMap) ::SetMapMode(dc, previousMap);
            Failure(ERROR_INVALID_HANDLE);
            return;
        }
        ImageRenderResult result;
        try {
            result = RenderPreview(dc, font_, snapshot, layout_);
        } catch (...) {
            ::SetViewportOrgEx(dc, previousOrigin.x, previousOrigin.y, nullptr);
            ::SetMapMode(dc, previousMap);
            throw;
        }
        ::SetViewportOrgEx(dc, previousOrigin.x, previousOrigin.y, nullptr);
        ::SetMapMode(dc, previousMap);
        if (!result.ok()) { Failure(result.error); return; }
        metrics_.SetTotal(layout_.page);
        UpdateScrollBars();
    };
    if (borrowed) draw(borrowed);
    else { Painting painting(window_); draw(painting.Get()); }
}

void NativeImageView::Status(ImageStatusPart part, std::wstring_view text) {
    if (host_.status) host_.status(part, text);
}

void NativeImageView::MouseMove(forensic::Point point) {
    const auto snapshot = host_.preview();
    forensic::Point pixel;
    ImageReadout readout;
    if (HitPreview(snapshot, layout_, point, ScrollPosition(), pixel) &&
        host_.inspect && host_.inspect(pixel, readout)) {
        std::array<wchar_t, 128> text{};
        auto length = std::swprintf(text.data(), text.size(), L"MCU [%04u,%04u]", readout.mcuX, readout.mcuY);
        if (length < 0) throw std::runtime_error("image MCU status formatting");
        Status(ImageStatusPart::mcu, {text.data(), static_cast<std::size_t>(length)});
        length = std::swprintf(text.data(), text.size(), L"File: 0x%08X:%u", readout.byte, readout.bit);
        if (length < 0) throw std::runtime_error("image offset status formatting");
        Status(ImageStatusPart::file_position, {text.data(), static_cast<std::size_t>(length)});
        length = std::swprintf(text.data(), text.size(), L"YCC DC=[%05d,%05d,%05d]", readout.y, readout.cb, readout.cr);
        if (length < 0) throw std::runtime_error("image YCC status formatting");
        Status(ImageStatusPart::ycc, {text.data(), static_cast<std::size_t>(length)});
    } else {
        Status(ImageStatusPart::mcu, L"");
        Status(ImageStatusPart::file_position, L"");
        Status(ImageStatusPart::ycc, L"");
    }
}

void NativeImageView::LeftButtonUp(forensic::Point point) {
    const auto snapshot = host_.preview();
    forensic::Point pixel;
    if (HitPreview(snapshot, layout_, point, ScrollPosition(), pixel)) {
        if (host_.markPixel) host_.markPixel(pixel);
    } else Status(ImageStatusPart::general, L"");
}

bool NativeImageView::BaseMouseWheel(UINT flags, short delta) {
    if (flags & (MK_SHIFT | MK_CONTROL)) return false;
    UINT lines = 0;
    if (!::SystemParametersInfoW(SPI_GETWHEELSCROLLLINES, 0, &lines, 0) || !lines) return false;
    const auto style = static_cast<DWORD>(::GetWindowLongPtrW(window_, GWL_STYLE));
    const bool vertical = (style & WS_VSCROLL) != 0;
    if (!vertical && !(style & WS_HSCROLL)) return false;
    const auto page = vertical ? metrics_.page.cy : metrics_.page.cx;
    const auto line = vertical ? metrics_.line.cy : metrics_.line.cx;
    const auto amount = lines == WHEEL_PAGESCROLL ? (delta > 0 ? -page : page) :
        Bounded(static_cast<std::int64_t>(::MulDiv(-delta,
            static_cast<int>((std::min)(lines, static_cast<UINT>((std::numeric_limits<int>::max)()))),
            WHEEL_DELTA)) * line);
    const auto previous = ScrollPosition();
    auto position = previous;
    const auto bounded = (std::clamp)(amount, -page, page);
    if (vertical) position.y = Bounded(static_cast<std::int64_t>(position.y) + bounded);
    else position.x = Bounded(static_cast<std::int64_t>(position.x) + bounded);
    if (!ScrollTo(position)) return false;
    const auto current = ScrollPosition();
    return current.x != previous.x || current.y != previous.y;
}

void NativeImageView::ScrollCommand(bool vertical, UINT command, int thumb) {
    auto position = ScrollPosition();
    auto& value = vertical ? position.y : position.x;
    const auto page = vertical ? metrics_.page.cy : metrics_.page.cx;
    const auto line = vertical ? metrics_.line.cy : metrics_.line.cx;
    switch (command) {
    case SB_LINEUP: value = Bounded(static_cast<std::int64_t>(value) - line); break;
    case SB_LINEDOWN: value = Bounded(static_cast<std::int64_t>(value) + line); break;
    case SB_PAGEUP: value = Bounded(static_cast<std::int64_t>(value) - page); break;
    case SB_PAGEDOWN: value = Bounded(static_cast<std::int64_t>(value) + page); break;
    case SB_TOP: value = 0; break;
    case SB_BOTTOM: value = vertical ? metrics_.total.cy : metrics_.total.cx; break;
    // The original view reacts while the thumb is tracking. Its final
    // SB_THUMBPOSITION notification is not a second absolute scroll request.
    case SB_THUMBTRACK: value = thumb; break;
    default: return;
    }
    ScrollTo(position);
}

void NativeImageView::Failure(DWORD error) noexcept {
    error_ = error ? error : ERROR_GEN_FAILURE;
    try { if (host_.failure) host_.failure(error_); } catch (...) {}
}

LRESULT NativeImageView::Message(UINT message, WPARAM wparam, LPARAM lparam) {
    switch (message) {
    case WM_PAINT: Paint(); return 0;
    case WM_PRINTCLIENT: Paint(reinterpret_cast<HDC>(wparam)); return 0;
    case WM_SIZE: UpdateScrollBars(); Refresh(); return 0;
    case WM_SETFOCUS: if (host_.activate) host_.activate(); break;
    case WM_LBUTTONDOWN: ::SetFocus(window_); break;
    case WM_LBUTTONUP: LeftButtonUp({GET_X_LPARAM(lparam), GET_Y_LPARAM(lparam)}); break;
    case WM_MOUSEMOVE: MouseMove({GET_X_LPARAM(lparam), GET_Y_LPARAM(lparam)}); break;
    case WM_MOUSEWHEEL: {
        const short delta = GET_WHEEL_DELTA_WPARAM(wparam);
        auto position = ScrollPosition();
        position.y = Bounded(static_cast<std::int64_t>(position.y) - delta);
        ScrollTo(position);
        // Preserve the original ordering and its unconverted screen point.
        MouseMove({GET_X_LPARAM(lparam), GET_Y_LPARAM(lparam)});
        return BaseMouseWheel(GET_KEYSTATE_WPARAM(wparam), delta) ? TRUE : FALSE;
    }
    case WM_HSCROLL: ScrollCommand(false, LOWORD(wparam), HIWORD(wparam)); return 0;
    case WM_VSCROLL: ScrollCommand(true, LOWORD(wparam), HIWORD(wparam)); return 0;
    default: break;
    }
    // The original leaf has no keyboard-scroll handler. The frame continues
    // to own accelerators, preview/zoom commands and pane focus navigation.
    return ::DefWindowProcW(window_, message, wparam, lparam);
}

LRESULT CALLBACK NativeImageView::WindowProcedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam) noexcept {
    auto* self = reinterpret_cast<NativeImageView*>(::GetWindowLongPtrW(window, GWLP_USERDATA));
    if (message == WM_NCCREATE) {
        const auto* creation = reinterpret_cast<const CREATESTRUCTW*>(lparam);
        self = static_cast<NativeImageView*>(creation->lpCreateParams);
        if (!self) return FALSE;
        self->window_ = window;
        ::SetLastError(ERROR_SUCCESS);
        if (!::SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self)) && ::GetLastError()) {
            self->window_ = nullptr;
            return FALSE;
        }
    }
    if (!self) return ::DefWindowProcW(window, message, wparam, lparam);
    if (message == WM_NCDESTROY) {
        ::SetWindowLongPtrW(window, GWLP_USERDATA, 0);
        self->window_ = nullptr;
        return ::DefWindowProcW(window, message, wparam, lparam);
    }
    try { return self->Message(message, wparam, lparam); }
    catch (const std::bad_alloc&) { self->Failure(ERROR_NOT_ENOUGH_MEMORY); }
    catch (...) { self->Failure(ERROR_GEN_FAILURE); }
    return 0;
}
} // namespace jpegsnoop::ui
