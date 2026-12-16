// Shared support for the second dialog-cohort host. Actual dialog bodies and
// the first-cohort test files are not rewritten or replaced by this helper.
#pragma once
#include <windows.h>
#include <commctrl.h>
#include <objbase.h>
#include <ole2.h>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <string_view>
#include "P41UiCapture.h"

namespace p41_probe {

inline void require(bool condition, const char* explanation)
{
    if (!condition) throw std::runtime_error(explanation);
}

inline std::string quoted(std::wstring_view value)
{
    std::string utf8;
    if (!value.empty()) {
        const auto size = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(),
                                              static_cast<int>(value.size()), nullptr, 0, nullptr, nullptr);
        require(size > 0, "UTF-8 size");
        utf8.resize(static_cast<std::size_t>(size));
        require(WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(), static_cast<int>(value.size()),
                                   utf8.data(), size, nullptr, nullptr) == size, "UTF-8 encoding");
    }
    std::string result = "\"";
    constexpr char hex[] = "0123456789abcdef";
    for (const auto raw : utf8) {
        const auto ch = static_cast<unsigned char>(raw);
        if (ch == '"' || ch == '\\') {
            result.push_back('\\');
            result.push_back(static_cast<char>(ch));
        } else if (ch < 32) {
            result += "\\u00";
            result.push_back(hex[ch >> 4]);
            result.push_back(hex[ch & 15]);
        } else result.push_back(static_cast<char>(ch));
    }
    return result + '"';
}

struct Json {
    std::string data = "{";
    bool first = true;
    void key(const char* name) {
        if (!first) data += ',';
        first = false;
        data += '"'; data += name; data += "\":";
    }
    void integer(const char* name, std::int64_t value) { key(name); data += std::to_string(value); }
    void boolean(const char* name, bool value) { key(name); data += value ? "true" : "false"; }
    void string(const char* name, std::wstring_view value) { key(name); data += quoted(value); }
    void object(const char* name, const Json& value) { key(name); data += value.data + '}'; }
    template<class Range> void numbers(const char* name, const Range& values) {
        key(name); data += '[';
        bool beginning = true;
        for (const auto value : values) {
            if (!beginning) data += ',';
            beginning = false;
            data += std::to_string(value);
        }
        data += ']';
    }
    std::string finish() const { return data + "}\n"; }
};

inline void write_result(const wchar_t* filename, const Json& output)
{
    const auto data = output.finish();
    const auto file = CreateFileW(filename, GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    require(file != INVALID_HANDLE_VALUE, "create result file");
    DWORD written = 0;
    const bool complete = WriteFile(file, data.data(), static_cast<DWORD>(data.size()), &written, nullptr) != FALSE;
    const auto closed = CloseHandle(file);
    require(complete && written == data.size() && closed, "write result file");
}

class Resources {
public:
    explicit Resources(const wchar_t* path)
        : handle_(LoadLibraryExW(path, nullptr, LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE))
    {
        require(handle_ != nullptr, "resource data module");
    }
    ~Resources() { if (handle_) FreeLibrary(handle_); }
    Resources(const Resources&) = delete;
    Resources& operator=(const Resources&) = delete;
    HINSTANCE get() const noexcept { return handle_; }
private:
    HMODULE handle_;
};

class Apartment {
public:
    // Match both the complete original AfxOleInit startup and native Application.
    Apartment() : result_(OleInitialize(nullptr)) {
        require(SUCCEEDED(result_), "UI COM apartment");
    }
    ~Apartment() { OleUninitialize(); }
    Apartment(const Apartment&) = delete;
    Apartment& operator=(const Apartment&) = delete;
private:
    HRESULT result_;
};

class Owner {
public:
    Owner(HINSTANCE instance, const std::filesystem::path& capture_directory)
        : instance_(instance), capture_directory_(capture_directory) {
        WNDCLASSEXW cls{};
        cls.cbSize = sizeof(cls);
        cls.lpfnWndProc = procedure;
        cls.hInstance = instance;
        cls.hCursor = LoadCursorW(nullptr, IDC_ARROW);
        cls.hbrBackground = reinterpret_cast<HBRUSH>(static_cast<INT_PTR>(COLOR_BTNFACE + 1));
        cls.lpszClassName = class_name;
        require(RegisterClassExW(&cls) != 0, "owner class");
        window_ = CreateWindowExW(WS_EX_APPWINDOW, class_name, L"P41 original resource owner", WS_OVERLAPPEDWINDOW,
                                 80, 40, 900, 650, nullptr, nullptr, instance, &capture_directory_);
        if (!window_) {
            UnregisterClassW(class_name, instance);
            throw std::runtime_error("owner window");
        }
        ShowWindow(window_, SW_SHOWNORMAL);
        UpdateWindow(window_);
        SetForegroundWindow(window_);
    }
    ~Owner() { if (window_) DestroyWindow(window_); UnregisterClassW(class_name, instance_); }
    Owner(const Owner&) = delete;
    Owner& operator=(const Owner&) = delete;
    HWND get() const noexcept { return window_; }
private:
    static LRESULT CALLBACK procedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
        if (message == WM_NCCREATE) {
            const auto* creation = reinterpret_cast<const CREATESTRUCTW*>(lparam);
            SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(creation->lpCreateParams));
        }
        if (message == jpeg_ui_capture::request_message) {
            const auto* directory = reinterpret_cast<const std::filesystem::path*>(GetWindowLongPtrW(window, GWLP_USERDATA));
            return directory ? jpeg_ui_capture::Request(reinterpret_cast<HWND>(wparam), *directory, lparam) : 0;
        }
        // Same test-only UI-thread completion barrier as the first cohort.
        // It completes queued GDI drawing without changing dialog state.
        if (message == WM_APP + 0x541) {
            if (wparam != GetCurrentThreadId() || lparam != 0) return 0;
            return GdiFlush() ? 1 : 0;
        }
        if (message == WM_NCDESTROY) SetWindowLongPtrW(window, GWLP_USERDATA, 0);
        return DefWindowProcW(window, message, wparam, lparam);
    }
    static constexpr wchar_t class_name[] = L"P41OriginalResourceOwner";
    HINSTANCE instance_;
    HWND window_ = nullptr;
    std::filesystem::path capture_directory_;
};

} // namespace p41_probe
