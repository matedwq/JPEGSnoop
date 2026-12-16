// JPEGsnoop native modal runtime, GPL-2.0-or-later.
#include "DialogRuntime.h"
#include <algorithm>
#include <cwchar>
#include <new>
#include <system_error>

namespace jpeg_ui::detail {
namespace {

[[noreturn]] void fail(DWORD fallback)
{
    const auto error = GetLastError();
    throw std::system_error(static_cast<int>(error ? error : fallback), std::system_category());
}

void center_dialog(HWND dialog, HWND owner)
{
    RECT window{};
    if (!GetWindowRect(dialog, &window)) fail(ERROR_INVALID_WINDOW_HANDLE);
    const auto monitor = MonitorFromWindow(owner ? owner : dialog, MONITOR_DEFAULTTONEAREST);
    MONITORINFO info{sizeof(info), {}, {}, 0};
    if (!GetMonitorInfoW(monitor, &info)) fail(ERROR_INVALID_MONITOR_HANDLE);
    RECT anchor = info.rcWork;
    if (owner && !IsIconic(owner) && !GetWindowRect(owner, &anchor)) fail(ERROR_INVALID_WINDOW_HANDLE);
    const LONG width = window.right - window.left;
    const LONG height = window.bottom - window.top;
    // Match the original center-point calculation: divide the anchor center
    // and dialog extent separately. Combining the divisions moves an odd-
    // width dialog one pixel left (observed on both native architectures).
    const auto center_x = (static_cast<std::int64_t>(anchor.left) + anchor.right) / 2;
    const auto center_y = (static_cast<std::int64_t>(anchor.top) + anchor.bottom) / 2;
    LONG x = static_cast<LONG>(center_x - width / 2);
    LONG y = static_cast<LONG>(center_y - height / 2);
    x = std::max(info.rcWork.left, std::min(x, info.rcWork.right - width));
    y = std::max(info.rcWork.top, std::min(y, info.rcWork.bottom - height));
    if (!SetWindowPos(dialog, nullptr, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE))
        fail(ERROR_INVALID_WINDOW_HANDLE);
}

} // namespace

// The old application installs a per-thread dialog-centering hook. MessageBox
// and Shell dialogs do not inherit that policy from DialogBoxParam itself.
// Keep it scoped to the current modal call and thread, including the original
// ownerless Batch folder picker; never install a desktop/global hook.
SystemDialogPlacement::SystemDialogPlacement(const DialogContext& context) noexcept
    : owner_(context.owner), previous_(current_)
{
    if (!context.center_system_dialogs) return;
    hook_ = SetWindowsHookExW(WH_CBT, &procedure, nullptr, GetCurrentThreadId());
    if (!hook_) {
        const auto error = GetLastError();
        error_ = error ? error : ERROR_INVALID_HOOK_HANDLE;
        return;
    }
    current_ = this;
}

SystemDialogPlacement::~SystemDialogPlacement()
{
    if (hook_) {
        UnhookWindowsHookEx(hook_);
        current_ = previous_;
    }
}

void SystemDialogPlacement::preserve_placement(HWND window) noexcept
{
    RemovePropW(window, pending_property);
}

LRESULT CALLBACK SystemDialogPlacement::procedure(int code, WPARAM wparam, LPARAM lparam) noexcept
{
    auto* state = current_;
    if (code >= 0 && state) {
        const auto window = reinterpret_cast<HWND>(wparam);
        if (code == HCBT_CREATEWND) {
            const auto* creation = reinterpret_cast<const CBT_CREATEWNDW*>(lparam);
            const auto name = creation->lpcs->lpszClass;
            const bool dialog = IS_INTRESOURCE(name)
                ? reinterpret_cast<ULONG_PTR>(name) == 32770
                : name && std::wcscmp(name, L"#32770") == 0;
            HWND owner = creation->lpcs->hwndParent;
            while (owner && owner != state->owner_) owner = GetWindow(owner, GW_OWNER);
            if (dialog && (owner || !creation->lpcs->hwndParent) && !SetPropW(window, pending_property, state)) {
                const auto error = GetLastError();
                state->error_ = error ? error : ERROR_NOT_ENOUGH_MEMORY;
            }
        } else if (code == HCBT_ACTIVATE && GetPropW(window, pending_property) == state) {
            RemovePropW(window, pending_property);
            try { center_dialog(window, GetWindow(window, GW_OWNER)); }
            catch (const std::system_error& error) { state->error_ = static_cast<DWORD>(error.code().value()); }
            catch (...) { state->error_ = ERROR_UNHANDLED_EXCEPTION; }
        } else if (code == HCBT_DESTROYWND && GetPropW(window, pending_property) == state) {
            RemovePropW(window, pending_property);
        }
    }
    return CallNextHookEx(state ? state->hook_ : nullptr, code, wparam, lparam);
}

thread_local SystemDialogPlacement* SystemDialogPlacement::current_ = nullptr;

ModalResult Session::run(WORD resource_id) noexcept
{
    if (!context_.resources || (context_.owner && !IsWindow(context_.owner)) || !context_.application_caption)
        return {-1, ERROR_INVALID_PARAMETER};
    SystemDialogPlacement placement(context_);
    if (placement.error()) return {-1, placement.error()};
    SetLastError(ERROR_SUCCESS);
    const auto value = DialogBoxParamW(context_.resources, MAKEINTRESOURCEW(resource_id), context_.owner,
                                      &procedure, reinterpret_cast<LPARAM>(this));
    const auto last_error = GetLastError();
    if (error_) return {-1, error_};
    if (placement.error()) return {-1, placement.error()};
    return {value, value == -1 ? last_error : ERROR_SUCCESS};
}

INT_PTR CALLBACK Session::procedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam) noexcept
{
    auto* session = reinterpret_cast<Session*>(GetWindowLongPtrW(window, DWLP_USER));
    if (message == WM_INITDIALOG) {
        session = reinterpret_cast<Session*>(lparam);
        if (!session) return FALSE;
        session->window_ = window;
        SetWindowLongPtrW(window, DWLP_USER, reinterpret_cast<LONG_PTR>(session));
    }
    if (!session) return FALSE;
    try {
        INT_PTR handled = FALSE;
        if (session->dispatch(message, wparam, lparam, handled)) return handled;
        switch (message) {
        case WM_INITDIALOG: {
            center_dialog(window, session->context_.owner);
            // Initialization may activate synchronously (Overlay moves to
            // 50,50). Remove the pending automatic placement before that call.
            SystemDialogPlacement::preserve_placement(window);
            const bool focus_default = session->initialize();
            return focus_default ? TRUE : FALSE;
        }
        case WM_COMMAND:
            if (LOWORD(wparam) == IDCANCEL) {
                EndDialog(window, IDCANCEL);
                return TRUE;
            }
            if (LOWORD(wparam) == IDOK) {
                if (session->accept()) EndDialog(window, IDOK);
                return TRUE;
            }
            return session->command(LOWORD(wparam), HIWORD(wparam), reinterpret_cast<HWND>(lparam)) ? TRUE : FALSE;
        case WM_CLOSE:
            EndDialog(window, IDCANCEL);
            return TRUE;
        case WM_NCDESTROY:
            SetWindowLongPtrW(window, DWLP_USER, 0);
            session->window_ = nullptr;
            return FALSE;
        default:
            return FALSE;
        }
    } catch (const std::bad_alloc&) {
        session->error_ = ERROR_NOT_ENOUGH_MEMORY;
    } catch (const std::system_error& error) {
        session->error_ = static_cast<DWORD>(error.code().value());
    } catch (...) {
        session->error_ = ERROR_UNHANDLED_EXCEPTION;
    }
    EndDialog(window, -1);
    return TRUE;
}

void Session::message(const wchar_t* text) const
{
    // The original AfxMessageBox(..., MB_OK) adds this warning icon. Keep
    // the actual legacy appearance observed on both qualification hosts.
    MessageBoxW(window_, text, context_.application_caption, MB_OK | MB_ICONEXCLAMATION);
}

HWND control(HWND dialog, int id)
{
    const auto item = GetDlgItem(dialog, id);
    if (!item) fail(ERROR_RESOURCE_DATA_NOT_FOUND);
    return item;
}

void set_text(HWND dialog, int id, const std::wstring& value)
{
    // Original DDX/AfxSetWindowText leaves an unchanged edit untouched. A
    // redundant WM_SETTEXT would reset its selection and scroll position.
    if (get_text(dialog, id) == value) return;
    if (!SetWindowTextW(control(dialog, id), value.c_str())) fail(ERROR_INVALID_DATA);
}

std::wstring get_text(HWND dialog, int id)
{
    const auto item = control(dialog, id);
    SetLastError(ERROR_SUCCESS);
    const auto length = GetWindowTextLengthW(item);
    if (!length && GetLastError()) fail(ERROR_INVALID_DATA);
    std::wstring value(static_cast<std::size_t>(length) + 1, L'\0');
    SetLastError(ERROR_SUCCESS);
    const auto copied = GetWindowTextW(item, value.data(), length + 1);
    if (!copied && GetLastError()) fail(ERROR_INVALID_DATA);
    value.resize(static_cast<std::size_t>(copied));
    return value;
}

void set_check(HWND dialog, int id, bool value)
{
    SendMessageW(control(dialog, id), BM_SETCHECK, value ? BST_CHECKED : BST_UNCHECKED, 0);
}

bool get_check(HWND dialog, int id)
{
    return SendMessageW(control(dialog, id), BM_GETCHECK, 0, 0) != BST_UNCHECKED;
}

void set_unsigned(HWND dialog, int id, std::uint32_t value)
{
    set_text(dialog, id, std::to_wstring(value));
}

bool get_unsigned(HWND dialog, int id, std::uint32_t& value, const wchar_t* caption)
{
    // The actual legacy UINT exchange accepts a signed decimal prefix and
    // trailing text. A 64-bit unsigned overflow saturates before the result
    // narrows modulo 2^32. This contract was observed through the original
    // dialog on both architectures, including inputs longer than 31 WCHARs.
    const auto item = control(dialog, id);
    const auto text = get_text(dialog, id);
    wchar_t* end = nullptr;
    const auto parsed = std::wcstoull(text.c_str(), &end, 10);
    if (end != text.c_str()) {
        value = static_cast<std::uint32_t>(parsed);
        return true;
    }
    MessageBoxW(dialog, L"Enter a positive integer.", caption, MB_OK | MB_ICONEXCLAMATION);
    SetFocus(item);
    SendMessageW(item, EM_SETSEL, 0, -1);
    return false;
}

} // namespace jpeg_ui::detail
