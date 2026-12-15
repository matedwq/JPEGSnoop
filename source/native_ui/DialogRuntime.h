// Internal Win32 modal runtime. No framework object or application singleton.
#pragma once
#include "Dialogs.h"
#include <string_view>

namespace jpeg_ui::detail {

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
