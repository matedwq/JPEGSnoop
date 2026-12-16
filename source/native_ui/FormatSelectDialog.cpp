// Native implementation of the original FormatSelectDlg contract.
// JPEGsnoop, GPL-2.0-or-later.
#include "FormatSelectDialog.h"
#include "DialogRuntime.h"
#include "../resource.h"
#include <commctrl.h>
#include <uxtheme.h>
#include <vssym32.h>
#include <algorithm>
#include <array>
#include <climits>
#include <cwctype>
#include <iterator>
#include <new>
#include <string_view>
#include <system_error>

namespace jpeg_ui {
namespace {

struct Format { const wchar_t* code; const wchar_t* label; unsigned group; const wchar_t* alias; };
constexpr Format formats[] = {
    {L"JPG", L"JPG / JPEG", 0, L"JPEG"}, {L"PNG", L"PNG", 0, nullptr},
    {L"APNG", L"APNG", 0, nullptr}, {L"BMP", L"BMP", 0, nullptr},
    {L"HEIC", L"HEIC", 0, nullptr}, {L"HEIF", L"HEIF", 0, nullptr},
    {L"AVIF", L"AVIF", 0, nullptr}, {L"WEBP", L"WebP", 0, nullptr},
    {L"TIFF", L"TIFF / BigTIFF", 0, L"TIF"}, {L"GIF", L"GIF", 0, nullptr},
    {L"JP2", L"JPEG 2000 (JP2)", 0, nullptr}, {L"J2K", L"JPEG 2000 (J2K)", 0, nullptr},
    {L"JXL", L"JPEG XL", 0, nullptr}, {L"PSD", L"Photoshop PSD", 0, nullptr},
    {L"PSB", L"Photoshop PSB", 0, nullptr},
    {L"NEF", L"NEF", 1, nullptr}, {L"DNG", L"DNG", 1, nullptr},
    {L"CR2", L"CR2", 1, nullptr}, {L"CR3", L"CR3", 1, nullptr},
    {L"ARW", L"ARW", 1, nullptr}, {L"RAF", L"RAF", 1, nullptr},
    {L"ORF", L"ORF", 1, nullptr}, {L"RW2", L"RW2", 1, nullptr},
    {L"PEF", L"PEF", 1, nullptr}, {L"SRW", L"SRW", 1, nullptr},
    {L"H264", L"H.264 / AVC (x264)", 2, L"X264"},
    {L"H265", L"H.265 / HEVC (x265)", 2, L"X265"},
    {L"AV1", L"AV1 (av01)", 2, L"AV01"},
    {L"VP9", L"VP9 (vp09 / VP90)", 2, L"VP90"},
    {L"VP8", L"VP8", 2, nullptr}, {L"MPEG2", L"MPEG-1 / MPEG-2", 2, nullptr},
    {L"MPEG4", L"MPEG-4 Visual", 2, nullptr}, {L"VC1", L"VC-1 / WMV9", 2, nullptr},
    {L"MJPEG", L"Motion JPEG", 2, nullptr},
    {L"OTHER_VIDEO", L"Other / unknown video codecs", 2, nullptr}
};
constexpr std::array<int, 3> list_ids{IDC_LIST_FORMATS, IDC_LIST_RAW_FORMATS, IDC_LIST_VIDEO_FORMATS};
constexpr WORD checklist_bitmap = 30996; // Existing 33x11 RT_BITMAP, three check states.
constexpr WORD check_changed = 40;       // Original CLBN_CHKCHANGE notification.

[[noreturn]] void fail(DWORD fallback)
{
    const DWORD error = GetLastError();
    throw std::system_error(static_cast<int>(error ? error : fallback), std::system_category());
}

struct Bitmap final {
    HBITMAP value = nullptr;
    ~Bitmap() { if (value) DeleteObject(value); }
};

class Theme final {
public:
    explicit Theme(HWND window) noexcept : value_(IsAppThemed() ? OpenThemeData(window, L"Button") : nullptr) {}
    ~Theme() { if (value_) CloseThemeData(value_); }
    HTHEME get() const noexcept { return value_; }
private:
    HTHEME value_;
};

class CheckList final {
public:
    ~CheckList() {
        if (window_) RemoveWindowSubclass(window_, procedure, subclass_id);
    }
    void attach(HWND window, HBITMAP bitmap, DWORD& callback_error) {
        window_ = window;
        bitmap_ = bitmap;
        callback_error_ = &callback_error;
        if (!SetWindowSubclass(window_, procedure, subclass_id, reinterpret_cast<DWORD_PTR>(this)))
            fail(ERROR_NOT_ENOUGH_MEMORY);
        measure();
        if (SendMessageW(window_, LB_SETITEMHEIGHT, 0, minimum_height_) == LB_ERR) fail(ERROR_INVALID_DATA);
    }
    void add(const wchar_t* label, std::uintptr_t data, bool checked) {
        const auto row = SendMessageW(window_, LB_ADDSTRING, 0, reinterpret_cast<LPARAM>(label));
        if (row < 0 || row != count_ || static_cast<std::size_t>(row) >= checks_.size()) fail(ERROR_INVALID_DATA);
        ++count_;
        if (SendMessageW(window_, LB_SETITEMDATA, static_cast<WPARAM>(row), static_cast<LPARAM>(data)) == LB_ERR)
            fail(ERROR_INVALID_DATA);
        set_check(static_cast<int>(row), checked ? BST_CHECKED : BST_UNCHECKED);
    }
    HWND window() const noexcept { return window_; }
    int count() const noexcept { return count_; }
    int check(int row) const noexcept {
        return row >= 0 && row < count_ ? checks_[static_cast<std::size_t>(row)] : BST_UNCHECKED;
    }
    void set_check(int row, int value) {
        if (row < 0 || row >= count_) return;
        checks_[static_cast<std::size_t>(row)] = value;
        RECT rectangle{};
        if (SendMessageW(window_, LB_GETITEMRECT, static_cast<WPARAM>(row), reinterpret_cast<LPARAM>(&rectangle)) == LB_ERR)
            fail(ERROR_INVALID_DATA);
        rectangle.right = rectangle.left + check_size_.cx + 2;
        if (!InvalidateRect(window_, &rectangle, FALSE)) fail(ERROR_INVALID_WINDOW_HANDLE);
        NotifyWinEvent(EVENT_OBJECT_STATECHANGE, window_, OBJID_CLIENT, row + 1);
    }
    void draw(const DRAWITEMSTRUCT& item) {
        if (item.hwndItem != window_) fail(ERROR_INVALID_WINDOW_HANDLE);
        RECT text = item.rcItem;
        const bool valid = item.itemID != UINT_MAX && item.itemID < static_cast<UINT>(count_);
        const bool enabled = IsWindowEnabled(window_) != FALSE;
        const bool selected = enabled && (item.itemState & ODS_SELECTED) != 0;
        const COLORREF background = GetSysColor(selected ? COLOR_HIGHLIGHT : COLOR_WINDOW);
        const COLORREF old_background = SetBkColor(item.hDC, background);
        if (old_background == CLR_INVALID) fail(ERROR_INVALID_HANDLE);
        if (valid && item.itemAction) {
            const int height = static_cast<int>(SendMessageW(window_, LB_GETITEMHEIGHT, item.itemID, 0));
            if (height == LB_ERR) fail(ERROR_INVALID_DATA);
            const int value = check(static_cast<int>(item.itemID));
            bool themed = false;
            Theme theme(window_);
            if (theme.get()) {
                // The old checklist uses the normal checkbox state even for
                // a disabled/selected list row. Only its text is gray/selected.
                const int state = value == BST_CHECKED ? CBS_CHECKEDNORMAL :
                                  value == BST_INDETERMINATE ? CBS_MIXEDNORMAL : CBS_UNCHECKEDNORMAL;
                SIZE size{};
                if (SUCCEEDED(GetThemePartSize(theme.get(), item.hDC, BP_CHECKBOX, state, nullptr, TS_TRUE, &size))) {
                    const LONG top = text.top + 1 + std::max(0, (height - static_cast<int>(size.cy)) / 2);
                    const RECT box{text.left + 1, top, text.left + 1 + size.cx, top + size.cy};
                    if (SUCCEEDED(DrawThemeBackground(theme.get(), item.hDC, BP_CHECKBOX, state, &box, nullptr))) {
                        text.left += size.cx + 3;
                        themed = true;
                    }
                }
            }
            if (!themed) {
                const LONG top = text.top + 1 + std::max(0, (height - static_cast<int>(check_size_.cy)) / 2);
                RECT strip = text;
                strip.right = strip.left + check_size_.cx + 2;
                if (!FillRect(item.hDC, &strip, GetSysColorBrush(selected ? COLOR_HIGHLIGHT : COLOR_WINDOW)))
                    fail(ERROR_INVALID_HANDLE);
                const HDC source = CreateCompatibleDC(item.hDC);
                if (!source) fail(ERROR_NOT_ENOUGH_MEMORY);
                const auto old_bitmap = SelectObject(source, bitmap_);
                if (!old_bitmap || old_bitmap == HGDI_ERROR) {
                    DeleteDC(source);
                    fail(ERROR_INVALID_HANDLE);
                }
                const DWORD source_layout = SetLayout(source, 0);
                const DWORD layout = GetLayout(item.hDC);
                SetLayout(item.hDC, layout | LAYOUT_BITMAPORIENTATIONPRESERVED);
                const bool painted = BitBlt(item.hDC, text.left + 1, top, check_size_.cx, check_size_.cy,
                    source, value * check_size_.cx, 0, SRCCOPY) != FALSE;
                SetLayout(item.hDC, layout);
                SetLayout(source, source_layout);
                SelectObject(source, old_bitmap);
                DeleteDC(source);
                if (!painted) fail(ERROR_INVALID_HANDLE);
                text.left += check_size_.cx + 3;
            }
        }
        SetBkColor(item.hDC, old_background);
        if (valid && (item.itemAction & (ODA_DRAWENTIRE | ODA_SELECT))) {
            const auto length = SendMessageW(window_, LB_GETTEXTLEN, item.itemID, 0);
            if (length == LB_ERR || length < 0 || length > INT_MAX - 1) fail(ERROR_INVALID_DATA);
            std::wstring label(static_cast<std::size_t>(length) + 1, L'\0');
            if (SendMessageW(window_, LB_GETTEXT, item.itemID, reinterpret_cast<LPARAM>(label.data())) == LB_ERR)
                fail(ERROR_INVALID_DATA);
            const int height = static_cast<int>(SendMessageW(window_, LB_GETITEMHEIGHT, item.itemID, 0));
            const auto old_text = SetTextColor(item.hDC, enabled
                ? GetSysColor(selected ? COLOR_HIGHLIGHTTEXT : COLOR_WINDOWTEXT) : RGB(128, 128, 128));
            const auto old_color = SetBkColor(item.hDC, background);
            const bool painted = ExtTextOutW(item.hDC, text.left, text.top + std::max(0, (height - text_height_) / 2),
                ETO_OPAQUE, &text, label.data(), static_cast<UINT>(length), nullptr) != FALSE;
            SetTextColor(item.hDC, old_text);
            SetBkColor(item.hDC, old_color);
            if (!painted) fail(ERROR_INVALID_HANDLE);
        }
        if (item.itemAction & ODA_FOCUS) {
            if (!DrawFocusRect(item.hDC, &text)) fail(ERROR_INVALID_HANDLE);
        }
    }
    static CheckList* from(HWND window) noexcept {
        DWORD process = 0;
        if (!window || GetWindowThreadProcessId(window, &process) != GetCurrentThreadId() ||
            process != GetCurrentProcessId()) return nullptr;
        DWORD_PTR value = 0;
        return GetWindowSubclass(window, procedure, subclass_id, &value)
            ? reinterpret_cast<CheckList*>(value) : nullptr;
    }
private:
    HWND window_ = nullptr;
    HBITMAP bitmap_ = nullptr; // Borrowed from the enclosing modal session.
    DWORD* callback_error_ = nullptr;
    std::array<int, 15> checks_{};
    int count_ = 0, text_height_ = 0, minimum_height_ = 0;
    SIZE check_size_{};
    static constexpr UINT_PTR subclass_id = 0x4a534643;

    void measure() {
        const HDC dc = GetDC(window_);
        if (!dc) fail(ERROR_INVALID_WINDOW_HANDLE);
        const auto font = reinterpret_cast<HFONT>(SendMessageW(window_, WM_GETFONT, 0, 0));
        const auto old_font = font ? SelectObject(dc, font) : nullptr;
        TEXTMETRICW metric{};
        const bool measured = GetTextMetricsW(dc, &metric) != FALSE;
        if (!check_size_.cx && !check_size_.cy) {
            Theme theme(window_);
            if (!theme.get() || FAILED(GetThemePartSize(theme.get(), dc, BP_CHECKBOX, CBS_CHECKEDNORMAL,
                                                       nullptr, TS_TRUE, &check_size_))) {
                BITMAP bitmap{};
                if (GetObjectW(bitmap_, static_cast<int>(sizeof(bitmap)), &bitmap) == static_cast<int>(sizeof(bitmap)))
                    check_size_ = {bitmap.bmWidth / 3, bitmap.bmHeight};
            }
        }
        if (old_font && old_font != HGDI_ERROR) SelectObject(dc, old_font);
        ReleaseDC(window_, dc);
        if (!measured || check_size_.cx <= 0 || check_size_.cy <= 0) fail(ERROR_INVALID_DATA);
        text_height_ = metric.tmHeight + metric.tmExternalLeading;
        minimum_height_ = std::max(text_height_, static_cast<int>(check_size_.cy + 1));
    }
    int row_from_point(LPARAM point, bool& in_check) const noexcept {
        in_check = false;
        const int height = static_cast<int>(SendMessageW(window_, LB_GETITEMHEIGHT, 0, 0));
        const int y = static_cast<short>(HIWORD(point));
        if (height <= 0 || y >= count_ * height) return -1;
        const int row = static_cast<int>(SendMessageW(window_, LB_GETTOPINDEX, 0, 0)) + y / height;
        in_check = static_cast<short>(LOWORD(point)) < check_size_.cx + 2;
        return row;
    }
    void changed() const noexcept {
        SendMessageW(GetParent(window_), WM_COMMAND, MAKEWPARAM(GetDlgCtrlID(window_), check_changed),
                     reinterpret_cast<LPARAM>(window_));
    }
    LRESULT input(UINT message, WPARAM wparam, LPARAM lparam) {
        if (message == WM_SETFONT) {
            const auto result = DefSubclassProc(window_, message, wparam, lparam);
            measure();
            SendMessageW(window_, LB_SETITEMHEIGHT, 0, minimum_height_);
            return result;
        }
        if (message == LB_SETITEMHEIGHT) {
            measure();
            const int height = std::max(minimum_height_, static_cast<int>(LOWORD(lparam)));
            return DefSubclassProc(window_, message, wparam, MAKELPARAM(height, 0));
        }
        if (message == WM_KEYDOWN && wparam == VK_SPACE) {
            const int row = static_cast<int>(SendMessageW(window_, LB_GETCARETINDEX, 0, 0));
            if (row >= 0 && row < count_) {
                set_check(row, check(row) ? BST_UNCHECKED : BST_CHECKED);
                changed();
                return 0;
            }
        }
        if (message == WM_LBUTTONDOWN || message == WM_LBUTTONDBLCLK) {
            if (message == WM_LBUTTONDOWN) SetFocus(window_);
            bool in_check = false;
            int row = row_from_point(lparam, in_check);
            if (message == WM_LBUTTONDOWN || in_check) {
                if (message == WM_LBUTTONDBLCLK) {
                    SetFocus(window_);
                    row = row_from_point(lparam, in_check);
                }
                if (row < 0 || row >= count_) return 0;
                if (in_check) {
                    set_check(row, check(row) ? BST_UNCHECKED : BST_CHECKED);
                    const auto result = DefSubclassProc(window_, message, wparam, lparam);
                    changed();
                    return result;
                }
            }
        }
        return DefSubclassProc(window_, message, wparam, lparam);
    }
    static LRESULT CALLBACK procedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam,
                                      UINT_PTR, DWORD_PTR data) noexcept {
        auto& list = *reinterpret_cast<CheckList*>(data);
        if (message == WM_NCDESTROY) {
            RemoveWindowSubclass(window, procedure, subclass_id);
            list.window_ = nullptr;
            return DefSubclassProc(window, message, wparam, lparam);
        }
        try { return list.input(message, wparam, lparam); }
        catch (const std::bad_alloc&) { *list.callback_error_ = ERROR_NOT_ENOUGH_MEMORY; }
        catch (const std::system_error& error) { *list.callback_error_ = static_cast<DWORD>(error.code().value()); }
        catch (...) { *list.callback_error_ = ERROR_UNHANDLED_EXCEPTION; }
        EndDialog(GetParent(window), -1);
        return 0;
    }
};

class FormatSession final : public detail::Session {
public:
    FormatSession(const DialogContext& context, FormatSelectModel& model) noexcept : Session(context), model_(model) {}
    DWORD callback_error() const noexcept { return callback_error_; }
private:
    FormatSelectModel& model_;
    DWORD callback_error_ = ERROR_SUCCESS;
    Bitmap bitmap_;
    std::array<CheckList, 3> lists_;

    bool initialize() override {
        bitmap_.value = LoadBitmapW(context_.resources, MAKEINTRESOURCEW(checklist_bitmap));
        if (!bitmap_.value) fail(ERROR_RESOURCE_DATA_NOT_FOUND);
        for (std::size_t group = 0; group < lists_.size(); ++group)
            lists_[group].attach(detail::control(window_, list_ids[group]), bitmap_.value, callback_error_);
        const bool all = model_.selection == L"*";
        std::wstring selected = L"," + model_.selection + L",";
        std::transform(selected.begin(), selected.end(), selected.begin(), [](wchar_t c) {
            return static_cast<wchar_t>(std::towupper(c));
        });
        const auto has = [&](const wchar_t* code) {
            return code && selected.find(L"," + std::wstring(code) + L",") != std::wstring::npos;
        };
        for (std::size_t index = 0; index < std::size(formats); ++index) {
            const auto& format = formats[index];
            lists_[format.group].add(format.label, index,
                all || has(format.code) || has(format.alias) || (format.group == 2 && has(L"VIDEO")));
        }
        detail::set_check(window_, IDC_FORMAT_ALL, all);
        enable_groups();
        return true;
    }
    void enable_groups() {
        const BOOL enabled = SendMessageW(detail::control(window_, IDC_FORMAT_ALL), BM_GETCHECK, 0, 0) != BST_CHECKED;
        for (auto& list : lists_) EnableWindow(list.window(), enabled);
        for (int id = IDC_GROUP_MAIN_ALL; id <= IDC_GROUP_VIDEO_NONE; ++id)
            EnableWindow(detail::control(window_, id), enabled);
        EnableWindow(detail::control(window_, IDC_FORMAT_SELECT_ALL), enabled);
        EnableWindow(detail::control(window_, IDC_FORMAT_SELECT_NONE), enabled);
    }
    bool command(WORD id, WORD notification, HWND) override {
        if (id == IDC_FORMAT_ALL && notification == BN_CLICKED) { enable_groups(); return true; }
        if ((id == IDC_FORMAT_SELECT_ALL || id == IDC_FORMAT_SELECT_NONE) && notification == BN_CLICKED) {
            for (auto& list : lists_) for (int row = 0; row < list.count(); ++row)
                list.set_check(row, id == IDC_FORMAT_SELECT_ALL ? BST_CHECKED : BST_UNCHECKED);
            return true;
        }
        if (id >= IDC_GROUP_MAIN_ALL && id <= IDC_GROUP_VIDEO_NONE && notification == 0) {
            auto& list = lists_[(id - IDC_GROUP_MAIN_ALL) / 2];
            for (int row = 0; row < list.count(); ++row)
                list.set_check(row, (id - IDC_GROUP_MAIN_ALL) % 2 == 0 ? BST_CHECKED : BST_UNCHECKED);
            return true;
        }
        return false;
    }
    bool dispatch(UINT message, WPARAM, LPARAM lparam, INT_PTR& result) override {
        if (message != WM_DRAWITEM || !lparam) return false;
        const auto& item = *reinterpret_cast<const DRAWITEMSTRUCT*>(lparam);
        if (item.CtlType != ODT_LISTBOX) return false;
        for (auto& list : lists_) if (list.window() && item.hwndItem == list.window()) {
            list.draw(item);
            result = TRUE;
            return true;
        }
        return false;
    }
    bool accept() override {
        if (SendMessageW(detail::control(window_, IDC_FORMAT_ALL), BM_GETCHECK, 0, 0) == BST_CHECKED) {
            model_.selection = L"*";
            return true;
        }
        std::wstring selection;
        for (auto& list : lists_) for (int row = 0; row < list.count(); ++row) if (list.check(row)) {
            const auto index = static_cast<unsigned>(SendMessageW(list.window(), LB_GETITEMDATA, static_cast<WPARAM>(row), 0));
            if (index >= std::size(formats)) continue;
            if (!selection.empty()) selection += L",";
            selection += formats[index].code;
        }
        if (selection.empty()) {
            message(L"Select at least one format or choose All formats.");
            return false;
        }
        model_.selection = std::move(selection);
        return true;
    }
};

} // namespace

ModalResult show_format_select(const DialogContext& context, FormatSelectModel& model) noexcept
{
    FormatSession session(context, model);
    auto result = session.run(IDD_FORMATSELECTDLG);
    if (session.callback_error()) result = {-1, session.callback_error()};
    return result;
}

bool get_format_row(HWND list, int row, int& checked, std::uintptr_t& data) noexcept
{
    const auto* state = CheckList::from(list);
    if (!state || row < 0 || row >= state->count()) return false;
    const auto stored = SendMessageW(list, LB_GETITEMDATA, static_cast<WPARAM>(row), 0);
    if (stored == LB_ERR) return false;
    checked = state->check(row);
    data = static_cast<std::uintptr_t>(stored);
    return true;
}

UINT format_check_style(HWND list) noexcept
{
    return CheckList::from(list) ? 0U : UINT_MAX;
}

} // namespace jpeg_ui
