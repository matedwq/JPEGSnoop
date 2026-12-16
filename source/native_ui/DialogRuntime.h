// Internal Win32 modal runtime. No framework object or application singleton.
#pragma once
#include "Dialogs.h"
#include <string_view>

namespace jpeg_ui::detail {

// Explicit, current-thread placement policy for system dialogs owned by the
// supplied window. Also used by the native frame's Find and message dialogs.
class SystemDialogPlacement final {
public:
    explicit SystemDialogPlacement(const DialogContext& context) noexcept;
    ~SystemDialogPlacement();
    SystemDialogPlacement(const SystemDialogPlacement&) = delete;
    SystemDialogPlacement& operator=(const SystemDialogPlacement&) = delete;
    DWORD error() const noexcept { return error_; }
    static void preserve_placement(HWND window) noexcept;
private:
    HWND owner_ = nullptr;
    SystemDialogPlacement* previous_ = nullptr;
    HHOOK hook_ = nullptr;
    DWORD error_ = ERROR_SUCCESS;
    static thread_local SystemDialogPlacement* current_;
    static constexpr wchar_t pending_property[] = L"JPEGsnoop.NativeUI.PendingDialogPlacement";
    static LRESULT CALLBACK procedure(int, WPARAM, LPARAM) noexcept;
};

class Session {
public:
    explicit Session(const DialogContext& context) noexcept : context_(context) {}
    virtual ~Session() = default;
    Session(const Session&) = delete;
    Session& operator=(const Session&) = delete;
    ModalResult run(WORD resource_id) noexcept;
protected:
    const DialogContext& context_;
    HWND window_ = nullptr;
    virtual bool initialize() = 0;
    virtual bool accept() { return true; }
    virtual bool command(WORD, WORD, HWND) { return false; }
    virtual bool dispatch(UINT, WPARAM, LPARAM, INT_PTR&) { return false; }
    void message(const wchar_t* text) const;
private:
    DWORD error_ = ERROR_SUCCESS;
    static INT_PTR CALLBACK procedure(HWND, UINT, WPARAM, LPARAM) noexcept;
};

HWND control(HWND dialog, int id);
void set_text(HWND dialog, int id, const std::wstring& value);
std::wstring get_text(HWND dialog, int id);
void set_check(HWND dialog, int id, bool value);
bool get_check(HWND dialog, int id);
void set_unsigned(HWND dialog, int id, std::uint32_t value);
// Failure shows the original unsigned-integer prompt and restores edit focus
// and whole-text selection. No output assignment occurs on a parse failure.
bool get_unsigned(HWND dialog, int id, std::uint32_t& value, const wchar_t* caption);

} // namespace jpeg_ui::detail
