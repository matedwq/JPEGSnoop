// Test-only observer for actual MFC/native frame owners. The full actual
// desktop is read on its GUI thread; controls are never asked to repaint.
#pragma once
#include "P41UiCapture.h"
#include <commctrl.h>
#include <dwmapi.h>
#include <richedit.h>
#include <functional>
#include <utility>
#pragma comment(lib, "dwmapi.lib")

namespace p43 {
inline constexpr UINT actionMessage = WM_APP + 0x543;
inline constexpr UINT focusMessage = WM_APP + 0x544;
inline constexpr UINT activateMessage = WM_APP + 0x545;
inline constexpr UINT desktopMessage = WM_APP + 0x546;
inline constexpr UINT caretMessage = WM_APP + 0x547;
inline constexpr UINT presentationMessage = WM_APP + 0x548;
inline const std::array<std::pair<const wchar_t*, COLORREF>, 5> logFixture{{
    {L"JPEGsnoop frame fixture\r\n", RGB(1, 1, 1)},
    {L"Unicode: \u0416\u0443\u0440\u043d\u0430\u043b \u56fe\u50cf\r\n", RGB(128, 1, 1)},
    {L"Marker: SOI 0xFFD8\r\n", RGB(1, 1, 255)},
    {L"Find this marker; find THIS marker.\r\n", RGB(16, 128, 16)},
    {L"Final line\r\n", RGB(1, 1, 1)},
}};

struct Observer {
    std::filesystem::path directory;
    std::function<void(unsigned)> action;
    std::function<void(HWND)> activate;
    std::uint32_t lastCapture = 0;
    bool diagnostics = false;
};

inline std::wstring DesktopName(HDESK desktop)
{
    std::array<wchar_t, 512> value{};
    DWORD bytes = 0;
    jpeg_ui_capture::detail::require(GetUserObjectInformationW(desktop, UOI_NAME, value.data(),
        static_cast<DWORD>(value.size() * sizeof(wchar_t)), &bytes) != FALSE && bytes > sizeof(wchar_t) &&
        bytes <= value.size() * sizeof(wchar_t), "P43 desktop identity");
    return value.data();
}

inline BOOL CALLBACK OwnVisibleWindow(HWND window, LPARAM opaque) noexcept
{
    if (!IsWindowVisible(window)) return TRUE;
    DWORD process = 0;
    GetWindowThreadProcessId(window, &process);
    if (process != GetCurrentProcessId()) *reinterpret_cast<bool*>(opaque) = false;
    return TRUE;
}

// This independent read observes the complete active disposable desktop,
// including the real XOR drag rectangle. It neither asks controls to paint
// nor changes their caret/focus/visibility. The desktop must belong to this
// qualification launcher and contain no other process's visible windows.
inline void CaptureDesktop(HWND owner, const std::filesystem::path& directory, std::uint32_t sequence,
                           unsigned mode = 0)
{
    using jpeg_ui_capture::detail::require;
    require(sequence < 1000000 && directory.is_absolute(), "P43 desktop capture bounds");
    DWORD process = 0;
    require(GetWindowThreadProcessId(owner, &process) == GetCurrentThreadId() &&
        process == GetCurrentProcessId(), "P43 desktop observer owner");
    const HDESK desktop = GetThreadDesktop(GetCurrentThreadId());
    const auto name = DesktopName(desktop);
    require(name.starts_with(L"JPEGsnoopNativeUi_"), "P43 owned desktop name");
    const HDESK active = OpenInputDesktop(0, FALSE, DESKTOP_READOBJECTS);
    require(active != nullptr, "P43 active input desktop");
    bool matching = false;
    try { matching = DesktopName(active) == name; }
    catch (...) { CloseDesktop(active); throw; }
    require(CloseDesktop(active) != FALSE && matching, "P43 observed desktop is active");
    bool owned = true;
    require(EnumDesktopWindows(desktop, OwnVisibleWindow, reinterpret_cast<LPARAM>(&owned)) != FALSE && owned,
        "P43 no unrelated visible desktop windows");
    DWORD foregroundProcess = 0;
    GetWindowThreadProcessId(GetForegroundWindow(), &foregroundProcess);
    require(foregroundProcess == GetCurrentProcessId(), "P43 foreground belongs to observed process");
    const int x = GetSystemMetrics(SM_XVIRTUALSCREEN), y = GetSystemMetrics(SM_YVIRTUALSCREEN);
    const int width = GetSystemMetrics(SM_CXVIRTUALSCREEN), height = GetSystemMetrics(SM_CYVIRTUALSCREEN);
    require(width > 0 && height > 0 && static_cast<unsigned>(width) <= jpeg_ui_capture::maximum_extent &&
        static_cast<unsigned>(height) <= jpeg_ui_capture::maximum_extent, "P43 complete desktop dimensions");
    require(GdiFlush() != FALSE, "P43 pre-capture GUI GDI completion");
    if (mode & 4) require(SUCCEEDED(DwmFlush()), "P43 owner-application DWM completion");
    jpeg_ui_capture::detail::Surface surface(static_cast<std::uint32_t>(width), static_cast<std::uint32_t>(height));
    const unsigned source = mode & 3;
    const HWND desktopWindow = source ? nullptr : GetDesktopWindow();
    const HDC screen = source ? GetDC(nullptr) :
        GetDCEx(desktopWindow, nullptr, DCX_WINDOW | DCX_CACHE | DCX_LOCKWINDOWUPDATE);
    require(screen != nullptr, "P43 desktop read DC");
    const BOOL copied = BitBlt(surface.dc(), 0, 0, width, height, screen, x, y,
        source == 2 ? SRCCOPY : SRCCOPY | CAPTUREBLT);
    const int released = ReleaseDC(desktopWindow, screen);
    require(copied != FALSE && released != 0, "P43 complete actual desktop read");
    const auto rgb = surface.rgb();
    surface.close();
    std::array<wchar_t, 40> filename{};
    const int length = std::swprintf(filename.data(), filename.size(), L"p43-screen-%06u.bin", sequence);
    require(length > 0 && static_cast<std::size_t>(length) < filename.size(), "P43 desktop output name");
    std::array<std::uint8_t, 20> header{'P', '4', '3', 'D', 'S', 'K', '0', '1'};
    const std::array<std::uint32_t, 3> fields{static_cast<std::uint32_t>(width),
        static_cast<std::uint32_t>(height), 7 | (mode << 8)};
    for (std::size_t index = 0; index < fields.size(); ++index)
        for (unsigned byte = 0; byte < 4; ++byte)
            header[8 + index * 4 + byte] = static_cast<std::uint8_t>(fields[index] >> (byte * 8));
    jpeg_ui_capture::detail::Output output(directory / filename.data());
    output.write(header.data(), header.size()); output.write(rgb.data(), rgb.size()); output.close();
}

inline LRESULT CALLBACK Procedure(HWND window, UINT message, WPARAM first, LPARAM second,
                                 UINT_PTR subclass, DWORD_PTR opaque) noexcept
{
    auto* observer = reinterpret_cast<Observer*>(opaque);
    try {
        if (message == desktopMessage) {
            if (second < 0 || second >= 1000000) return 0;
            if (first > 6 || (first & 3) == 3 || (!observer->diagnostics && first != 5)) return 0;
            observer->lastCapture = static_cast<std::uint32_t>(second);
            CaptureDesktop(window, observer->directory, static_cast<std::uint32_t>(second), static_cast<unsigned>(first));
            return 1;
        }
        if (message == caretMessage) {
            if (first == 1) {
                if (!observer->diagnostics || !SetCaretBlinkTime(static_cast<UINT>(second))) return 0;
            } else if (first != 0) return 0;
            return static_cast<LRESULT>(GetCaretBlinkTime());
        }
        if (message == presentationMessage) {
            return GdiFlush() != FALSE && SUCCEEDED(DwmFlush()) ? 1 : 0;
        }
        if (message == actionMessage) { observer->action(static_cast<unsigned>(first)); return 1; }
        if (message == focusMessage) return reinterpret_cast<LRESULT>(GetFocus());
        if (message == activateMessage) { observer->activate(reinterpret_cast<HWND>(first)); return 1; }
        if (message == 0x0362 || message == 0x0375) {
            // Read-only trace of the original frame's status-message path.
            // This is diagnostic evidence, not a replacement UI operation.
            std::fprintf(stderr, "P43 frame status message=%04x resource=%llx after_capture=%u left=%d escape=%d capture_control=%d\n",
                message, static_cast<unsigned long long>(first), observer->lastCapture,
                GetKeyState(VK_LBUTTON) < 0, GetKeyState(VK_ESCAPE) < 0, GetDlgCtrlID(GetCapture()));
        }
        if (message == WM_NCDESTROY) {
            RemoveWindowSubclass(window, Procedure, subclass); delete observer;
        }
    } catch (const std::exception& error) {
        std::fprintf(stderr, "P43 frame observer failed: %s\n", error.what()); return -1;
    } catch (...) { return -1; }
    return DefSubclassProc(window, message, first, second);
}

inline void Attach(HWND window, std::function<void(unsigned)> action, std::function<void(HWND)> activate)
{
    std::array<wchar_t, 32768> path{};
    const DWORD length = GetEnvironmentVariableW(L"P43_CAPTURE_DIRECTORY", path.data(), static_cast<DWORD>(path.size()));
    if (!length || length >= path.size()) throw std::runtime_error("missing P43 capture directory");
    auto* observer = new Observer{std::filesystem::path(path.data()), std::move(action), std::move(activate)};
    wchar_t diagnostic[2]{};
    observer->diagnostics = GetEnvironmentVariableW(L"P43_CAPTURE_DIAGNOSTICS", diagnostic, 2) == 1 && diagnostic[0] == L'1';
    if (!SetWindowSubclass(window, Procedure, 0x43, reinterpret_cast<DWORD_PTR>(observer))) {
        delete observer; throw std::runtime_error("P43 frame observer attach");
    }
}

#ifdef P43_FRAME_LEGACY
inline void AttachLegacy(CWnd* window)
{
    auto* frame = static_cast<CMainFrame*>(window);
    Attach(frame->GetSafeHwnd(), [frame](unsigned action) {
        auto* document = static_cast<CJPEGsnoopDoc*>(frame->GetActiveDocument());
        if (action == 1 || action == 2) {
            for (const auto& [text, color] : logFixture) document->AppendToLog(text, color);
            if (action == 2) for (unsigned index = 0; index < 60; ++index) {
                const auto text = std::wstring(L"Scroll row ") + std::to_wstring(index) + L"\r\n";
                document->AppendToLog(text.c_str(), RGB(1, 1, 1));
            }
            HWND splitter = GetDlgItem(frame->GetSafeHwnd(), AFX_IDW_PANE_FIRST);
            HWND log = GetDlgItem(splitter, AFX_IDW_PANE_FIRST);
            SendMessageW(log, EM_LINESCROLL, 0, -SendMessageW(log, EM_GETLINECOUNT, 0, 0));
        } else if (action == 3 || action == 4) frame->SetBatchRunning(action == 3);
    }, [frame](HWND view) {
        CWnd* object = CWnd::FromHandlePermanent(view);
        if (!object || !object->IsKindOf(RUNTIME_CLASS(CView))) throw std::runtime_error("P43 original view ownership");
        frame->SetActiveView(static_cast<CView*>(object));
        object->SetFocus();
    });
}
#endif
} // namespace p43
