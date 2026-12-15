// JPEGsnoop native Shell/Links service trial, independent of MFC/ATL.
// SPDX-License-Identifier: GPL-2.0-or-later
// P2.3b only: the production project does not include this header.
// Keep the two existing old-style folder-dialog contracts distinct.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <objbase.h>
#include <shellapi.h>
#include <shlobj.h>
#include <algorithm>
#include <string>
#include <string_view>

namespace jpeg_shell {

// Per-call injection is for offline contract tests; there is no mutable global
// hook. A backend must retain the native API buffer sizes and synchronous browse
// lifetime. free must not throw; send must not throw across the shell callback.
struct Backend {
    void* context = nullptr;
    PIDLIST_ABSOLUTE (*browse)(void*, BROWSEINFOW*) = nullptr;
    BOOL (*path)(void*, PCIDLIST_ABSOLUTE, wchar_t*) = nullptr;
    void (*free)(void*, void*) noexcept = nullptr;
    LRESULT (*send)(void*, HWND, UINT, WPARAM, LPARAM) noexcept = nullptr;
    HINSTANCE (*execute)(void*, HWND, LPCWSTR, LPCWSTR, LPCWSTR, LPCWSTR, int) = nullptr;
};

namespace detail {
inline PIDLIST_ABSOLUTE system_browse(void*, BROWSEINFOW* info) {
    return ::SHBrowseForFolderW(info);
}
inline BOOL system_path(void*, PCIDLIST_ABSOLUTE pidl, wchar_t* path) {
    return ::SHGetPathFromIDListW(pidl, path);
}
inline void system_free(void*, void* pidl) noexcept {
    ::CoTaskMemFree(pidl);
}
inline LRESULT system_send(void*, HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam) noexcept {
    return ::SendMessageW(hwnd, message, wparam, lparam);
}
inline HINSTANCE system_execute(void*, HWND owner, LPCWSTR verb, LPCWSTR target,
                                LPCWSTR parameters, LPCWSTR directory, int show) {
    return ::ShellExecuteW(owner, verb, target, parameters, directory, show);
}
inline bool contains_nul(std::wstring_view text) noexcept {
    return text.find(L'\0') != std::wstring_view::npos;
}
class Pidl final {
    PIDLIST_ABSOLUTE value_;
    void* context_;
    void (*free_)(void*, void*) noexcept;
public:
    Pidl(PIDLIST_ABSOLUTE value, const Backend& api) noexcept
        : value_(value), context_(api.context), free_(api.free) {}
    ~Pidl() noexcept { if (value_) free_(context_, value_); }
    Pidl(const Pidl&) = delete;
    Pidl& operator=(const Pidl&) = delete;
    PIDLIST_ABSOLUTE get() const noexcept { return value_; }
};
struct BrowseContext {
    Backend api;
    std::wstring initial;
};
inline int CALLBACK browse_callback(HWND hwnd, UINT message, LPARAM, LPARAM data) noexcept {
    if (!data) return 0;
    const auto& context = *reinterpret_cast<const BrowseContext*>(data);
    if (message == BFFM_INITIALIZED) {
        if (!context.initial.empty()) {
            context.api.send(context.api.context, hwnd, BFFM_SETSELECTIONW, TRUE,
                             reinterpret_cast<LPARAM>(context.initial.c_str()));
        }
    } else if (message == BFFM_VALIDATEFAILEDW) {
        // Matches the old Batch wrapper; keep the dialog open on invalid input.
        return TRUE;
    }
    return 0;
}
} // namespace detail

inline const Backend& system_backend() noexcept {
    static const Backend api{nullptr, detail::system_browse, detail::system_path,
        detail::system_free, detail::system_send, detail::system_execute};
    return api;
}

enum class FolderStatus { selected, cancelled, path_failure, invalid_argument };

namespace detail {
inline FolderStatus browse(bool batch, HWND owner, std::wstring_view title,
                           std::wstring_view initial, std::wstring& output,
                           const Backend& backend) {
    if (contains_nul(title) || contains_nul(initial) || !backend.browse ||
        !backend.path || !backend.free || (batch && !backend.send)) {
        return FolderStatus::invalid_argument;
    }
    // Own all strings for the complete synchronous dialog call. In particular,
    // initial/title may refer to output, which must not change on cancellation.
    const std::wstring caption(title);
    const BrowseContext context{backend, std::wstring(initial)};
    wchar_t display[MAX_PATH]{};
    BROWSEINFOW info{};
    info.hwndOwner = batch ? nullptr : owner;
    info.pszDisplayName = display;
    info.lpszTitle = caption.c_str();
    info.ulFlags = batch ? 0u : BIF_RETURNONLYFSDIRS;
    if (batch) {
        info.lpfn = browse_callback;
        info.lParam = reinterpret_cast<LPARAM>(&context);
    }
    Pidl selected(context.api.browse(context.api.context, &info), context.api);
    // SHBrowseForFolderW does not distinguish cancellation from a dialog that
    // could not be shown. Neither case is a selected filesystem path.
    if (!selected.get()) return FolderStatus::cancelled;
    // Preserve MAX_PATH decoding for this stage; long-path support is deferred.
    // A display name is never used as a fallback filesystem path.
    wchar_t path[MAX_PATH]{};
    if (!context.api.path(context.api.context, selected.get(), path)) {
        return FolderStatus::path_failure;
    }
    const auto end = std::find(path, path + MAX_PATH, L'\0');
    if (end == path || end == path + MAX_PATH) return FolderStatus::path_failure;
    std::wstring result(path, end);
    output.swap(result);
    return FolderStatus::selected;
}
} // namespace detail

// The caller initializes STA COM/OLE on its UI thread before native browsing.
// Neither preset adds an edit box, new dialog style, custom root or filter.
inline FolderStatus browse_batch(std::wstring_view title, std::wstring_view initial,
                                 std::wstring& output,
                                 const Backend& api = system_backend()) {
    return detail::browse(true, nullptr, title, initial, output, api);
}
inline FolderStatus browse_database(HWND owner, std::wstring_view title,
                                    std::wstring& output,
                                    const Backend& api = system_backend()) {
    return detail::browse(false, owner, title, {}, output, api);
}

struct LaunchResult {
    bool valid;
    INT_PTR code;
    bool succeeded() const noexcept { return valid && code > 32; }
};
inline LaunchResult open_link(std::wstring_view target,
                              const Backend& api = system_backend()) {
    if (!api.execute || detail::contains_nul(target)) return {false, 0};
    // Match the legacy launch request literally, including an empty target:
    // no URL encoding, shell command construction, scheme policy or arguments.
    const std::wstring terminated(target);
    const auto value = api.execute(api.context, nullptr, L"open", terminated.c_str(),
                                   nullptr, nullptr, SW_SHOWNORMAL);
    return {true, reinterpret_cast<INT_PTR>(value)};
}

} // namespace jpeg_shell
