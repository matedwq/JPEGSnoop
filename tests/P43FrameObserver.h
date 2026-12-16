// Test-only observer for actual MFC/native frame owners. Identical GUI-thread
// capture path; no capture substitution, UI masks or product style changes.
#pragma once
#include "P41UiCapture.h"
#include <commctrl.h>
#include <richedit.h>
#include <functional>
#include <utility>

namespace p43 {
inline constexpr UINT actionMessage = WM_APP + 0x543;
inline constexpr UINT focusMessage = WM_APP + 0x544;
inline constexpr UINT activateMessage = WM_APP + 0x545;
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
};

inline LRESULT CALLBACK Procedure(HWND window, UINT message, WPARAM first, LPARAM second,
                                 UINT_PTR subclass, DWORD_PTR opaque) noexcept
{
    auto* observer = reinterpret_cast<Observer*>(opaque);
    try {
        if (message == jpeg_ui_capture::request_message)
            return jpeg_ui_capture::Request(reinterpret_cast<HWND>(first), observer->directory, second);
        if (message == actionMessage) { observer->action(static_cast<unsigned>(first)); return 1; }
        if (message == focusMessage) return reinterpret_cast<LRESULT>(GetFocus());
        if (message == activateMessage) { observer->activate(reinterpret_cast<HWND>(first)); return 1; }
        if (message == WM_NCDESTROY) {
            RemoveWindowSubclass(window, Procedure, subclass); delete observer;
        }
    } catch (...) { return -1; }
    return DefSubclassProc(window, message, first, second);
}

inline void Attach(HWND window, std::function<void(unsigned)> action, std::function<void(HWND)> activate)
{
    std::array<wchar_t, 32768> path{};
    const DWORD length = GetEnvironmentVariableW(L"P43_CAPTURE_DIRECTORY", path.data(), static_cast<DWORD>(path.size()));
    if (!length || length >= path.size()) throw std::runtime_error("missing P43 capture directory");
    auto* observer = new Observer{std::filesystem::path(path.data()), std::move(action), std::move(activate)};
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
