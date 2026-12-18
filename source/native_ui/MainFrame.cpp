// JPEGsnoop - JPEG Image Decoder & Analysis Utility
// Copyright (C) 2017 Calvin Hass. Copyright (C) 2026 matedwq.
// SPDX-License-Identifier: GPL-2.0-or-later
#include "MainFrame.h"
#include "DialogRuntime.h"
#include "../resource.h"
#include <commctrl.h>
#include <richedit.h>
#include <shellapi.h>
#include <uxtheme.h>
#include <vssym32.h>
#include <windowsx.h>
#include <algorithm>
#include <climits>
#include <cwchar>
#include <exception>
#include <limits>
#include <stdexcept>
#include <utility>
#include <vector>

namespace jpegsnoop::ui {
namespace {
constexpr wchar_t frameClass[] = L"JPEGsnoop.Native.MainFrame";
constexpr wchar_t splitterClass[] = L"JPEGsnoop.Native.Splitter";
constexpr wchar_t dockClass[] = L"JPEGsnoop.Native.DockBar";
constexpr wchar_t toolFrameClass[] = L"JPEGsnoop.Native.ToolFrame";
constexpr UINT fileNew = 0xe100, fileOpen = 0xe101, fileSaveAs = 0xe104;
constexpr UINT fileRecent = 0xe110, editCopy = 0xe122, editCut = 0xe123;
constexpr UINT editFind = 0xe124, editPaste = 0xe125, editRepeat = 0xe128;
constexpr UINT editReplace = 0xe129;
constexpr UINT editSelectAll = 0xe12a, editUndo = 0xe12b;
constexpr UINT appAbout = 0xe140, appExit = 0xe141;
constexpr UINT nextPane = 0xe150, previousPane = 0xe151;
constexpr UINT barToolbar = 0xe800, barStatus = 0xe801;
constexpr UINT paneLog = 0xe900, paneImage = 0xe910;
constexpr std::array<UINT, 4> dockIds{0xe81b, 0xe81e, 0xe81c, 0xe81d};
constexpr std::array<DWORD, 4> dockStyles{0x56002800, 0x56008200, 0x56001400, 0x56004100};
constexpr int splitterBorder = 2, splitterGap = 7;
constexpr DWORD toolFrameStyle = 0x94cc3300;
constexpr DWORD toolFrameExtended = WS_EX_TOOLWINDOW | WS_EX_WINDOWEDGE;

int Width(RECT rectangle) noexcept { return rectangle.right - rectangle.left; }
int Height(RECT rectangle) noexcept { return rectangle.bottom - rectangle.top; }

void Fill(HDC dc, const RECT& rectangle, COLORREF color)
{
    const COLORREF previous = SetDCBrushColor(dc, color);
    FillRect(dc, &rectangle, static_cast<HBRUSH>(GetStockObject(DC_BRUSH)));
    SetDCBrushColor(dc, previous);
}

void Border(HDC dc, RECT rectangle, COLORREF topLeft, COLORREF bottomRight)
{
    Fill(dc, {rectangle.left, rectangle.top, rectangle.right - 1, rectangle.top + 1}, topLeft);
    Fill(dc, {rectangle.left, rectangle.top, rectangle.left + 1, rectangle.bottom - 1}, topLeft);
    Fill(dc, {rectangle.right - 1, rectangle.top, rectangle.right, rectangle.bottom}, bottomRight);
    Fill(dc, {rectangle.left, rectangle.bottom - 1, rectangle.right, rectangle.bottom}, bottomRight);
}

void PaneBorder(HDC dc, RECT rectangle)
{
    Border(dc, rectangle, GetSysColor(COLOR_BTNSHADOW), GetSysColor(COLOR_BTNHIGHLIGHT));
    InflateRect(&rectangle, -1, -1);
    Border(dc, rectangle, GetSysColor(COLOR_WINDOWFRAME), GetSysColor(COLOR_BTNFACE));
}

bool Register(HINSTANCE instance, const wchar_t* name, WNDPROC procedure,
              HCURSOR cursor, HBRUSH background, HICON icon = nullptr, HICON smallIcon = nullptr)
{
    WNDCLASSEXW existing{sizeof(existing)};
    if (GetClassInfoExW(instance, name, &existing))
        return existing.lpfnWndProc == procedure;
    WNDCLASSEXW definition{sizeof(definition)};
    definition.style = CS_DBLCLKS;
    definition.lpfnWndProc = procedure;
    definition.hInstance = instance;
    definition.hIcon = icon;
    definition.hCursor = cursor;
    definition.hbrBackground = background;
    definition.lpszClassName = name;
    definition.hIconSm = smallIcon;
    return RegisterClassExW(&definition) != 0;
}

std::wstring WindowText(HWND window)
{
    const int length = GetWindowTextLengthW(window);
    std::wstring text(static_cast<std::size_t>(length) + 1, L'\0');
    const int written = GetWindowTextW(window, text.data(), length + 1);
    text.resize(static_cast<std::size_t>(written));
    return text;
}

int WrapButtons(std::span<TBBUTTON> buttons, int width, int buttonWidth)
{
    for (auto& button : buttons) button.fsState &= static_cast<BYTE>(~TBSTATE_WRAP);
    int rows = 1, used = 0;
    for (int index = 0; index < static_cast<int>(buttons.size()); ++index) {
        const auto& button = buttons[static_cast<std::size_t>(index)];
        if (button.fsState & TBSTATE_HIDDEN) continue;
        const int extent = button.fsStyle & BTNS_SEP ? button.iBitmap : buttonWidth;
        if (used + extent <= width) { used += extent; continue; }
        int boundary = -1;
        for (int candidate = index; candidate >= 0; --candidate) {
            const auto& previous = buttons[static_cast<std::size_t>(candidate)];
            if (previous.fsState & TBSTATE_WRAP) break;
            if ((previous.fsStyle & BTNS_SEP) && !previous.idCommand && !(previous.fsState & TBSTATE_HIDDEN)) {
                boundary = candidate; break;
            }
        }
        if (boundary < 0) for (int candidate = index - 1; candidate >= 0; --candidate) {
            const auto& previous = buttons[static_cast<std::size_t>(candidate)];
            if (previous.fsState & TBSTATE_WRAP) break;
            if (!(previous.fsState & TBSTATE_HIDDEN) && !(previous.fsStyle & BTNS_SEP)) {
                boundary = candidate; break;
            }
        }
        if (boundary < 0) used += extent;
        else {
            buttons[static_cast<std::size_t>(boundary)].fsState |= TBSTATE_WRAP;
            index = boundary; used = 0; ++rows;
        }
    }
    return rows;
}

SIZE MeasureButtons(std::span<const TBBUTTON> buttons, SIZE buttonSize)
{
    SIZE extent{};
    LONG x = 0, y = 0;
    for (const auto& button : buttons) {
        if (button.fsState & TBSTATE_HIDDEN) continue;
        const bool separator = (button.fsStyle & BTNS_SEP) != 0;
        const bool wrap = (button.fsState & TBSTATE_WRAP) != 0;
        const LONG width = separator ? (wrap ? 0 : button.iBitmap) : buttonSize.cx;
        const LONG height = separator ? (wrap ? buttonSize.cy + button.iBitmap : 0) : buttonSize.cy;
        extent.cx = std::max(extent.cx, x + width);
        extent.cy = std::max(extent.cy, y + height);
        x += width;
        if (wrap) { x = 0; y += buttonSize.cy + (separator ? button.iBitmap : 0); }
    }
    return extent;
}

SIZE ArrangeButtons(std::span<TBBUTTON> buttons, SIZE buttonSize, int length, bool lengthy)
{
    if (!lengthy) {
        int high = std::max(0, length), low = 0;
        const int wantedRows = WrapButtons(buttons, high, buttonSize.cx);
        if (WrapButtons(buttons, low, buttonSize.cx) != wantedRows) {
            while (high > low) {
                const int middle = (low + high) / 2;
                if (WrapButtons(buttons, middle, buttonSize.cx) == wantedRows) high = middle;
                else if (middle == low) { WrapButtons(buttons, high, buttonSize.cx); break; }
                else low = middle;
            }
        }
        const SIZE result = MeasureButtons(buttons, buttonSize);
        WrapButtons(buttons, result.cx, buttonSize.cx);
        return result;
    }
    WrapButtons(buttons, 0, buttonSize.cx);
    SIZE narrow = MeasureButtons(buttons, buttonSize);
    WrapButtons(buttons, 32767, buttonSize.cx);
    SIZE wide = MeasureButtons(buttons, buttonSize);
    while (narrow.cx < wide.cx) {
        WrapButtons(buttons, (narrow.cx + wide.cx) / 2, buttonSize.cx);
        const SIZE middle = MeasureButtons(buttons, buttonSize);
        if (length < middle.cy) {
            if (middle.cx == narrow.cx && middle.cy == narrow.cy) {
                WrapButtons(buttons, wide.cx, buttonSize.cx); break;
            }
            narrow = middle;
        } else if (length > middle.cy) {
            if (middle.cx == wide.cx && middle.cy == wide.cy) {
                WrapButtons(buttons, narrow.cx, buttonSize.cx); break;
            }
            wide = middle;
        } else break;
    }
    return MeasureButtons(buttons, buttonSize);
}

void IncludePoint(RECT& rectangle, POINT point)
{
    if (point.x < rectangle.left) OffsetRect(&rectangle, point.x - rectangle.left, 0);
    else if (point.x > rectangle.right) OffsetRect(&rectangle, point.x - rectangle.right, 0);
    if (point.y < rectangle.top) OffsetRect(&rectangle, 0, point.y - rectangle.top);
    else if (point.y > rectangle.bottom) OffsetRect(&rectangle, 0, point.y - rectangle.bottom);
}

void InvertDragBorder(HDC dc, RECT rectangle, SIZE thickness, HBRUSH brush)
{
    if (!thickness.cx || !thickness.cy) return;
    const int saved = SaveDC(dc);
    RECT inside = rectangle; InflateRect(&inside, -thickness.cx, -thickness.cy);
    ExcludeClipRect(dc, inside.left, inside.top, inside.right, inside.bottom);
    SelectObject(dc, brush);
    PatBlt(dc, rectangle.left, rectangle.top, Width(rectangle), Height(rectangle), PATINVERT);
    RestoreDC(dc, saved);
}

} // namespace

MainFrame::~MainFrame()
{
    // HWND/subclass procedures contain this address and may never survive it.
    if (window_ && ownerThread_ != GetCurrentThreadId()) std::terminate();
    if (window_) DestroyWindow(window_);
    DestroyResources();
}

bool MainFrame::Fail(DWORD error)
{
    error_ = error ? error : ERROR_INVALID_FUNCTION;
    if (host_.failure) host_.failure(error_);
    return false;
}

bool MainFrame::OnOwnerThread()
{
    return ownerThread_ == GetCurrentThreadId() || Fail(ERROR_INVALID_THREAD_ID);
}

void MainFrame::DestroyResources() noexcept
{
    if (rebarTheme_) { CloseThemeData(rebarTheme_); rebarTheme_ = nullptr; }
    if (toolbarBitmap_) { DeleteObject(toolbarBitmap_); toolbarBitmap_ = nullptr; }
    if (statusFont_) { DeleteObject(statusFont_); statusFont_ = nullptr; }
    if (trackingBrush_) { DeleteObject(trackingBrush_); trackingBrush_ = nullptr; }
    if (menu_) { DestroyMenu(menu_); menu_ = nullptr; }
    if (richEditModule_) { FreeLibrary(richEditModule_); richEditModule_ = nullptr; }
    accelerators_ = nullptr; // Shared resource handle, not DestroyAcceleratorTable.
}

bool MainFrame::Create(MainFrameOptions options, MainFrameHost host)
{
    if (window_ || ownerThread_) return Fail(ERROR_ALREADY_INITIALIZED);
    options_ = std::move(options); host_ = std::move(host);
    ownerThread_ = GetCurrentThreadId();
    if (!options_.instance) options_.instance = GetModuleHandleW(nullptr);
    if (!options_.resources) options_.resources = options_.instance;
    if (!host_.createImage) return Fail(ERROR_INVALID_PARAMETER);
    INITCOMMONCONTROLSEX controls{sizeof(controls), ICC_BAR_CLASSES};
    if (!InitCommonControlsEx(&controls)) return Fail(GetLastError());
    const std::array<WORD, 8> pattern{0x5555, 0xaaaa, 0x5555, 0xaaaa, 0x5555, 0xaaaa, 0x5555, 0xaaaa};
    const HBITMAP halftone = CreateBitmap(8, 8, 1, 1, pattern.data());
    if (!halftone) return Fail(GetLastError());
    trackingBrush_ = CreatePatternBrush(halftone);
    const DWORD brushError = GetLastError();
    DeleteObject(halftone);
    if (!trackingBrush_) return Fail(brushError);
    richEditModule_ = LoadLibraryExW(L"Msftedit.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!richEditModule_) return Fail(GetLastError());
    const HICON icon = static_cast<HICON>(LoadImageW(options_.resources, MAKEINTRESOURCEW(IDR_MAINFRAME),
        IMAGE_ICON, 0, 0, LR_DEFAULTSIZE | LR_SHARED));
    const HICON smallIcon = static_cast<HICON>(LoadImageW(options_.resources, MAKEINTRESOURCEW(IDR_MAINFRAME),
        IMAGE_ICON, GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), LR_SHARED));
    if (!Register(options_.instance, frameClass, FrameProc, LoadCursorW(nullptr, IDC_ARROW), nullptr, icon, smallIcon) ||
        !Register(options_.instance, splitterClass, SplitterProc, LoadCursorW(nullptr, IDC_ARROW),
                  reinterpret_cast<HBRUSH>(COLOR_BTNFACE + 1)) ||
        !Register(options_.instance, dockClass, DockProc, LoadCursorW(nullptr, IDC_ARROW),
                  reinterpret_cast<HBRUSH>(COLOR_WINDOW + 1)) ||
        !Register(options_.instance, toolFrameClass, ToolFrameProc, LoadCursorW(nullptr, IDC_ARROW),
                  reinterpret_cast<HBRUSH>(COLOR_BTNFACE + 1))) return Fail(GetLastError());
    menu_ = LoadMenuW(options_.resources, MAKEINTRESOURCEW(IDR_MAINFRAME));
    accelerators_ = LoadAcceleratorsW(options_.resources, MAKEINTRESOURCEW(IDR_MAINFRAME));
    findMessage_ = RegisterWindowMessageW(FINDMSGSTRINGW);
    if (!menu_ || !accelerators_ || !findMessage_) return Fail(GetLastError());
    window_ = CreateWindowExW(WS_EX_WINDOWEDGE, frameClass, options_.title.c_str(),
        0x04cfc000, options_.x, options_.y, options_.width, options_.height,
        nullptr, menu_, options_.instance, this);
    if (!window_) return Fail(error_ ? error_ : GetLastError());
    error_ = ERROR_SUCCESS;
    return true;
}

bool MainFrame::CreateChildren()
{
    RECT client{};
    if (!GetClientRect(window_, &client)) return Fail(GetLastError());
    // The original OnSize is not message-mapped. CSplitterWnd keeps the
    // initial ideal row height during subsequent frame/bar resizing.
    upperHeight_ = std::max(0, Height(client) * 3 / 4 - 3);
    splitter_ = CreateWindowExW(0, splitterClass, nullptr, WS_CHILD | WS_VISIBLE,
        0, 0, 0, 0, window_, reinterpret_cast<HMENU>(static_cast<UINT_PTR>(paneLog)), options_.instance, this);
    if (!splitter_) return Fail(GetLastError());
    log_ = CreateWindowExW(WS_EX_ACCEPTFILES, MSFTEDIT_CLASS, nullptr,
        0x553089c4, 0, 0, 0, 0, splitter_, reinterpret_cast<HMENU>(static_cast<UINT_PTR>(paneLog)), options_.instance, nullptr);
    if (!log_) return Fail(GetLastError());
    if (!SetWindowSubclass(log_, ViewProc, 1, reinterpret_cast<DWORD_PTR>(this))) return Fail(GetLastError());
    SendMessageW(log_, EM_SETEVENTMASK, 0, ENM_CHANGE | ENM_SCROLL | ENM_SELCHANGE);
    SendMessageW(log_, EM_SETREADONLY, TRUE, 0);
    SendMessageW(log_, EM_SETTARGETDEVICE, 0, 1); // WrapNone, including horizontal scroll.
    SendMessageW(log_, EM_EXLIMITTEXT, 0, LONG_MAX);
    CHARFORMATW format{};
    format.cbSize = sizeof(format);
    format.dwMask = CFM_COLOR | CFM_FACE | CFM_SIZE | CFM_BOLD;
    format.crTextColor = RGB(1, 1, 1);
    format.bCharSet = ANSI_CHARSET;
    format.bPitchAndFamily = FIXED_PITCH;
    wcscpy_s(format.szFaceName, L"Courier New");
    HDC screen = GetDC(window_);
    if (!screen) return Fail(GetLastError());
    format.yHeight = 12 * 72 * 20 / GetDeviceCaps(screen, LOGPIXELSY);
    ReleaseDC(window_, screen);
    SendMessageW(log_, EM_SETCHARFORMAT, SCF_DEFAULT, reinterpret_cast<LPARAM>(&format));
    image_ = host_.createImage(splitter_, options_.instance, static_cast<int>(paneImage), RECT{});
    if (!image_ || GetParent(image_) != splitter_ || GetWindowThreadProcessId(image_, nullptr) != ownerThread_)
        return Fail(ERROR_INVALID_WINDOW_HANDLE);
    if (!SetWindowSubclass(image_, ViewProc, 1, reinterpret_cast<DWORD_PTR>(this))) return Fail(GetLastError());
    activeView_ = log_;

    NONCLIENTMETRICSW metrics{sizeof(metrics)};
    if (!SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, sizeof(metrics), &metrics, 0)) return Fail(GetLastError());
    statusFont_ = CreateFontIndirectW(&metrics.lfStatusFont);
    if (!statusFont_) return Fail(GetLastError());
    status_ = CreateWindowExW(0, STATUSCLASSNAMEW, nullptr, 0x5400014e,
        0, 0, 0, 0, window_, reinterpret_cast<HMENU>(static_cast<UINT_PTR>(barStatus)), options_.instance, nullptr);
    if (!status_) return Fail(GetLastError());
    SendMessageW(status_, WM_SETFONT, reinterpret_cast<WPARAM>(statusFont_), FALSE);
    screen = GetDC(status_);
    if (!screen) return Fail(GetLastError());
    const auto oldFont = SelectObject(screen, statusFont_);
    TEXTMETRICW textMetrics{};
    GetTextMetricsW(screen, &textMetrics);
    statusHeight_ = textMetrics.tmHeight + 4;
    constexpr std::array<UINT, 3> labels{ID_INDICATOR_MCU, ID_INDICATOR_FILEPOS, ID_INDICATOR_YCC};
    for (std::size_t index = 0; index < labels.size(); ++index) {
        const auto label = ResourceString(labels[index]);
        SIZE extent{};
        GetTextExtentPoint32W(screen, label.c_str(), static_cast<int>(label.size()), &extent);
        statusWidths_[index] = extent.cx + 8;
    }
    SelectObject(screen, oldFont); ReleaseDC(status_, screen);
    SendMessageW(status_, SB_SETTEXTW, SBT_NOBORDERS, reinterpret_cast<LPARAM>(generalStatus_.c_str()));
    for (unsigned index = 1; index != 4; ++index)
        SendMessageW(status_, SB_SETTEXTW, index, reinterpret_cast<LPARAM>(L""));
    for (std::size_t index = 0; index < docks_.size(); ++index) {
        docks_[index] = CreateWindowExW(0, dockClass, nullptr, dockStyles[index], 0, 0, 0, 0,
            window_, reinterpret_cast<HMENU>(static_cast<UINT_PTR>(dockIds[index])), options_.instance, this);
        if (!docks_[index]) return Fail(GetLastError());
    }
    if (!CreateToolbar()) return false;
    Layout();
    RequestIdle();
    return true;
}

bool MainFrame::CreateToolbar()
{
    toolbar_ = CreateWindowExW(0, TOOLBARCLASSNAMEW, nullptr, 0x5400084e,
        -2, -2, 184, 26, docks_[0], reinterpret_cast<HMENU>(static_cast<UINT_PTR>(barToolbar)), options_.instance, nullptr);
    if (!toolbar_) return Fail(GetLastError());
    if (!SetWindowSubclass(toolbar_, ToolbarProc, 1, reinterpret_cast<DWORD_PTR>(this))) return Fail(GetLastError());
    SendMessageW(toolbar_, WM_SETFONT, reinterpret_cast<WPARAM>(statusFont_), FALSE);
    SendMessageW(toolbar_, TB_BUTTONSTRUCTSIZE, sizeof(TBBUTTON), 0);
    SendMessageW(toolbar_, TB_SETBITMAPSIZE, 0, MAKELPARAM(16, 15));
    SendMessageW(toolbar_, TB_SETBUTTONSIZE, 0, MAKELPARAM(23, 22));
    SendMessageW(toolbar_, TB_SETPADDING, 0, MAKELPARAM(7, 6));

    // CToolBar's original 16-colour DIB palette is mapped to system colours.
    // Use the resource bytes, preserving every icon (including the legacy
    // About glyph); a replacement icon library changes the admitted UI.
    const HRSRC resource = FindResourceW(options_.resources, MAKEINTRESOURCEW(IDR_MAINFRAME), RT_BITMAP);
    if (!resource) return Fail(GetLastError());
    const HGLOBAL loaded = LoadResource(options_.resources, resource);
    const auto* bytes = static_cast<const BYTE*>(LockResource(loaded));
    const DWORD length = SizeofResource(options_.resources, resource);
    if (!bytes || length < sizeof(BITMAPINFOHEADER)) return Fail(ERROR_INVALID_DATA);
    std::vector<BYTE> bitmap(bytes, bytes + length);
    auto* header = reinterpret_cast<BITMAPINFOHEADER*>(bitmap.data());
    if (header->biSize != sizeof(BITMAPINFOHEADER) || header->biCompression != BI_RGB ||
        header->biBitCount > 8) return Fail(ERROR_INVALID_DATA);
    const DWORD colorCount = header->biClrUsed ? header->biClrUsed : 1u << header->biBitCount;
    const std::size_t pixelOffset = sizeof(BITMAPINFOHEADER) + static_cast<std::size_t>(colorCount) * sizeof(RGBQUAD);
    if (pixelOffset >= bitmap.size()) return Fail(ERROR_INVALID_DATA);
    auto* palette = reinterpret_cast<RGBQUAD*>(bitmap.data() + sizeof(BITMAPINFOHEADER));
    const std::array<std::pair<COLORREF, int>, 4> colors{{{RGB(0, 0, 0), COLOR_BTNTEXT},
        {RGB(128, 128, 128), COLOR_BTNSHADOW}, {RGB(192, 192, 192), COLOR_BTNFACE},
        {RGB(255, 255, 255), COLOR_BTNHIGHLIGHT}}};
    for (DWORD index = 0; index < colorCount; ++index) {
        for (const auto& [original, system] : colors) {
            if (RGB(palette[index].rgbRed, palette[index].rgbGreen, palette[index].rgbBlue) == original) {
                const COLORREF replacement = GetSysColor(system);
                palette[index].rgbRed = GetRValue(replacement);
                palette[index].rgbGreen = GetGValue(replacement);
                palette[index].rgbBlue = GetBValue(replacement);
                break;
            }
        }
    }
    HDC dc = GetDC(toolbar_);
    if (!dc) return Fail(GetLastError());
    toolbarBitmap_ = CreateDIBitmap(dc, header, CBM_INIT, bitmap.data() + pixelOffset,
        reinterpret_cast<const BITMAPINFO*>(bitmap.data()), DIB_RGB_COLORS);
    ReleaseDC(toolbar_, dc);
    if (!toolbarBitmap_) return Fail(GetLastError());
    TBADDBITMAP images{nullptr, reinterpret_cast<UINT_PTR>(toolbarBitmap_)};
    if (SendMessageW(toolbar_, TB_ADDBITMAP, 7, reinterpret_cast<LPARAM>(&images)) < 0) return Fail(ERROR_INVALID_DATA);
    constexpr std::array<UINT, 9> commands{fileNew, fileOpen, fileSaveAs, 0, editCut, editCopy, editPaste, 0, appAbout};
    std::array<TBBUTTON, 9> buttons{};
    int imageIndex = 0;
    for (std::size_t index = 0; index < buttons.size(); ++index) {
        auto& button = buttons[index];
        button.iBitmap = commands[index] ? imageIndex++ : 6;
        button.idCommand = static_cast<int>(commands[index]);
        button.fsState = TBSTATE_ENABLED;
        button.fsStyle = commands[index] ? BTNS_BUTTON : BTNS_SEP;
        button.iString = -1;
    }
    if (!SendMessageW(toolbar_, TB_ADDBUTTONSW, buttons.size(), reinterpret_cast<LPARAM>(buttons.data())))
        return Fail(ERROR_INVALID_DATA);
    SIZE extent{};
    if (!SendMessageW(toolbar_, TB_GETMAXSIZE, 0, reinterpret_cast<LPARAM>(&extent))) return Fail(ERROR_INVALID_DATA);
    toolbarWidth_ = extent.cx + 11;
    toolbarSize_ = {toolbarWidth_, 26};
    floatWidth_ = extent.cx;
    rebarTheme_ = OpenThemeData(toolbar_, L"Rebar");
    SetWindowPos(toolbar_, nullptr, -2, -2, toolbarWidth_, 26, SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
    // MFC has tooltip support without TBSTYLE_TOOLTIPS in its observed style.
    // A standalone tooltip window uses the toolbar's native hit-test routing.
    HWND tooltip = CreateWindowExW(WS_EX_TOPMOST, TOOLTIPS_CLASSW, nullptr, WS_POPUP | TTS_ALWAYSTIP,
        CW_USEDEFAULT, CW_USEDEFAULT, CW_USEDEFAULT, CW_USEDEFAULT, toolbar_, nullptr, options_.instance, nullptr);
    if (!tooltip) return Fail(GetLastError());
    SendMessageW(toolbar_, TB_SETTOOLTIPS, reinterpret_cast<WPARAM>(tooltip), 0);
    // The common control initially adds TBSTYLE_TRANSPARENT internally.
    // CToolBar removes it; retaining it exposes the white dock background.
    SendMessageW(toolbar_, TB_SETSTYLE, 0, GetWindowLongPtrW(toolbar_, GWL_STYLE));
    return true;
}

bool MainFrame::Show(int command)
{
    if (!OnOwnerThread() || !window_) return false;
    ShowWindow(window_, command);
    UpdateWindow(window_);
    SetActive(log_);
    return UpdateCommands();
}

bool MainFrame::Close()
{
    if (!OnOwnerThread()) return false;
    if (!window_) return true;
    SendMessageW(window_, WM_CLOSE, 0, 0);
    return !window_;
}

bool MainFrame::PreTranslateMessage(MSG& message)
{
    if (!OnOwnerThread() || !window_) return false;
    if (findWindow_ && IsDialogMessageW(findWindow_, &message)) return true;
    return TranslateAcceleratorW(window_, accelerators_, &message) != 0;
}

int MainFrame::Run()
{
    if (!OnOwnerThread()) return -1;
    MSG message{};
    while (window_) {
        const BOOL result = GetMessageW(&message, nullptr, 0, 0);
        if (result == -1) { Fail(GetLastError()); return -1; }
        if (!result) return static_cast<int>(message.wParam);
        if (!PreTranslateMessage(message)) { TranslateMessage(&message); DispatchMessageW(&message); }
        if (window_) UpdateCommands();
    }
    return 0;
}

bool MainFrame::SetTitle(std::wstring_view title)
{
    if (!OnOwnerThread() || !window_) return false;
    const std::wstring terminated(title);
    if (!SetWindowTextW(window_, terminated.c_str())) return Fail(GetLastError());
    return true;
}

bool MainFrame::SetStatus(FrameStatusPart part, std::wstring_view text)
{
    if (!OnOwnerThread() || !status_) return false;
    const auto index = static_cast<unsigned>(part);
    if (index > 3) return Fail(ERROR_INVALID_PARAMETER);
    const std::wstring terminated(text);
    if (index == 0) generalStatus_ = terminated;
    if (!SendMessageW(status_, SB_SETTEXTW, index == 0 ? SBT_NOBORDERS : index,
                      reinterpret_cast<LPARAM>(terminated.c_str()))) return Fail(ERROR_INVALID_DATA);
    return true;
}

bool MainFrame::AppendLog(std::span<const LogFragment> fragments, bool scrollToStart)
{
    if (!OnOwnerThread() || !log_) return false;
    SendMessageW(log_, WM_SETREDRAW, FALSE, 0);
    // Preserve the inherited AppendToLog/InsertQuickLog range, including
    // the final paragraph when an empty report receives its first fragment.
    CHARRANGE end{GetWindowTextLengthW(log_), -1};
    SendMessageW(log_, EM_EXSETSEL, 0, reinterpret_cast<LPARAM>(&end));
    for (const auto& fragment : fragments) {
        if (fragment.text.size() > static_cast<std::size_t>(LONG_MAX)) {
            SendMessageW(log_, WM_SETREDRAW, TRUE, 0);
            return Fail(ERROR_ARITHMETIC_OVERFLOW);
        }
        CHARFORMATW format{};
        format.cbSize = sizeof(format); format.dwMask = CFM_COLOR; format.crTextColor = fragment.color;
        SendMessageW(log_, EM_SETCHARFORMAT, SCF_SELECTION, reinterpret_cast<LPARAM>(&format));
        const std::wstring terminated(fragment.text);
        SendMessageW(log_, EM_REPLACESEL, FALSE, reinterpret_cast<LPARAM>(terminated.c_str()));
    }
    SendMessageW(log_, EM_SETMODIFY, FALSE, 0);
    SendMessageW(log_, WM_SETREDRAW, TRUE, 0);
    if (scrollToStart) SendMessageW(log_, EM_LINESCROLL, 0, -SendMessageW(log_, EM_GETLINECOUNT, 0, 0));
    RedrawWindow(log_, nullptr, nullptr, RDW_INVALIDATE | RDW_ERASE | RDW_FRAME | RDW_ALLCHILDREN);
    RequestIdle();
    return true;
}

bool MainFrame::ClearLog()
{
    if (!OnOwnerThread() || !log_) return false;
    if (!SetWindowTextW(log_, L"")) return Fail(GetLastError());
    SendMessageW(log_, EM_EMPTYUNDOBUFFER, 0, 0);
    SendMessageW(log_, EM_SETMODIFY, FALSE, 0);
    RequestIdle();
    return true;
}

bool MainFrame::ReplaceLog(std::span<const LogFragment> fragments, bool scrollToStart)
{
    return ClearLog() && AppendLog(fragments, scrollToStart);
}

void MainFrame::SetActive(HWND view)
{
    if (view == log_ || view == image_) {
        activeView_ = view;
        SetFocus(view);
        RequestIdle();
    }
}

bool MainFrame::ActivateLog() { if (!OnOwnerThread() || !log_) return false; SetActive(log_); return true; }
bool MainFrame::ActivateImage() { if (!OnOwnerThread() || !image_) return false; SetActive(image_); return true; }

bool MainFrame::SetBatchRunning(bool running)
{
    if (!OnOwnerThread() || !window_) return false;
    if (running && !batchRunning_) {
        stopRequested_ = false; savedTitle_ = WindowText(window_);
        SetTitle(L"JPEGsnoop - Batch processing started");
    } else if (!running && batchRunning_) SetTitle(savedTitle_);
    batchRunning_ = running;
    RequestIdle();
    return true;
}

FrameCommandState MainFrame::CommandState(UINT id) const
{
    if (id == barToolbar) return {true, toolbarVisible_};
    if (id == barStatus) return {true, statusVisible_};
    if (id == nextPane || id == previousPane || id == appExit) return {true};
    if (id == ID_FILE_STOPBATCHPROCESS) return {batchRunning_ && !stopRequested_};
    if (id == editPaste) {
        // The inherited rich-edit owner accepts these formats even when its
        // read-only control reports EM_CANPASTE false. The command itself
        // still goes through the control's ordinary WM_PASTE processing.
        static const std::array<UINT, 9> formats{CF_TEXT,
            RegisterClipboardFormatW(L"Rich Text Format"), RegisterClipboardFormatW(L"Embed Source"),
            RegisterClipboardFormatW(L"Embedded Object"), RegisterClipboardFormatW(L"FileName"),
            RegisterClipboardFormatW(L"FileNameW"), CF_METAFILEPICT, CF_DIB, CF_BITMAP};
        return {activeView_ == log_ && CountClipboardFormats() != 0 &&
            (std::any_of(formats.begin(), formats.end(), [](UINT format) {
                return format && IsClipboardFormatAvailable(format);
            }) || SendMessageW(log_, EM_CANPASTE, 0, 0) != 0)};
    }
    if (id == editUndo) return {activeView_ == log_ && SendMessageW(log_, EM_CANUNDO, 0, 0) != 0};
    if (id == editCopy || id == editCut) {
        CHARRANGE selection{};
        if (activeView_ == log_) SendMessageW(log_, EM_EXGETSEL, 0, reinterpret_cast<LPARAM>(&selection));
        return {selection.cpMin != selection.cpMax};
    }
    if (id == editRepeat)
        return {activeView_ == log_ && GetWindowTextLengthW(log_) > 0 && !searchText_.empty()};
    if (id == editFind || id == editReplace || id == editSelectAll)
        return {activeView_ == log_ && GetWindowTextLengthW(log_) > 0};
    if (id >= fileRecent && id < fileRecent + recentFiles_.size())
        return {!recentFiles_[id - fileRecent].empty()};
    if (host_.commandState) return host_.commandState(id);
    return {id == fileNew || id == fileOpen || id == appAbout};
}

void MainFrame::UpdateMenu(HMENU menu)
{
    if (menu == GetSubMenu(menu_, 0)) RebuildRecentMenu();
    const int count = GetMenuItemCount(menu);
    for (int position = 0; position < count; ++position) {
        const UINT id = GetMenuItemID(menu, position);
        if (id == 0 || id == static_cast<UINT>(-1)) continue;
        const auto state = CommandState(id);
        EnableMenuItem(menu, id, MF_BYCOMMAND | (state.enabled ? MF_ENABLED : MF_GRAYED | MF_DISABLED));
        CheckMenuItem(menu, id, MF_BYCOMMAND | (state.checked ? MF_CHECKED : MF_UNCHECKED));
        MENUITEMINFOW item{sizeof(item)};
        item.fMask = MIIM_FTYPE;
        if (GetMenuItemInfoW(menu, id, FALSE, &item)) {
            item.fType = state.radio ? item.fType | MFT_RADIOCHECK : item.fType & ~MFT_RADIOCHECK;
            SetMenuItemInfoW(menu, id, FALSE, &item);
        }
    }
}

bool MainFrame::UpdateCommands()
{
    if (!OnOwnerThread() || !toolbar_) return false;
    const int count = static_cast<int>(SendMessageW(toolbar_, TB_BUTTONCOUNT, 0, 0));
    for (int index = 0; index < count; ++index) {
        TBBUTTON button{};
        if (!SendMessageW(toolbar_, TB_GETBUTTON, index, reinterpret_cast<LPARAM>(&button))) return Fail(ERROR_INVALID_DATA);
        if (!button.idCommand) continue;
        const auto state = CommandState(static_cast<UINT>(button.idCommand));
        SendMessageW(toolbar_, TB_ENABLEBUTTON, button.idCommand, MAKELPARAM(state.enabled, 0));
        SendMessageW(toolbar_, TB_CHECKBUTTON, button.idCommand, MAKELPARAM(state.checked, 0));
    }
    return true;
}

void MainFrame::RequestIdle()
{
    if (!idlePending_ && window_) idlePending_ = PostMessageW(window_, idleMessage_, 0, 0) != FALSE;
}

void MainFrame::UpdateStatusParts(int width)
{
    const int last = width - GetSystemMetrics(SM_CXVSCROLL) - 2;
    const std::array<int, 4> edges{last - statusWidths_[0] - statusWidths_[1] - statusWidths_[2],
        last - statusWidths_[1] - statusWidths_[2], last - statusWidths_[2], last};
    SendMessageW(status_, SB_SETPARTS, edges.size(), reinterpret_cast<LPARAM>(edges.data()));
}

void MainFrame::Layout()
{
    if (!splitter_ || !toolbar_ || !status_) return;
    RECT client{}; GetClientRect(window_, &client);
    const bool docked = toolbarVisible_ && !floatingFrame_;
    const int top = docked && dockIndex_ == 0 ? toolbarSize_.cy - 2 : 0;
    const int bottomHeight = docked && dockIndex_ == 1 ? toolbarSize_.cy - 2 : 0;
    const int left = docked && dockIndex_ == 2 ? toolbarSize_.cx - 4 : 0;
    const int right = docked && dockIndex_ == 3 ? toolbarSize_.cx - 4 : 0;
    const int statusTop = Height(client) - (statusVisible_ ? statusHeight_ : 0);
    const int bottom = statusTop - bottomHeight;
    HDWP positions = BeginDeferWindowPos(6);
    if (!positions) { Fail(GetLastError()); return; }
    const auto place = [&](HWND item, int x, int y, int width, int height) {
        if (positions) positions = DeferWindowPos(positions, item, nullptr, x, y, std::max(0, width),
            std::max(0, height), SWP_NOZORDER | SWP_NOACTIVATE);
    };
    place(splitter_, left, top, Width(client) - left - right, bottom - top);
    if (statusVisible_) place(status_, 0, statusTop, Width(client), statusHeight_);
    place(docks_[0], 0, 0, Width(client), top);
    place(docks_[1], 0, bottom, Width(client), bottomHeight);
    place(docks_[2], 0, top, left, bottom - top);
    place(docks_[3], Width(client) - right, top, right, bottom - top);
    if (!positions || !EndDeferWindowPos(positions)) { Fail(GetLastError()); return; }
    if (docked) {
        RECT dock{}; GetClientRect(docks_[dockIndex_], &dock);
        if (dockIndex_ < 2) {
            dockPosition_.x = std::clamp(dockPosition_.x, -2L, std::max(-2L, dock.right - toolbarSize_.cx + 2));
            dockPosition_.y = -2;
        } else {
            dockPosition_.x = -2;
            dockPosition_.y = std::clamp(dockPosition_.y, -2L, std::max(-2L, dock.bottom - toolbarSize_.cy + 2));
        }
        SetWindowPos(toolbar_, nullptr, dockPosition_.x, dockPosition_.y, toolbarSize_.cx, toolbarSize_.cy,
            SWP_NOZORDER | SWP_NOACTIVATE);
    }
    UpdateStatusParts(Width(client));
    LayoutPanes();
}

void MainFrame::LayoutPanes()
{
    if (!log_ || !image_) return;
    RECT client{}; GetClientRect(splitter_, &client);
    const int available = std::max(0, Height(client) - 2 * splitterBorder - splitterGap);
    const int upper = std::min(upperHeight_, available);
    const int lowerY = upper + splitterBorder + splitterGap;
    HDWP positions = BeginDeferWindowPos(2);
    if (!positions) { Fail(GetLastError()); return; }
    positions = DeferWindowPos(positions, log_, nullptr, splitterBorder, splitterBorder,
        std::max(0, Width(client) - splitterBorder * 2), upper, SWP_NOZORDER | SWP_NOACTIVATE);
    if (positions) positions = DeferWindowPos(positions, image_, nullptr, splitterBorder, lowerY,
        std::max(0, Width(client) - splitterBorder * 2), available - upper, SWP_NOZORDER | SWP_NOACTIVATE);
    if (!positions || !EndDeferWindowPos(positions)) Fail(GetLastError());
    InvalidateRect(splitter_, nullptr, TRUE);
}

void MainFrame::PaintSplitter(HDC dc)
{
    RECT client{}; GetClientRect(splitter_, &client);
    const int upper = std::min(upperHeight_, std::max(0, Height(client) - 11));
    const int split = upper + 4;
    Fill(dc, client, GetSysColor(COLOR_BTNFACE));
    PaneBorder(dc, {0, 0, client.right, split});
    PaneBorder(dc, {0, upper + 7, client.right, client.bottom});
}

void MainFrame::DrawTracker()
{
    HDC dc = GetDC(splitter_);
    if (!dc) return;
    RECT client{}; GetClientRect(splitter_, &client);
    const HBRUSH previous = static_cast<HBRUSH>(SelectObject(dc, trackingBrush_));
    PatBlt(dc, 0, trackerPosition_ + 2, Width(client), 7, PATINVERT);
    SelectObject(dc, previous); ReleaseDC(splitter_, dc);
}

void MainFrame::TrackSplitter(UINT message, WPARAM first, LPARAM second)
{
    if (message == WM_LBUTTONDOWN) {
        RECT upper{}; GetWindowRect(log_, &upper);
        const int y = GET_Y_LPARAM(second);
        if (y < Height(upper) + 2 || y >= Height(upper) + 9 || tracking_) return;
        savedUpperHeight_ = upperHeight_;
        trackerPosition_ = Height(upper);
        SetCapture(splitter_); tracking_ = GetCapture() == splitter_;
        if (tracking_) DrawTracker();
        return;
    }
    if (!tracking_) return;
    if (message == WM_MOUSEMOVE) {
        RECT client{}; GetClientRect(splitter_, &client);
        const int next = std::clamp(GET_Y_LPARAM(second) - 5, 0, std::max(0, Height(client) - 11));
        if (next != trackerPosition_) { DrawTracker(); trackerPosition_ = next; DrawTracker(); }
    } else if (message == WM_LBUTTONUP || message == WM_CANCELMODE || message == WM_CAPTURECHANGED ||
               (message == WM_KEYDOWN && (first == VK_ESCAPE || first == VK_RETURN))) {
        DrawTracker(); tracking_ = false;
        upperHeight_ = (message == WM_LBUTTONUP || (message == WM_KEYDOWN && first == VK_RETURN)) ?
            trackerPosition_ : savedUpperHeight_;
        if (GetCapture() == splitter_) ReleaseCapture();
        LayoutPanes();
        if (activeView_) SetFocus(activeView_);
    }
}

void MainFrame::PaintToolbarBorder(HWND window, HDC dc)
{
    RECT bounds{}; GetWindowRect(window, &bounds); OffsetRect(&bounds, -bounds.left, -bounds.top);
    RECT client{}; GetClientRect(window, &client);
    POINT origin{}; ClientToScreen(window, &origin);
    RECT screen{}; GetWindowRect(window, &screen);
    OffsetRect(&client, origin.x - screen.left, origin.y - screen.top);
    ExcludeClipRect(dc, client.left, client.top, client.right, client.bottom);
    Fill(dc, bounds, GetSysColor(COLOR_WINDOW));
    Fill(dc, {0, 0, bounds.right, 1}, GetSysColor(COLOR_BTNSHADOW));
    Fill(dc, {0, 1, bounds.right, 2}, GetSysColor(COLOR_BTNHIGHLIGHT));
    Fill(dc, {0, bounds.bottom - 2, bounds.right, bounds.bottom - 1}, GetSysColor(COLOR_BTNSHADOW));
    Fill(dc, {0, bounds.bottom - 1, bounds.right, bounds.bottom}, GetSysColor(COLOR_BTNHIGHLIGHT));
    Fill(dc, {0, 0, 1, bounds.bottom}, GetSysColor(COLOR_BTNSHADOW));
    Fill(dc, {1, 0, 2, bounds.bottom}, GetSysColor(COLOR_BTNHIGHLIGHT));
    Fill(dc, {bounds.right - 2, 0, bounds.right - 1, bounds.bottom}, GetSysColor(COLOR_BTNSHADOW));
    Fill(dc, {bounds.right - 1, 0, bounds.right, bounds.bottom}, GetSysColor(COLOR_BTNHIGHLIGHT));
    if (floatingFrame_) return;
    // The gripper rotates with the toolbar, retaining the inherited seven
    // pixel docking margin and theme-defined grip thickness.
    const bool horizontal = dockIndex_ < 2;
    const int part = horizontal ? RP_GRIPPERVERT : RP_GRIPPER;
    SIZE size{};
    if (rebarTheme_ && SUCCEEDED(GetThemePartSize(rebarTheme_, dc, part, 0, nullptr, TS_TRUE, &size))) {
        const LONG thickness = horizontal ? size.cx : size.cy;
        const LONG inset = 2 + (7 - (7 < thickness ? 1 : 0) - thickness) / 2;
        const RECT gripper = horizontal ? RECT{inset, 2, inset + thickness, bounds.bottom - 2} :
            RECT{2, inset, bounds.right - 2, inset + thickness};
        const RECT clip = horizontal ? RECT{2, 2, 9, bounds.bottom - 2} : RECT{2, 2, bounds.right - 2, 9};
        DrawThemeBackground(rebarTheme_, dc, part, 0, &gripper, &clip);
    }
    else {
        const RECT grip = horizontal ? RECT{3, 4, 6, bounds.bottom - 4} : RECT{4, 3, bounds.right - 4, 6};
        Border(dc, grip, GetSysColor(COLOR_BTNHIGHLIGHT), GetSysColor(COLOR_BTNSHADOW));
    }
}

std::wstring MainFrame::ResourceString(UINT id) const
{
    const wchar_t* characters = nullptr;
    const int length = LoadStringW(options_.resources, id, reinterpret_cast<LPWSTR>(&characters), 0);
    return length > 0 ? std::wstring(characters, static_cast<std::size_t>(length)) : std::wstring{};
}

void MainFrame::MenuHelp(WPARAM first, LPARAM second)
{
    const UINT flags = HIWORD(first);
    if (flags == 0xffff && second == 0) {
        SetStatus(FrameStatusPart::general, L"Ready");
        return;
    }
    if (flags & (MF_POPUP | MF_SEPARATOR)) SetStatus(FrameStatusPart::general, L"");
    else {
        UINT id = LOWORD(first);
        if (id >= 0xf000 && id < 0xf1f0) id = 0xef00 + ((id - 0xf000) >> 4);
        else if (id >= 0xff00) id = 0xef1f;
        auto help = ResourceString(id);
        const auto line = help.find(L'\n');
        if (line != std::wstring::npos) help.resize(line);
        SetStatus(FrameStatusPart::general, help);
    }
}

void MainFrame::Execute(UINT id)
{
    if (batchRunning_ && id != appAbout && id != ID_FILE_STOPBATCHPROCESS) return;
    if (id == barToolbar) {
        toolbarVisible_ = !toolbarVisible_;
        ShowWindow(toolbar_, toolbarVisible_ ? SW_SHOWNOACTIVATE : SW_HIDE);
        if (floatingFrame_) {
            if (toolbarVisible_ && floatingCollapsed_) {
                RECT bounds{}; GetWindowRect(floatingFrame_, &bounds);
                FloatToolbar({bounds.left, bounds.top});
            } else ShowWindow(floatingFrame_, toolbarVisible_ ? SW_SHOWNOACTIVATE : SW_HIDE);
        }
        Layout();
    } else if (id == barStatus) {
        statusVisible_ = !statusVisible_;
        ShowWindow(status_, statusVisible_ ? SW_SHOWNOACTIVATE : SW_HIDE);
        Layout();
    } else if (id == nextPane || id == previousPane) SetActive(activeView_ == log_ ? image_ : log_);
    else if (id == appExit) SendMessageW(window_, WM_CLOSE, 0, 0);
    else if (id == editCopy || id == editCut) {
        if (CommandState(id).enabled) SendMessageW(log_, id == editCopy ? WM_COPY : WM_CUT, 0, 0);
    }
    else if (id == editSelectAll) {
        if (CommandState(id).enabled) { CHARRANGE all{0, -1}; SendMessageW(log_, EM_EXSETSEL, 0, reinterpret_cast<LPARAM>(&all)); }
    } else if (id == editFind || id == editReplace) { if (CommandState(id).enabled) StartFind(id == editReplace); }
    else if (id == editRepeat) {
        if (CommandState(id).enabled) FindNext(searchDown_, searchCase_, searchWord_);
    } else if (id == editPaste || id == editUndo) {
        if (CommandState(id).enabled) SendMessageW(log_, id == editPaste ? WM_PASTE : EM_UNDO, 0, 0);
    }
    else if (id >= fileRecent && id < fileRecent + recentFiles_.size()) {
        const auto index = static_cast<std::size_t>(id - fileRecent);
        if (host_.openRecent) host_.openRecent(index);
        else {
            const auto& path = recentFiles_[index];
            if (!path.empty() && host_.openPath) host_.openPath(path);
        }
    } else {
        if (id == ID_FILE_STOPBATCHPROCESS) {
            if (!batchRunning_ || stopRequested_) return;
            stopRequested_ = true;
            SetStatus(FrameStatusPart::general, L"Stop requested; finishing active input files...");
            SetTitle(L"JPEGsnoop - Stopping Batch Processing...");
        }
        if (host_.command) host_.command(id);
    }
    RequestIdle();
}

bool MainFrame::SetRecentFiles(std::span<const std::wstring> paths)
{
    if (!OnOwnerThread() || !menu_) return false;
    if (paths.size() > recentFiles_.size()) return Fail(ERROR_INVALID_PARAMETER);
    for (auto& entry : recentFiles_) entry.clear();
    for (std::size_t index = 0; index < paths.size(); ++index) recentFiles_[index] = paths[index];
    // The inherited command updater inserts MRU items when File is opened.
    // Keeping the resource placeholder until then is observable even after
    // the application's recent-file list has already changed.
    return true;
}

namespace {
bool RecentDirectoryMatches(std::wstring_view left, std::wstring_view right)
{
    const std::wstring a(left), b(right);
    if (lstrcmpiW(a.c_str(), b.c_str()) != 0) return false;
    if (!GetSystemMetrics(SM_DBCSENABLED)) return true;
    if (a.size() != b.size()) return false;
    std::vector<WORD> first(a.size() + 1), third(a.size() + 1), second(b.size() + 1);
    const LCID locale = GetThreadLocale();
    if (!GetStringTypeExW(locale, CT_CTYPE1, a.c_str(), -1, first.data()) ||
        !GetStringTypeExW(locale, CT_CTYPE3, a.c_str(), -1, third.data()) ||
        !GetStringTypeExW(locale, CT_CTYPE1, b.c_str(), -1, second.data())) return false;
    for (std::size_t index = 0; index < a.size(); ++index)
        if ((third[index] & C3_FULLWIDTH) && first[index] != second[index]) return false;
    return true;
}

std::wstring RecentDisplayName(const std::wstring& path, std::wstring_view currentDirectory)
{
    const auto separator = path.find_last_of(L"\\/:");
    const std::size_t filename = separator == std::wstring::npos ? 0 : separator + 1;
    std::array<wchar_t, MAX_PATH> title{};
    std::wstring name = GetFileTitleW(path.c_str() + filename, title.data(), static_cast<WORD>(title.size())) == 0 ?
        title.data() : path.substr(filename);
    if (filename == currentDirectory.size() && RecentDirectoryMatches(std::wstring_view(path).substr(0, filename), currentDirectory))
        return name;

    std::wstring display = path.substr(0, filename) + name;
    // The inherited MRU preserves the first directory on a local drive, or
    // the server/share prefix for UNC paths, and then fits trailing folders.
    constexpr std::size_t maximum = 30;
    if (display.size() <= maximum) return display;
    if (name.size() > maximum || filename <= 3 || display.size() < 3) return name;
    std::size_t prefix = 2;
    if (display.starts_with(L"\\\\")) {
        prefix = display.find(L'\\', prefix);
        if (prefix == std::wstring::npos) return name;
    }
    if (display[prefix] != L'\\') return name;
    prefix = display.find(L'\\', prefix + 1);
    if (prefix == std::wstring::npos || maximum < prefix + 5 + name.size()) return name;
    std::size_t tail = prefix;
    while (prefix + 4 + display.size() - tail > maximum) {
        tail = display.find(L'\\', tail + 1);
        if (tail == std::wstring::npos) return name;
    }
    return display.substr(0, prefix) + L"\\..." + display.substr(tail);
}
}

void MainFrame::RebuildRecentMenu()
{
    const HMENU file = GetSubMenu(menu_, 0);
    int position = -1;
    for (int index = 0; index < GetMenuItemCount(file); ++index) {
        const UINT id = GetMenuItemID(file, index);
        if (id >= fileRecent && id < fileRecent + recentFiles_.size()) { position = index; break; }
    }
    if (position == -1) { Fail(ERROR_INVALID_DATA); return; }
    for (UINT index = 0; index < recentFiles_.size(); ++index) DeleteMenu(file, fileRecent + index, MF_BYCOMMAND);
    if (recentFiles_[0].empty()) {
        InsertMenuW(file, position, MF_BYPOSITION | MF_GRAYED | MF_DISABLED, fileRecent, L"Recent File");
        return;
    }
    std::array<wchar_t, MAX_PATH + 1> current{};
    const DWORD length = GetCurrentDirectoryW(MAX_PATH, current.data());
    if (!length || length >= MAX_PATH) return;
    current[length] = L'\\';
    const std::wstring_view directory(current.data(), static_cast<std::size_t>(length) + 1);
    for (std::size_t index = 0; index < recentFiles_.size() && !recentFiles_[index].empty(); ++index) {
        const std::wstring display = RecentDisplayName(recentFiles_[index], directory);
        std::wstring escaped;
        for (const wchar_t character : display) { escaped += character; if (character == L'&') escaped += L'&'; }
        const auto label = L"&" + std::to_wstring(index + 1) + L" " + escaped;
        if (!InsertMenuW(file, static_cast<UINT>(position + index), MF_BYPOSITION | MF_STRING,
                         fileRecent + index, label.c_str())) { Fail(GetLastError()); return; }
    }
}

UINT_PTR CALLBACK MainFrame::FindHook(HWND, UINT, WPARAM, LPARAM)
{
    // Retain the standard modeless common-dialog initialization.
    return 0;
}

bool MainFrame::StartFind(bool replace)
{
    firstSearch_ = true;
    if (findWindow_) {
        if (findOnly_ != replace) { SetActiveWindow(findWindow_); ShowWindow(findWindow_, SW_SHOW); return true; }
        SendMessageW(findWindow_, WM_CLOSE, 0, 0);
    }
    auto selected = SelectedText();
    if (selected.empty() || selected.find_first_of(L"\n\r") != std::wstring::npos) selected = searchText_;
    wcsncpy_s(findText_.data(), findText_.size(), selected.c_str(), _TRUNCATE);
    wcsncpy_s(replacementText_.data(), replacementText_.size(), replaceText_.c_str(), _TRUNCATE);
    const DWORD searchFlags = (searchDown_ ? FR_DOWN : 0u) | (searchCase_ ? FR_MATCHCASE : 0u) |
        (searchWord_ ? FR_WHOLEWORD : 0u);
    find_ = {};
    find_.lStructSize = sizeof(find_); find_.hwndOwner = log_;
    find_.Flags = FR_ENABLEHOOK | searchFlags;
    find_.lpstrFindWhat = findText_.data(); find_.wFindWhatLen = static_cast<WORD>(findText_.size());
    find_.lpstrReplaceWith = replacementText_.data(); find_.wReplaceWithLen = static_cast<WORD>(replacementText_.size());
    find_.lpfnHook = FindHook; find_.lCustData = reinterpret_cast<LPARAM>(this);
    // The inherited modeless common dialog retains its template position
    // relative to the view. Unlike application modal prompts it is not
    // automatically centered; its owner then explicitly activates/shows it.
    findWindow_ = replace ? ReplaceTextW(&find_) : FindTextW(&find_);
    if (!findWindow_) return Fail(CommDlgExtendedError());
    findOnly_ = !replace;
    SetActiveWindow(findWindow_); ShowWindow(findWindow_, SW_SHOW);
    return true;
}

bool MainFrame::FindNext(bool down, bool matchCase, bool wholeWord)
{
    if (FindMatch(down, matchCase, wholeWord)) return true;
    firstSearch_ = true;
    MessageBeep(MB_ICONHAND);
    return false;
}

std::wstring MainFrame::SelectedText() const
{
    CHARRANGE selection{}; SendMessageW(log_, EM_EXGETSEL, 0, reinterpret_cast<LPARAM>(&selection));
    if (selection.cpMax <= selection.cpMin) return {};
    std::wstring text(static_cast<std::size_t>(selection.cpMax - selection.cpMin) + 1, L'\0');
    const auto length = SendMessageW(log_, EM_GETSELTEXT, 0, reinterpret_cast<LPARAM>(text.data()));
    text.resize(static_cast<std::size_t>(length));
    return text;
}

bool MainFrame::FindMatch(bool down, bool matchCase, bool wholeWord)
{
    FINDTEXTEXW query{};
    SendMessageW(log_, EM_EXGETSEL, 0, reinterpret_cast<LPARAM>(&query.chrg));
    if (firstSearch_) {
        initialSearchPosition_ = down ? query.chrg.cpMin : query.chrg.cpMax;
        firstSearch_ = false; changedFindRange_ = false;
    }
    const LONG length = GetWindowTextLengthW(log_);
    if (query.chrg.cpMin != query.chrg.cpMax)
        query.chrg.cpMin = down ? std::min(query.chrg.cpMin + 1, length) : std::max(query.chrg.cpMin - 1, 0L);
    query.chrg.cpMax = down ? length : 0;
    query.lpstrText = searchText_.data();
    const DWORD flags = (down ? FR_DOWN : 0u) | (matchCase ? FR_MATCHCASE : 0u) | (wholeWord ? FR_WHOLEWORD : 0u);
    const auto select = [&] {
        if (SendMessageW(log_, EM_FINDTEXTEXW, flags, reinterpret_cast<LPARAM>(&query)) == -1) return false;
        SendMessageW(log_, EM_EXSETSEL, 0, reinterpret_cast<LPARAM>(&query.chrgText));
        SendMessageW(log_, EM_SCROLLCARET, 0, 0); RequestIdle();
        return true;
    };
    if (select()) { changedFindRange_ = true; return true; }
    if (changedFindRange_) return false;
    changedFindRange_ = true;
    const auto textLength = static_cast<LONG>(searchText_.size());
    if (down) {
        query.chrg = {0, std::min(initialSearchPosition_ + textLength, length)};
        initialSearchPosition_ = 0;
    } else {
        query.chrg = {length, std::max(initialSearchPosition_ - textLength, 0L)};
        initialSearchPosition_ = length;
    }
    return select();
}

void MainFrame::ReplaceFound(bool all)
{
    if (!all) {
        const auto selected = SelectedText();
        const bool matches = searchCase_ ? lstrcmpW(selected.c_str(), searchText_.c_str()) == 0 :
            lstrcmpiW(selected.c_str(), searchText_.c_str()) == 0;
        if (matches) SendMessageW(log_, EM_REPLACESEL, FALSE, reinterpret_cast<LPARAM>(replaceText_.c_str()));
        if (FindNext(searchDown_, searchCase_, searchWord_)) AdjustFindPosition();
        return;
    }
    searchDown_ = true;
    CHARRANGE selection{}; SendMessageW(log_, EM_EXGETSEL, 0, reinterpret_cast<LPARAM>(&selection));
    LONG initial = selection.cpMin;
    SendMessageW(log_, EM_HIDESELECTION, TRUE, FALSE);
    selection = {0, 0}; SendMessageW(log_, EM_EXSETSEL, 0, reinterpret_cast<LPARAM>(&selection));
    while (FindMatch(true, searchCase_, searchWord_)) {
        SendMessageW(log_, EM_EXGETSEL, 0, reinterpret_cast<LPARAM>(&selection));
        SendMessageW(log_, EM_REPLACESEL, FALSE, reinterpret_cast<LPARAM>(replaceText_.c_str()));
        if (selection.cpMin < initial)
            initial += static_cast<LONG>(replaceText_.size()) - static_cast<LONG>(searchText_.size());
    }
    firstSearch_ = true; MessageBeep(MB_ICONHAND);
    selection = {initial, initial}; SendMessageW(log_, EM_EXSETSEL, 0, reinterpret_cast<LPARAM>(&selection));
    SendMessageW(log_, EM_HIDESELECTION, FALSE, FALSE); RequestIdle();
}

void MainFrame::AdjustFindPosition()
{
    if (!findWindow_) return;
    CHARRANGE selection{}; SendMessageW(log_, EM_EXGETSEL, 0, reinterpret_cast<LPARAM>(&selection));
    POINT point{};
    SendMessageW(log_, EM_POSFROMCHAR, reinterpret_cast<WPARAM>(&point), selection.cpMin);
    ClientToScreen(log_, &point);
    RECT bounds{}; GetWindowRect(findWindow_, &bounds);
    if (!PtInRect(&bounds, point)) return;
    if (point.y > Height(bounds)) OffsetRect(&bounds, 0, point.y - bounds.bottom - 20);
    else if (point.y + Height(bounds) < GetSystemMetrics(SM_CYSCREEN)) OffsetRect(&bounds, 0, 40 + point.y - bounds.top);
    MoveWindow(findWindow_, bounds.left, bounds.top, Width(bounds), Height(bounds), TRUE);
}

SIZE MainFrame::ConfigureToolbar(bool horizontal, bool floating, int length, bool lengthy, bool commit)
{
    const int count = static_cast<int>(SendMessageW(toolbar_, TB_BUTTONCOUNT, 0, 0));
    std::vector<TBBUTTON> buttons(static_cast<std::size_t>(count));
    for (int index = 0; index < count; ++index)
        SendMessageW(toolbar_, TB_GETBUTTON, index, reinterpret_cast<LPARAM>(&buttons[static_cast<std::size_t>(index)]));
    const DWORD packed = static_cast<DWORD>(SendMessageW(toolbar_, TB_GETBUTTONSIZE, 0, 0));
    const SIZE buttonSize{LOWORD(packed), HIWORD(packed)};
    const SIZE content = ArrangeButtons(buttons, buttonSize, length, lengthy);
    const SIZE result{content.cx + 4 + (horizontal && !floating ? 7 : 0),
                      content.cy + 4 + (!horizontal && !floating ? 7 : 0)};
    if (commit) {
        for (int index = 0; index < count; ++index) {
            TBBUTTON existing{};
            SendMessageW(toolbar_, TB_GETBUTTON, index, reinterpret_cast<LPARAM>(&existing));
            const auto& replacement = buttons[static_cast<std::size_t>(index)];
            if (existing.fsState == replacement.fsState) continue;
            // Reinsert changed wrap states as the inherited toolbar does.
            // Updating TBIF_STATE alone leaves native item rectangles stale.
            if (!SendMessageW(toolbar_, TB_DELETEBUTTON, index, 0) ||
                !SendMessageW(toolbar_, TB_INSERTBUTTONW, index, reinterpret_cast<LPARAM>(&replacement)))
                throw std::runtime_error("cannot update wrapped toolbar buttons");
        }
        toolbarSize_ = result;
        if (floating) floatWidth_ = content.cx;
    }
    return result;
}

bool MainFrame::ToggleToolbarFloating()
{
    if (floatingFrame_) {
        RECT position{dockPosition_.x, dockPosition_.y, dockPosition_.x, dockPosition_.y};
        MapWindowPoints(docks_[dockIndex_], nullptr, reinterpret_cast<POINT*>(&position), 2);
        return DockToolbar(dockIndex_, position);
    }
    POINT position = lastFloatPosition_;
    if (position.x < 0 || position.y < 0) {
        position = dockPosition_; ClientToScreen(docks_[dockIndex_], &position);
    }
    return FloatToolbar(position);
}

bool MainFrame::FloatToolbar(POINT position)
{
    const bool create = !floatingFrame_;
    floatingCollapsed_ = false;
    const SIZE size = ConfigureToolbar(true, true, floatWidth_, false, true);
    RECT bounds{0, 0, size.cx - 4, size.cy - 4};
    if (!AdjustWindowRectEx(&bounds, toolFrameStyle, FALSE, toolFrameExtended)) return Fail(GetLastError());
    if (create) {
        floatingFrame_ = CreateWindowExW(toolFrameExtended, toolFrameClass, L"", toolFrameStyle & ~WS_VISIBLE,
            position.x, position.y, Width(bounds), Height(bounds), window_, nullptr, options_.instance, this);
        if (!floatingFrame_) return Fail(GetLastError());
        if (const HMENU system = GetSystemMenu(floatingFrame_, FALSE)) {
            for (const UINT command : {SC_SIZE, SC_MINIMIZE, SC_MAXIMIZE, SC_RESTORE})
                DeleteMenu(system, command, MF_BYCOMMAND);
            const auto hide = ResourceString(0xf011);
            if (!hide.empty()) {
                DeleteMenu(system, SC_CLOSE, MF_BYCOMMAND);
                AppendMenuW(system, MF_STRING | MF_ENABLED, SC_CLOSE, hide.c_str());
            }
        }
        floatingDock_ = CreateWindowExW(0, dockClass, L"", 0x54002000, 0, 0, 0, 0,
            floatingFrame_, reinterpret_cast<HMENU>(static_cast<UINT_PTR>(0xe81f)), options_.instance, this);
        if (!floatingDock_) { DestroyWindow(floatingFrame_); return Fail(GetLastError()); }
        SetParent(toolbar_, floatingDock_);
    } else SetWindowPos(floatingFrame_, nullptr, position.x, position.y, Width(bounds), Height(bounds),
                       SWP_NOZORDER | SWP_NOACTIVATE);
    SetWindowPos(toolbar_, nullptr, -2, -2, size.cx, size.cy,
        SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
    lastFloatPosition_ = position;
    LayoutFloatingToolbar(); Layout();
    ShowWindow(floatingFrame_, toolbarVisible_ ? SW_SHOWNOACTIVATE : SW_HIDE);
    SendMessageW(floatingFrame_, WM_NCACTIVATE, GetActiveWindow() == window_, 0);
    UpdateWindow(floatingFrame_);
    return true;
}

bool MainFrame::DockToolbar(unsigned index, RECT position)
{
    if (index >= docks_.size()) return Fail(ERROR_INVALID_PARAMETER);
    if (floatingFrame_) {
        RECT previous{}; GetWindowRect(floatingFrame_, &previous);
        lastFloatPosition_ = {previous.left, previous.top};
    }
    const HWND oldFrame = floatingFrame_;
    MapWindowPoints(nullptr, docks_[index], reinterpret_cast<POINT*>(&position), 2);
    dockIndex_ = index; dockPosition_ = {position.left, position.top};
    SetParent(toolbar_, docks_[index]);
    floatingFrame_ = nullptr; floatingDock_ = nullptr; floatingCollapsed_ = false;
    const SIZE size = ConfigureToolbar(index < 2, false, index < 2 ? 32767 : 0, false, true);
    SetWindowPos(toolbar_, nullptr, dockPosition_.x, dockPosition_.y, size.cx, size.cy,
        SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
    if (oldFrame) DestroyWindow(oldFrame);
    Layout();
    if (activeView_) SetFocus(activeView_);
    return true;
}

void MainFrame::TrackToolbar(POINT point, UINT sizing)
{
    if (toolbarTracking_ || GetCapture()) return;
    MSG pending{};
    while (PeekMessageW(&pending, nullptr, WM_PAINT, WM_PAINT, PM_REMOVE)) DispatchMessageW(&pending);
    const bool wasFloating = floatingFrame_ != nullptr;
    const bool wasHorizontal = wasFloating || dockIndex_ < 2;
    RECT bar{}; GetWindowRect(toolbar_, &bar);
    const auto anchored = [&](SIZE size) { return RECT{bar.left, bar.top, bar.left + size.cx, bar.top + size.cy}; };
    RECT horizontal = anchored(ConfigureToolbar(true, wasFloating, 32767, false, false));
    RECT vertical = anchored(ConfigureToolbar(false, wasFloating, 0, false, false));
    RECT floating = anchored(ConfigureToolbar(true, wasFloating, floatWidth_, false, false));
    RECT requested = floating;
    RECT actual = floating;
    AdjustWindowRectEx(&floating, toolFrameStyle, FALSE, WS_EX_PALETTEWINDOW);
    InflateRect(&floating, -2, -2);
    const SIZE frameBorder{Width(floating) - Width(actual), Height(floating) - Height(actual)};
    if (!sizing) { IncludePoint(horizontal, point); IncludePoint(vertical, point); IncludePoint(floating, point); }
    const HWND desktop = GetDesktopWindow();
    const bool locked = LockWindowUpdate(desktop) != FALSE;
    HDC dc = GetDCEx(desktop, nullptr, DCX_WINDOW | DCX_CACHE | (locked ? DCX_LOCKWINDOWUPDATE : 0));
    if (!dc) { if (locked) LockWindowUpdate(nullptr); Fail(GetLastError()); return; }
    SetLayout(dc, 0); // GDI's left-to-right layout has no flags set.
    RECT previous{};
    SIZE previousThickness{};
    bool previousDither = false, forceFloat = false, flip = false, accepted = false;
    int candidate = -1;
    const auto intersectsDock = [&](RECT rectangle, bool horizontalOnly) {
        for (unsigned index = 0; index < docks_.size(); ++index) {
            if ((index < 2) != horizontalOnly || !IsWindowVisible(docks_[index])) continue;
            RECT bounds{}, overlap{}; GetWindowRect(docks_[index], &bounds);
            if (bounds.left == bounds.right) ++bounds.right;
            if (bounds.top == bounds.bottom) ++bounds.bottom;
            if (IntersectRect(&overlap, &bounds, &rectangle)) return static_cast<int>(index);
        }
        return -1;
    };
    const auto chooseDock = [&] {
        if (forceFloat || sizing) return -1;
        const bool horizontalFirst = wasHorizontal != flip;
        int match = intersectsDock(horizontalFirst ? horizontal : vertical, horizontalFirst);
        if (!flip && match < 0) {
            const int a = intersectsDock(vertical, true), b = intersectsDock(horizontal, true);
            if (a == b) match = a;
        }
        if (!flip && match < 0) {
            const int a = intersectsDock(horizontal, false), b = intersectsDock(vertical, false);
            if (a == b) match = a;
        }
        return match;
    };
    const auto feedback = [&] {
        InvertDragBorder(dc, previous, previousThickness,
            previousDither ? trackingBrush_ : static_cast<HBRUSH>(GetStockObject(WHITE_BRUSH)));
        previousDither = candidate < 0;
        previous = candidate < 0 ? floating : candidate < 2 ? horizontal : vertical;
        previousThickness = candidate < 0 ? SIZE{GetSystemMetrics(SM_CXFRAME) - 1, GetSystemMetrics(SM_CYFRAME) - 1} : SIZE{1, 1};
        if (candidate >= 0) InflateRect(&previous, -1, -1);
        InvertDragBorder(dc, previous, previousThickness,
            previousDither ? trackingBrush_ : static_cast<HBRUSH>(GetStockObject(WHITE_BRUSH)));
    };
    const auto cleanup = [&] {
        InvertDragBorder(dc, previous, previousThickness,
            previousDither ? trackingBrush_ : static_cast<HBRUSH>(GetStockObject(WHITE_BRUSH)));
        if (GetCapture() == toolbar_) ReleaseCapture();
        if (locked) LockWindowUpdate(nullptr);
        ReleaseDC(desktop, dc); toolbarTracking_ = false;
    };
    try {
        toolbarTracking_ = true;
        candidate = chooseDock(); feedback();
        SetCapture(toolbar_);
        while (GetCapture() == toolbar_) {
            MSG message{};
            const BOOL received = GetMessageW(&message, nullptr, 0, 0);
            if (received <= 0) {
                if (!received) PostQuitMessage(static_cast<int>(message.wParam));
                else Fail(GetLastError());
                break;
            }
            if (message.message == WM_LBUTTONUP) { accepted = true; break; }
            if (message.message == WM_RBUTTONDOWN ||
                (message.message == WM_KEYDOWN && message.wParam == VK_ESCAPE)) break;
            if (message.message == WM_MOUSEMOVE) {
                const LONG dx = message.pt.x - point.x, dy = message.pt.y - point.y;
                if (!sizing) {
                    OffsetRect(&horizontal, dx, dy); OffsetRect(&vertical, dx, dy); OffsetRect(&floating, dx, dy);
                    candidate = chooseDock();
                } else {
                    const bool lengthy = sizing == HTTOP || sizing == HTBOTTOM;
                    if (sizing == HTLEFT) requested.left += dx;
                    else if (sizing == HTRIGHT) requested.right += dx;
                    else if (sizing == HTTOP) requested.top += dy;
                    else requested.bottom += dy;
                    const SIZE size = ConfigureToolbar(true, true,
                        std::max(0, (lengthy ? Height(requested) : Width(requested)) - 4), lengthy, false);
                    RECT next = floating;
                    if (sizing == HTLEFT || sizing == HTTOP) {
                        next.left = next.right - size.cx - frameBorder.cx;
                        next.top = next.bottom - size.cy - frameBorder.cy;
                    } else {
                        next.right = next.left + size.cx + frameBorder.cx;
                        next.bottom = next.top + size.cy + frameBorder.cy;
                    }
                    RECT screen{GetSystemMetrics(SM_XVIRTUALSCREEN), GetSystemMetrics(SM_YVIRTUALSCREEN), 0, 0}, overlap{};
                    screen.right = screen.left + GetSystemMetrics(SM_CXVIRTUALSCREEN);
                    screen.bottom = screen.top + GetSystemMetrics(SM_CYVIRTUALSCREEN);
                    if (IntersectRect(&overlap, &screen, &next)) {
                        floating = next;
                        if (sizing == HTLEFT || sizing == HTTOP) {
                            actual.left = actual.right - size.cx; actual.top = actual.bottom - size.cy;
                        } else { actual.right = actual.left + size.cx; actual.bottom = actual.top + size.cy; }
                    }
                }
                point = message.pt; feedback();
            } else if (message.message == WM_KEYDOWN || message.message == WM_KEYUP) {
                if (!sizing && (message.wParam == VK_CONTROL || message.wParam == VK_SHIFT)) {
                    const bool down = message.message == WM_KEYDOWN;
                    if (message.wParam == VK_CONTROL) forceFloat = down; else flip = down;
                    candidate = chooseDock(); feedback();
                }
            } else DispatchMessageW(&message);
        }
    } catch (...) { cleanup(); throw; }
    cleanup();
    if (!accepted || !window_ || !toolbar_) return;
    if (sizing) {
        ConfigureToolbar(true, true, Width(actual) - 4, false, true);
        FloatToolbar({floating.left, floating.top});
    } else if (candidate >= 0) DockToolbar(static_cast<unsigned>(candidate), candidate < 2 ? horizontal : vertical);
    else FloatToolbar({floating.left, floating.top});
}

void MainFrame::LayoutFloatingToolbar()
{
    if (!floatingFrame_ || !floatingDock_) return;
    RECT client{}; GetClientRect(floatingFrame_, &client);
    SetWindowPos(floatingDock_, nullptr, 0, 0, floatingCollapsed_ ? 0 : Width(client),
        floatingCollapsed_ ? 0 : Height(client), SWP_NOZORDER | SWP_NOACTIVATE);
}

LRESULT CALLBACK MainFrame::FrameProc(HWND window, UINT message, WPARAM first, LPARAM second)
{
    auto* self = reinterpret_cast<MainFrame*>(GetWindowLongPtrW(window, GWLP_USERDATA));
    if (message == WM_NCCREATE) {
        self = static_cast<MainFrame*>(reinterpret_cast<CREATESTRUCTW*>(second)->lpCreateParams);
        self->window_ = window;
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
    }
    if (!self) return DefWindowProcW(window, message, first, second);
    try { return self->Handle(message, first, second); }
    catch (...) {
        self->Fail(ERROR_UNHANDLED_EXCEPTION);
        return message == WM_CREATE ? -1 : DefWindowProcW(window, message, first, second);
    }
}

LRESULT MainFrame::Handle(UINT message, WPARAM first, LPARAM second)
{
    if (message == findMessage_ && findMessage_) {
        const auto* request = reinterpret_cast<const FINDREPLACEW*>(second);
        if (request == &find_) {
            if (request->Flags & FR_DIALOGTERM) findWindow_ = nullptr;
            else {
                searchText_ = findText_.data();
                searchDown_ = (request->Flags & FR_DOWN) != 0;
                searchCase_ = (request->Flags & FR_MATCHCASE) != 0;
                searchWord_ = (request->Flags & FR_WHOLEWORD) != 0;
                if (request->Flags & FR_FINDNEXT) {
                    if (FindNext(searchDown_, searchCase_, searchWord_)) AdjustFindPosition();
                } else if (request->Flags & (FR_REPLACE | FR_REPLACEALL)) {
                    replaceText_ = replacementText_.data();
                    ReplaceFound((request->Flags & FR_REPLACEALL) != 0);
                }
            }
        }
        return 0;
    }
    switch (message) {
    case WM_CREATE: return CreateChildren() ? 0 : -1;
    case WM_SIZE: if (first != SIZE_MINIMIZED) Layout(); return 0;
    case WM_SETFOCUS: if (activeView_) SetFocus(activeView_); return 0;
    case WM_ACTIVATE: if (LOWORD(first) != WA_INACTIVE && activeView_ && !HIWORD(first)) SetFocus(activeView_); break;
    case WM_NCACTIVATE:
        if (floatingFrame_) DefWindowProcW(floatingFrame_, WM_NCACTIVATE, first, second);
        break;
    case WM_ENABLE:
        if (floatingFrame_) EnableWindow(floatingFrame_, first != FALSE);
        break;
    case WM_INITMENUPOPUP: if (!HIWORD(second)) UpdateMenu(reinterpret_cast<HMENU>(first)); return 0;
    case WM_MENUSELECT: MenuHelp(first, second); return 0;
    case WM_COMMAND:
        if (second == 0 && (HIWORD(first) == 0 || HIWORD(first) == 1)) Execute(LOWORD(first));
        else if (reinterpret_cast<HWND>(second) == log_) RequestIdle();
        return 0;
    case WM_NOTIFY: {
        const auto* notice = reinterpret_cast<const NMHDR*>(second);
        if (notice->code == TTN_GETDISPINFOW) {
            auto* information = reinterpret_cast<NMTTDISPINFOW*>(second);
            tooltipText_ = ResourceString(static_cast<UINT>(notice->idFrom));
            const auto line = tooltipText_.find(L'\n');
            tooltipText_ = line == std::wstring::npos ? L"" : tooltipText_.substr(line + 1);
            information->lpszText = tooltipText_.data();
        } else if (notice->hwndFrom == log_ && notice->code == EN_SELCHANGE) RequestIdle();
        else if (notice->hwndFrom == toolbar_ && notice->code == TBN_HOTITEMCHANGE) {
            const auto* hot = reinterpret_cast<const NMTBHOTITEM*>(second);
            toolbarHelpActive_ = (hot->dwFlags & HICF_LEAVING) == 0;
            if (!toolbarHelpActive_) SetStatus(FrameStatusPart::general, L"Ready");
            else MenuHelp(MAKEWPARAM(hot->idNew, 0), 0);
        }
        return 0;
    }
    case WM_CLOSE:
        if (batchRunning_) {
            const jpeg_ui::detail::SystemDialogPlacement placement({options_.resources, window_, L"JPEGsnoop", true});
            MessageBoxW(window_, L"Batch processing is running. Please wait for completion before closing JPEGsnoop.",
                        L"JPEGsnoop", MB_OK | MB_ICONEXCLAMATION);
            return 0;
        }
        if (!host_.closeRequested || host_.closeRequested()) DestroyWindow(window_);
        return 0;
    case idleMessage_: idlePending_ = false; UpdateCommands(); return 0;
    case WM_NCDESTROY: {
        const HWND old = window_;
        SetWindowLongPtrW(old, GWLP_USERDATA, 0);
        window_ = nullptr; log_ = nullptr; image_ = nullptr; toolbar_ = nullptr;
        status_ = nullptr; splitter_ = nullptr; findWindow_ = nullptr; activeView_ = nullptr;
        menu_ = nullptr; // The window manager destroyed the attached menu.
        return DefWindowProcW(old, message, first, second);
    }
    default: break;
    }
    return DefWindowProcW(window_, message, first, second);
}

LRESULT CALLBACK MainFrame::SplitterProc(HWND window, UINT message, WPARAM first, LPARAM second)
{
    auto* self = reinterpret_cast<MainFrame*>(GetWindowLongPtrW(window, GWLP_USERDATA));
    if (message == WM_NCCREATE) {
        self = static_cast<MainFrame*>(reinterpret_cast<CREATESTRUCTW*>(second)->lpCreateParams);
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
    }
    if (!self) return DefWindowProcW(window, message, first, second);
    switch (message) {
    case WM_SIZE: self->LayoutPanes(); return 0;
    case WM_PAINT: {
        PAINTSTRUCT paint{}; const HDC dc = BeginPaint(window, &paint);
        self->PaintSplitter(dc); EndPaint(window, &paint); return 0;
    }
    case WM_PRINTCLIENT: self->PaintSplitter(reinterpret_cast<HDC>(first)); return 0;
    case WM_ERASEBKGND: return 1;
    case WM_SETFOCUS: if (self->activeView_) SetFocus(self->activeView_); return 0;
    case WM_SETCURSOR: {
        POINT cursor{}; GetCursorPos(&cursor); ScreenToClient(window, &cursor);
        RECT upper{}; GetWindowRect(self->log_, &upper);
        if (cursor.y >= Height(upper) + 2 && cursor.y < Height(upper) + 9) {
            SetCursor(LoadCursorW(nullptr, IDC_SIZENS)); return TRUE;
        }
        break;
    }
    case WM_LBUTTONDOWN: case WM_MOUSEMOVE: case WM_LBUTTONUP:
    case WM_CANCELMODE: case WM_CAPTURECHANGED: case WM_KEYDOWN:
        self->TrackSplitter(message, first, second); return 0;
    case WM_COMMAND: case WM_NOTIFY: return SendMessageW(self->window_, message, first, second);
    default: break;
    }
    return DefWindowProcW(window, message, first, second);
}

LRESULT CALLBACK MainFrame::DockProc(HWND window, UINT message, WPARAM first, LPARAM second)
{
    auto* self = reinterpret_cast<MainFrame*>(GetWindowLongPtrW(window, GWLP_USERDATA));
    if (message == WM_NCCREATE) {
        self = static_cast<MainFrame*>(reinterpret_cast<CREATESTRUCTW*>(second)->lpCreateParams);
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
    }
    if (!self) return DefWindowProcW(window, message, first, second);
    if (message == WM_NCCALCSIZE) {
        RECT* rectangle = first ? &reinterpret_cast<NCCALCSIZE_PARAMS*>(second)->rgrc[0] : reinterpret_cast<RECT*>(second);
        const int id = GetDlgCtrlID(window);
        if (id == 0xe81f) return 0;
        if (id == static_cast<int>(dockIds[1])) rectangle->bottom -= 2;
        else {
            rectangle->top += 2;
            if (id != static_cast<int>(dockIds[0])) rectangle->bottom -= 2;
        }
        return 0;
    }
    if (message == WM_NCPAINT) {
        HDC dc = GetWindowDC(window);
        if (dc) {
            RECT bounds{}; GetWindowRect(window, &bounds);
            const int id = GetDlgCtrlID(window);
            if (id != 0xe81f && id != static_cast<int>(dockIds[1])) {
                Fill(dc, {0, 0, Width(bounds), 1}, GetSysColor(COLOR_BTNSHADOW));
                Fill(dc, {0, 1, Width(bounds), 2}, GetSysColor(COLOR_BTNHIGHLIGHT));
            }
            if (id != 0xe81f && id != static_cast<int>(dockIds[0])) {
                Fill(dc, {0, Height(bounds) - 2, Width(bounds), Height(bounds) - 1}, GetSysColor(COLOR_BTNSHADOW));
                Fill(dc, {0, Height(bounds) - 1, Width(bounds), Height(bounds)}, GetSysColor(COLOR_BTNHIGHLIGHT));
            }
            ReleaseDC(window, dc);
        }
        return 0;
    }
    if (message == WM_COMMAND || message == WM_NOTIFY) return SendMessageW(self->window_, message, first, second);
    return DefWindowProcW(window, message, first, second);
}

LRESULT CALLBACK MainFrame::ToolFrameProc(HWND window, UINT message, WPARAM first, LPARAM second)
{
    auto* self = reinterpret_cast<MainFrame*>(GetWindowLongPtrW(window, GWLP_USERDATA));
    if (message == WM_NCCREATE) {
        self = static_cast<MainFrame*>(reinterpret_cast<CREATESTRUCTW*>(second)->lpCreateParams);
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
    }
    if (!self) return DefWindowProcW(window, message, first, second);
    try {
        switch (message) {
        case WM_MOUSEACTIVATE:
            SetActiveWindow(self->window_);
            return MA_NOACTIVATE;
        case WM_NCACTIVATE:
            return DefWindowProcW(window, message, GetActiveWindow() == self->window_ || first, second);
        case WM_GETMINMAXINFO: {
            DefWindowProcW(window, message, first, second);
            RECT outer{}, client{};
            GetWindowRect(window, &outer); GetClientRect(window, &client);
            auto* limits = reinterpret_cast<MINMAXINFO*>(second);
            limits->ptMinTrackSize = {Width(outer) - Width(client), Height(outer) - Height(client)};
            return 0;
        }
        case WM_NCHITTEST: {
            const LRESULT hit = DefWindowProcW(window, message, first, second);
            if (GetKeyState(VK_RBUTTON) < 0) return HTNOWHERE;
            if (hit == HTSYSMENU) return HTCAPTION;
            RECT bounds{}; GetWindowRect(window, &bounds);
            InflateRect(&bounds, -GetSystemMetrics(SM_CXFRAME), -GetSystemMetrics(SM_CYFRAME));
            const LONG y = GET_Y_LPARAM(second);
            if (hit == HTTOPLEFT) return y < bounds.top ? HTTOP : HTLEFT;
            if (hit == HTTOPRIGHT) return y < bounds.top ? HTTOP : HTRIGHT;
            if (hit == HTBOTTOMLEFT) return y > bounds.bottom ? HTBOTTOM : HTLEFT;
            if (hit == HTBOTTOMRIGHT || hit == HTGROWBOX) return y > bounds.bottom ? HTBOTTOM : HTRIGHT;
            return hit;
        }
        case WM_NCLBUTTONDOWN:
            if (first == HTCAPTION || (first >= HTLEFT && first <= HTBOTTOMRIGHT)) {
                SetActiveWindow(self->window_);
                self->TrackToolbar({GET_X_LPARAM(second), GET_Y_LPARAM(second)},
                    first == HTCAPTION ? 0 : static_cast<UINT>(first));
                return 0;
            }
            break;
        case WM_NCLBUTTONDBLCLK:
            if (first == HTCAPTION) { self->ToggleToolbarFloating(); return 0; }
            break;
        case WM_SIZE: self->LayoutFloatingToolbar(); return 0;
        case WM_CLOSE:
            if (self->toolbarVisible_) self->Execute(barToolbar);
            // Closing the mini-frame hides all its bars and recalculates
            // the empty dock. View > Toolbar merely hides it and retains
            // its previous dimensions. Let the native caption/nonclient
            // implementation constrain the zero-content window size.
            self->floatingCollapsed_ = true;
            {
                RECT empty{};
                if (!AdjustWindowRectEx(&empty, toolFrameStyle, FALSE, WS_EX_PALETTEWINDOW))
                    self->Fail(GetLastError());
                else SetWindowPos(window, nullptr, 0, 0, Width(empty), Height(empty),
                    SWP_NOACTIVATE | SWP_NOMOVE | SWP_NOZORDER);
                self->LayoutFloatingToolbar();
            }
            return 0;
        case WM_SYSCOMMAND:
            if ((first & 0xfff0) != SC_CLOSE || (GetKeyState(VK_F4) < 0 && GetKeyState(VK_MENU) < 0))
                return SendMessageW(self->window_, WM_SYSCOMMAND, first, second);
            break;
        case WM_COMMAND: case WM_NOTIFY: return SendMessageW(self->window_, message, first, second);
        case WM_NCDESTROY:
            SetWindowLongPtrW(window, GWLP_USERDATA, 0);
            if (self->floatingFrame_ == window) { self->floatingFrame_ = nullptr; self->floatingDock_ = nullptr; }
            break;
        default: break;
        }
    } catch (...) { self->Fail(ERROR_UNHANDLED_EXCEPTION); }
    return DefWindowProcW(window, message, first, second);
}

LRESULT CALLBACK MainFrame::ToolbarProc(HWND window, UINT message, WPARAM first, LPARAM second,
                                      UINT_PTR subclass, DWORD_PTR reference)
{
    auto* self = reinterpret_cast<MainFrame*>(reference);
    if (message == WM_NCCALCSIZE) {
        RECT* rectangle = first ? &reinterpret_cast<NCCALCSIZE_PARAMS*>(second)->rgrc[0] : reinterpret_cast<RECT*>(second);
        rectangle->left += !self->floatingFrame_ && self->dockIndex_ < 2 ? 9 : 2;
        rectangle->top += !self->floatingFrame_ && self->dockIndex_ >= 2 ? 9 : 2;
        rectangle->right -= 2; rectangle->bottom -= 2;
        return 0;
    }
    if (message == WM_NCHITTEST) return HTCLIENT;
    if (message == WM_LBUTTONDOWN) {
        POINT point{GET_X_LPARAM(second), GET_Y_LPARAM(second)};
        if (SendMessageW(window, TB_HITTEST, 0, reinterpret_cast<LPARAM>(&point)) < 0) {
            ClientToScreen(window, &point);
            try { self->TrackToolbar(point); }
            catch (...) { self->Fail(ERROR_UNHANDLED_EXCEPTION); }
            return 0;
        }
    }
    if (message == WM_CANCELMODE && self->toolbarTracking_ && GetCapture() == window) ReleaseCapture();
    if (message == WM_MOUSEMOVE) {
        TRACKMOUSEEVENT tracking{sizeof(tracking), TME_LEAVE, window, 0};
        TrackMouseEvent(&tracking);
    }
    if (message == WM_MOUSELEAVE && self->toolbarHelpActive_) {
        self->toolbarHelpActive_ = false;
        self->SetStatus(FrameStatusPart::general, L"Ready");
    }
    if (message == WM_LBUTTONDBLCLK) {
        POINT point{GET_X_LPARAM(second), GET_Y_LPARAM(second)};
        if (SendMessageW(window, TB_HITTEST, 0, reinterpret_cast<LPARAM>(&point)) < 0) {
            self->ToggleToolbarFloating(); return 0;
        }
    }
    if (message == WM_NCPAINT) {
        HDC dc = GetWindowDC(window);
        if (dc) { self->PaintToolbarBorder(window, dc); ReleaseDC(window, dc); }
        return 0;
    }
    if (message == WM_PRINT && (second & PRF_NONCLIENT)) {
        const int saved = SaveDC(reinterpret_cast<HDC>(first));
        self->PaintToolbarBorder(window, reinterpret_cast<HDC>(first));
        RestoreDC(reinterpret_cast<HDC>(first), saved);
    }
    if (message == WM_GETDLGCODE) return DLGC_WANTARROWS | DLGC_WANTCHARS;
    if (message == WM_NOTIFY) return SendMessageW(self->window_, message, first, second);
    if (message == WM_THEMECHANGED) {
        if (self->rebarTheme_) CloseThemeData(self->rebarTheme_);
        self->rebarTheme_ = OpenThemeData(window, L"Rebar");
    }
    if (message == WM_NCDESTROY) RemoveWindowSubclass(window, ToolbarProc, subclass);
    return DefSubclassProc(window, message, first, second);
}

LRESULT CALLBACK MainFrame::ViewProc(HWND window, UINT message, WPARAM first, LPARAM second,
                                   UINT_PTR subclass, DWORD_PTR reference)
{
    auto* self = reinterpret_cast<MainFrame*>(reference);
    if (message == self->findMessage_ && window == self->log_) return self->Handle(message, first, second);
    if (message == WM_SETFOCUS || message == WM_MOUSEACTIVATE) {
        self->activeView_ = window; self->RequestIdle();
    }
    if (message == WM_DROPFILES && window == self->log_) {
        const HDROP drop = reinterpret_cast<HDROP>(first);
        struct DropLifetime {
            HDROP handle;
            ~DropLifetime() { DragFinish(handle); }
        } lifetime{drop};
        // CJPEGsnoopView opens only the first MAX_PATH-buffer filename and
        // releases the HDROP after the direct document handler returns.
        wchar_t path[MAX_PATH]{};
        if (DragQueryFileW(drop, 0xffffffffu, nullptr, 0) &&
            DragQueryFileW(drop, 0, path, MAX_PATH)) {
            try {
                if (self->host_.droppedPath) self->host_.droppedPath(path);
                else if (self->host_.openPath) self->host_.openPath(path);
            } catch (...) { self->Fail(ERROR_UNHANDLED_EXCEPTION); }
        }
        return 0;
    }
    if (message == WM_NCDESTROY) RemoveWindowSubclass(window, ViewProc, subclass);
    return DefSubclassProc(window, message, first, second);
}

} // namespace jpegsnoop::ui
