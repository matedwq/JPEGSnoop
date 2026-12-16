// JPEGsnoop - JPEG Image Decoder & Analysis Utility
// Copyright (C) 2017 Calvin Hass. Copyright (C) 2026 matedwq.
// SPDX-License-Identifier: GPL-2.0-or-later
// Native counterpart of MainFrm and JPEGsnoopView. The document/application
// supplies analysis commands; this owner contains the window and log lifetime.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <commdlg.h>
#include <array>
#include <functional>
#include <span>
#include <string>
#include <string_view>

namespace jpegsnoop::ui {

struct FrameCommandState {
    bool enabled = false;
    bool checked = false;
    bool radio = false;
};

struct MainFrameHost {
    // The returned child belongs to parent and is destroyed by the frame.
    // The image-view C++ owner must outlive the HWND, as with the original view.
    std::function<HWND(HWND parent, HINSTANCE instance, int id, RECT bounds)> createImage;
    std::function<void(UINT)> command;
    std::function<FrameCommandState(UINT)> commandState;
    std::function<void(std::wstring_view)> openPath;
    std::function<void(std::size_t)> openRecent;
    // Explorer drops enter the document directly; menu/MRU opens use the
    // application's document-template save-modified and already-open checks.
    std::function<void(std::wstring_view)> droppedPath;
    std::function<bool()> closeRequested;
    std::function<void(DWORD)> failure;
};

struct MainFrameOptions {
    HINSTANCE instance = nullptr;
    HMODULE resources = nullptr;
    std::wstring title = L"Untitled - JPEGsnoop";
    int x = CW_USEDEFAULT, y = CW_USEDEFAULT;
    int width = CW_USEDEFAULT, height = CW_USEDEFAULT;
};

struct LogFragment {
    std::wstring_view text;
    COLORREF color = RGB(1, 1, 1);
};

enum class FrameStatusPart : unsigned { general, mcu, filePosition, ycc };

class MainFrame final {
public:
    MainFrame() = default;
    ~MainFrame();
    MainFrame(const MainFrame&) = delete;
    MainFrame& operator=(const MainFrame&) = delete;

    bool Create(MainFrameOptions options, MainFrameHost host);
    bool Show(int command = SW_SHOWNORMAL);
    bool Close();
    // The executable may supply its own loop when it owns additional windows.
    // PreTranslateMessage handles modeless Find and the original accelerators.
    bool PreTranslateMessage(MSG& message);
    int Run();

    HWND Window() const noexcept { return window_; }
    HWND LogWindow() const noexcept { return log_; }
    HWND ImageWindow() const noexcept { return image_; }
    HWND ToolbarWindow() const noexcept { return toolbar_; }
    HWND StatusWindow() const noexcept { return status_; }
    HWND SplitterWindow() const noexcept { return splitter_; }
    DWORD LastError() const noexcept { return error_; }

    bool SetTitle(std::wstring_view title);
    bool SetStatus(FrameStatusPart part, std::wstring_view text);
    bool AppendLog(std::span<const LogFragment> text, bool scrollToStart = false);
    bool ReplaceLog(std::span<const LogFragment> text, bool scrollToStart = true);
    bool ClearLog();
    bool ActivateLog();
    bool ActivateImage();
    bool UpdateCommands();
    bool SetBatchRunning(bool running);
    bool BatchRunning() const noexcept { return batchRunning_; }
    bool SetRecentFiles(std::span<const std::wstring> paths);

private:
    static constexpr UINT idleMessage_ = WM_APP + 0x431;
    static LRESULT CALLBACK FrameProc(HWND, UINT, WPARAM, LPARAM);
    static LRESULT CALLBACK SplitterProc(HWND, UINT, WPARAM, LPARAM);
    static LRESULT CALLBACK DockProc(HWND, UINT, WPARAM, LPARAM);
    static LRESULT CALLBACK ToolFrameProc(HWND, UINT, WPARAM, LPARAM);
    static LRESULT CALLBACK ToolbarProc(HWND, UINT, WPARAM, LPARAM, UINT_PTR, DWORD_PTR);
    static LRESULT CALLBACK ViewProc(HWND, UINT, WPARAM, LPARAM, UINT_PTR, DWORD_PTR);
    static UINT_PTR CALLBACK FindHook(HWND, UINT, WPARAM, LPARAM);
    LRESULT Handle(UINT, WPARAM, LPARAM);
    bool CreateChildren();
    bool CreateToolbar();
    void DestroyResources() noexcept;
    bool OnOwnerThread();
    bool Fail(DWORD);
    void Layout();
    void LayoutPanes();
    void PaintSplitter(HDC);
    void PaintToolbarBorder(HWND, HDC);
    bool ToggleToolbarFloating();
    bool FloatToolbar(POINT);
    bool DockToolbar(unsigned, RECT);
    void TrackToolbar(POINT, UINT sizing = 0);
    SIZE ConfigureToolbar(bool horizontal, bool floating, int length, bool lengthy, bool commit);
    void LayoutFloatingToolbar();
    void UpdateStatusParts(int width);
    void UpdateMenu(HMENU);
    void RebuildRecentMenu();
    void Execute(UINT);
    FrameCommandState CommandState(UINT) const;
    void MenuHelp(WPARAM, LPARAM);
    void TrackSplitter(UINT, WPARAM, LPARAM);
    void DrawTracker();
    void SetActive(HWND);
    bool StartFind(bool replace = false);
    bool FindNext(bool down, bool matchCase, bool wholeWord);
    bool FindMatch(bool down, bool matchCase, bool wholeWord);
    void ReplaceFound(bool all);
    std::wstring SelectedText() const;
    void AdjustFindPosition();
    std::wstring ResourceString(UINT) const;
    void RequestIdle();

    MainFrameOptions options_;
    MainFrameHost host_;
    DWORD ownerThread_ = 0, error_ = ERROR_SUCCESS;
    HWND window_ = nullptr, splitter_ = nullptr, log_ = nullptr, image_ = nullptr;
    HWND toolbar_ = nullptr, status_ = nullptr, activeView_ = nullptr, findWindow_ = nullptr;
    HWND floatingFrame_ = nullptr, floatingDock_ = nullptr;
    std::array<HWND, 4> docks_{};
    HMODULE richEditModule_ = nullptr;
    HMENU menu_ = nullptr;
    HACCEL accelerators_ = nullptr;
    HFONT statusFont_ = nullptr;
    HBRUSH trackingBrush_ = nullptr;
    HBITMAP toolbarBitmap_ = nullptr;
    HANDLE rebarTheme_ = nullptr;
    int upperHeight_ = 0, toolbarWidth_ = 0, statusHeight_ = 0;
    int floatWidth_ = 32767;
    SIZE toolbarSize_{};
    unsigned dockIndex_ = 0;
    POINT dockPosition_{-2, -2};
    std::array<int, 3> statusWidths_{};
    bool toolbarVisible_ = true, statusVisible_ = true, idlePending_ = false;
    bool toolbarHelpActive_ = false;
    bool toolbarTracking_ = false;
    bool floatingCollapsed_ = false;
    bool batchRunning_ = false, stopRequested_ = false;
    bool tracking_ = false;
    int trackerPosition_ = 0, savedUpperHeight_ = 0;
    POINT lastFloatPosition_{-1, -1};
    std::wstring savedTitle_, tooltipText_, generalStatus_ = L"Ready";
    std::array<std::wstring, 4> recentFiles_;
    FINDREPLACEW find_{};
    std::array<wchar_t, 128> findText_{}, replacementText_{};
    bool findOnly_ = true;
    bool searchDown_ = true, searchCase_ = false, searchWord_ = false;
    bool firstSearch_ = false, changedFindRange_ = false;
    LONG initialSearchPosition_ = 0;
    std::wstring searchText_, replaceText_;
    UINT findMessage_ = 0;
};

} // namespace jpegsnoop::ui
