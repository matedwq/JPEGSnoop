// P2.3b standalone Win32 Shell/Links qualification; no MFC or ATL.
// SPDX-License-Identifier: GPL-2.0-or-later
#include "P23NativeShell.h"
#include <array>
#include <cstdint>
#include <functional>
#include <iostream>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <vector>

namespace shell = jpeg_shell;
#define CHECK(x) do { if (!(x)) throw std::runtime_error("line " + std::to_string(__LINE__) + ": " + #x); } while (false)

namespace {
constexpr wchar_t batch_title[] = L"Select input image folder";
constexpr wchar_t database_title[] = L"Please select folder for User Database";
constexpr wchar_t unchanged[] = L"unchanged output";

HWND fake_window() noexcept {
    return reinterpret_cast<HWND>(static_cast<ULONG_PTR>(0x7340u));
}

enum class Decode { normal, false_result, empty, unterminated, exception };

struct Send {
    HWND window;
    UINT message;
    WPARAM wparam;
    std::wstring text;
};

struct Fake final {
    ITEMIDLIST_ABSOLUTE token{};
    bool cancel = false;
    Decode decode = Decode::normal;
    std::wstring decoded = L"C:\\selected folder";
    std::vector<UINT> messages;
    std::vector<int> callback_results;
    std::vector<Send> sent;
    std::function<void()> before_callback;
    unsigned browse_calls = 0, path_calls = 0, free_calls = 0, execute_calls = 0;
    BROWSEINFOW captured{};
    bool display_present = false, display_initially_empty = false;
    std::wstring caption, caption_after_callback;
    void* freed = nullptr;
    HWND launch_owner = fake_window();
    bool launch_parameters_null = false, launch_directory_null = false;
    std::wstring launch_verb, launch_target;
    int launch_show = -1;
    INT_PTR launch_code = 33;

    shell::Backend backend() noexcept {
        return {this, browse, path, release, send, execute};
    }
    static PIDLIST_ABSOLUTE browse(void* context, BROWSEINFOW* info) {
        auto& f = *static_cast<Fake*>(context);
        CHECK(info != nullptr);
        ++f.browse_calls;
        f.captured = *info;
        CHECK(info->lpszTitle != nullptr);
        f.caption = info->lpszTitle;
        f.display_present = info->pszDisplayName != nullptr;
        f.display_initially_empty = f.display_present && info->pszDisplayName[0] == L'\0';
        if (f.display_present) {
            constexpr wchar_t display[] = L"Display name is not a filesystem path";
            std::copy(std::begin(display), std::end(display), info->pszDisplayName);
        }
        if (f.before_callback) f.before_callback();
        if (!f.messages.empty()) CHECK(info->lpfn != nullptr);
        for (UINT message : f.messages) {
            f.callback_results.push_back(info->lpfn(fake_window(), message, 0, info->lParam));
        }
        f.caption_after_callback = info->lpszTitle;
        return f.cancel ? nullptr : &f.token;
    }
    static BOOL path(void* context, PCIDLIST_ABSOLUTE pidl, wchar_t* output) {
        auto& f = *static_cast<Fake*>(context);
        ++f.path_calls;
        CHECK(pidl == &f.token && output != nullptr);
        switch (f.decode) {
        case Decode::false_result:
            output[0] = L'p'; output[1] = L'\0';
            return FALSE;
        case Decode::empty:
            output[0] = L'\0';
            return TRUE;
        case Decode::unterminated:
            std::fill(output, output + MAX_PATH, L'x');
            return TRUE;
        case Decode::exception:
            throw std::runtime_error("injected path conversion failure");
        case Decode::normal:
            CHECK(f.decoded.size() < MAX_PATH);
            std::copy(f.decoded.begin(), f.decoded.end(), output);
            output[f.decoded.size()] = L'\0';
            return TRUE;
        }
        return FALSE;
    }
    static void release(void* context, void* pidl) noexcept {
        auto& f = *static_cast<Fake*>(context);
        ++f.free_calls;
        f.freed = pidl;
    }
    static LRESULT send(void* context, HWND window, UINT message, WPARAM wparam, LPARAM lparam) noexcept {
        auto& f = *static_cast<Fake*>(context);
        // Capture while the callback's borrowed string is alive. Do not throw
        // test assertions across a native callback boundary.
        f.sent.push_back({window, message, wparam,
                          lparam ? reinterpret_cast<const wchar_t*>(lparam) : L"<null>"});
        return 0;
    }
    static HINSTANCE execute(void* context, HWND owner, LPCWSTR verb, LPCWSTR target,
                             LPCWSTR parameters, LPCWSTR directory, int show) {
        auto& f = *static_cast<Fake*>(context);
        ++f.execute_calls;
        CHECK(verb != nullptr && target != nullptr);
        f.launch_owner = owner;
        f.launch_verb = verb;
        f.launch_target = target;
        f.launch_parameters_null = parameters == nullptr;
        f.launch_directory_null = directory == nullptr;
        f.launch_show = show;
        return reinterpret_cast<HINSTANCE>(f.launch_code);
    }
};

void no_calls(const Fake& f) {
    CHECK(f.browse_calls == 0 && f.path_calls == 0 && f.free_calls == 0);
    CHECK(f.execute_calls == 0 && f.sent.empty());
}

void released_once(const Fake& f) {
    CHECK(f.browse_calls == 1 && f.path_calls == 1 && f.free_calls == 1);
    CHECK(f.freed == &f.token && f.execute_calls == 0);
}

void initial_selection(const Fake& f, std::wstring_view expected) {
    CHECK(f.sent.size() == 1);
    const auto& sent = f.sent.front();
    CHECK(sent.window == fake_window() && sent.message == BFFM_SETSELECTIONW);
    CHECK(sent.wparam == static_cast<WPARAM>(TRUE) && sent.text == expected);
}

class Apartment final {
    HRESULT status_ = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
public:
    Apartment() { CHECK(SUCCEEDED(status_)); }
    ~Apartment() { if (SUCCEEDED(status_)) CoUninitialize(); }
    Apartment(const Apartment&) = delete;
    Apartment& operator=(const Apartment&) = delete;
};

class TemporaryDirectory final {
    std::wstring path_;
    bool created_ = false;
public:
    TemporaryDirectory() {
        wchar_t buffer[MAX_PATH]{};
        const DWORD size = GetTempPathW(MAX_PATH, buffer);
        CHECK(size > 0 && size < MAX_PATH);
        const std::wstring base(buffer, size);
        for (unsigned attempt = 0; attempt < 32; ++attempt) {
            path_ = base + L"P23Shell_" + std::to_wstring(GetCurrentProcessId()) + L"_" +
                std::to_wstring(GetTickCount64()) + L"_" + std::to_wstring(attempt) +
                L"_\u0422\u0435\u0441\u0442 \u6570\u636e \u00e9";
            CHECK(path_.size() < MAX_PATH);
            if (CreateDirectoryW(path_.c_str(), nullptr)) { created_ = true; return; }
            CHECK(GetLastError() == ERROR_ALREADY_EXISTS);
        }
        throw std::runtime_error("could not create isolated native PIDL fixture");
    }
    ~TemporaryDirectory() { if (created_) RemoveDirectoryW(path_.c_str()); }
    const std::wstring& path() const noexcept { return path_; }
    void remove() {
        CHECK(created_ && RemoveDirectoryW(path_.c_str()));
        created_ = false;
        CHECK(GetFileAttributesW(path_.c_str()) == INVALID_FILE_ATTRIBUTES);
        CHECK(GetLastError() == ERROR_FILE_NOT_FOUND || GetLastError() == ERROR_PATH_NOT_FOUND);
    }
    TemporaryDirectory(const TemporaryDirectory&) = delete;
    TemporaryDirectory& operator=(const TemporaryDirectory&) = delete;
};

// Supplies a real Shell PIDL to the service without showing a dialog. Actual
// decoding and release still use the production Win32 backend.
struct ActualPidl final {
    PIDLIST_ABSOLUTE value = nullptr;
    unsigned browsed = 0, decoded = 0, freed = 0;
    ~ActualPidl() { if (value) CoTaskMemFree(value); }
    shell::Backend backend() noexcept {
        auto api = shell::system_backend();
        api.context = this;
        api.browse = browse;
        api.path = path;
        api.free = release;
        return api;
    }
    static PIDLIST_ABSOLUTE browse(void* context, BROWSEINFOW*) {
        auto& f = *static_cast<ActualPidl*>(context);
        ++f.browsed;
        CHECK(f.value != nullptr);
        return f.value;
    }
    static BOOL path(void* context, PCIDLIST_ABSOLUTE pidl, wchar_t* result) {
        auto& f = *static_cast<ActualPidl*>(context);
        ++f.decoded;
        CHECK(pidl == f.value);
        const auto& native = shell::system_backend();
        return native.path(native.context, pidl, result);
    }
    static void release(void* context, void* pidl) noexcept {
        auto& f = *static_cast<ActualPidl*>(context);
        ++f.freed;
        const auto& native = shell::system_backend();
        native.free(native.context, pidl);
        f.value = nullptr;
    }
};

std::string utf16_hex(std::wstring_view text) {
    static constexpr char hex[] = "0123456789abcdef";
    std::string result;
    for (wchar_t unit : text) {
        const auto value = static_cast<unsigned>(static_cast<unsigned short>(unit));
        if (!result.empty()) result += ' ';
        result += hex[(value >> 12) & 15]; result += hex[(value >> 8) & 15];
        result += hex[(value >> 4) & 15]; result += hex[value & 15];
    }
    return result;
}

void diagnose_native_path(const char* label, const std::wstring& path) {
    std::cerr << "PIDL_DIAGNOSTIC " << label << " units=" << path.size()
              << " utf16=" << utf16_hex(path) << '\n';
    std::wstring long_path(32768, L'\0');
    SetLastError(ERROR_SUCCESS);
    const DWORD length = GetLongPathNameW(path.c_str(), long_path.data(), static_cast<DWORD>(long_path.size()));
    const DWORD long_error = GetLastError();
    const bool long_complete = length > 0 && length < long_path.size();
    std::cerr << "PIDL_DIAGNOSTIC " << label << " GetLongPathNameW_length=" << length
              << " error=" << long_error << " complete=" << long_complete
              << " utf16=" << (long_complete ? utf16_hex(std::wstring_view(long_path.data(), length)) : "") << '\n';

    SetLastError(ERROR_SUCCESS);
    HANDLE handle = CreateFileW(path.c_str(), FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
        OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    const DWORD open_error = GetLastError();
    if (handle == INVALID_HANDLE_VALUE) {
        std::cerr << "PIDL_DIAGNOSTIC " << label << " directory_open=0 error=" << open_error << '\n';
        return;
    }
    BY_HANDLE_FILE_INFORMATION identity{};
    SetLastError(ERROR_SUCCESS);
    const BOOL identified = GetFileInformationByHandle(handle, &identity);
    const DWORD identity_error = GetLastError();
    SetLastError(ERROR_SUCCESS);
    const BOOL closed = CloseHandle(handle);
    const DWORD close_error = GetLastError();
    std::cerr << "PIDL_DIAGNOSTIC " << label << " directory_open=1 open_error=" << open_error
              << " identity_ok=" << identified << " identity_error=" << identity_error
              << " volume_serial=" << identity.dwVolumeSerialNumber
              << " file_index_high=" << identity.nFileIndexHigh << " file_index_low=" << identity.nFileIndexLow
              << " attributes=" << identity.dwFileAttributes
              << " handle_closed=" << closed << " close_error=" << close_error << '\n';
}

BY_HANDLE_FILE_INFORMATION directory_identity(const char* label, const std::wstring& path) {
    SetLastError(ERROR_SUCCESS);
    HANDLE handle = CreateFileW(path.c_str(), FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
        OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    const DWORD open_error = GetLastError();
    if (handle == INVALID_HANDLE_VALUE) {
        std::cerr << "PIDL_DIAGNOSTIC " << label << " identity_open_error=" << open_error << '\n';
        diagnose_native_path(label, path);
    }
    CHECK(handle != INVALID_HANDLE_VALUE);
    BY_HANDLE_FILE_INFORMATION identity{};
    SetLastError(ERROR_SUCCESS);
    const BOOL identified = GetFileInformationByHandle(handle, &identity);
    const DWORD identity_error = GetLastError();
    SetLastError(ERROR_SUCCESS);
    const BOOL closed = CloseHandle(handle);
    const DWORD close_error = GetLastError();
    // No throwing operation occurs between opening and closing this handle.
    // Check only after close, including the failure path of the information API.
    if (!identified || !closed || !(identity.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) {
        std::cerr << "PIDL_DIAGNOSTIC " << label << " identity_ok=" << identified
                  << " identity_error=" << identity_error << " handle_closed=" << closed
                  << " close_error=" << close_error << " attributes=" << identity.dwFileAttributes << '\n';
        diagnose_native_path(label, path);
    }
    CHECK(identified && closed && (identity.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY));
    return identity;
}

template<class Function>
void run_case(const char* name, Function&& test) {
    test();
    std::cout << "PASS " << name << '\n';
}

void tests() {
    run_case("batch_preset", [] {
        Fake f; std::wstring output = unchanged;
        CHECK(shell::browse_batch(batch_title, L"", output, f.backend()) == shell::FolderStatus::selected);
        CHECK(output == f.decoded && f.caption == batch_title && f.caption_after_callback == batch_title);
        CHECK(f.captured.hwndOwner == nullptr && f.captured.pidlRoot == nullptr && f.captured.ulFlags == 0);
        CHECK(f.captured.lpfn != nullptr && f.captured.lParam != 0 && f.captured.iImage == 0);
        CHECK(f.display_present && f.display_initially_empty && f.sent.empty());
        released_once(f);
    });
    run_case("database_preset", [] {
        Fake f; std::wstring output = unchanged;
        auto api = f.backend(); api.send = nullptr; api.execute = nullptr;
        CHECK(shell::browse_database(fake_window(), database_title, output, api) == shell::FolderStatus::selected);
        CHECK(output == f.decoded && f.caption == database_title);
        CHECK(f.captured.hwndOwner == fake_window() && f.captured.pidlRoot == nullptr);
        CHECK(f.captured.ulFlags == BIF_RETURNONLYFSDIRS && f.captured.lpfn == nullptr && f.captured.lParam == 0);
        CHECK(f.display_present && f.display_initially_empty && f.sent.empty() && f.captured.iImage == 0);
        released_once(f);
    });
    run_case("initial_callback_unicode", [] {
        Fake f; std::wstring output = unchanged;
        const std::wstring initial = L"C:\\input \u0422\u0435\u0441\u0442\\\u6570\u636e \u00e9\\\U0001f4f7";
        f.messages = {BFFM_SELCHANGED, BFFM_INITIALIZED, BFFM_VALIDATEFAILEDW, WM_NULL};
        CHECK(shell::browse_batch(batch_title, initial, output, f.backend()) == shell::FolderStatus::selected);
        CHECK(f.callback_results == std::vector<int>({0, 0, TRUE, 0}));
        initial_selection(f, initial);
        released_once(f);
    });
    run_case("empty_initial_no_selection", [] {
        Fake f; std::wstring output = unchanged;
        f.messages = {BFFM_INITIALIZED, BFFM_SELCHANGED};
        CHECK(shell::browse_batch(L"", L"", output, f.backend()) == shell::FolderStatus::selected);
        CHECK(f.caption.empty() && f.sent.empty() && f.callback_results == std::vector<int>({0, 0}));
        released_once(f);
    });
    run_case("owned_callback_strings", [] {
        Fake f; std::wstring output = unchanged;
        std::wstring title = L"Original \u0422\u0435\u0441\u0442 \u6570\u636e", initial = L"C:\\Original \u6570\u636e";
        const auto original_title = title, original_initial = initial;
        f.messages = {BFFM_INITIALIZED};
        f.before_callback = [&] { title.assign(2048, L't'); initial.assign(2048, L'i'); };
        CHECK(shell::browse_batch(title, initial, output, f.backend()) == shell::FolderStatus::selected);
        CHECK(f.caption == original_title && f.caption_after_callback == original_title);
        initial_selection(f, original_initial);
        released_once(f);
    });
    run_case("aliased_initial_output", [] {
        Fake f; std::wstring output = L"C:\\Original path";
        const auto initial = output;
        f.messages = {BFFM_INITIALIZED};
        CHECK(shell::browse_batch(output, output, output, f.backend()) == shell::FolderStatus::selected);
        CHECK(output == f.decoded && f.caption == initial);
        initial_selection(f, initial);
        released_once(f);
    });
    run_case("reentrant_call_isolation", [] {
        Fake outer, inner;
        outer.decoded = L"C:\\outer result"; inner.decoded = L"C:\\inner result";
        outer.messages = inner.messages = {BFFM_INITIALIZED};
        std::wstring outer_output = unchanged, inner_output = unchanged;
        outer.before_callback = [&] {
            CHECK(shell::browse_batch(L"inner title", L"C:\\inner initial", inner_output, inner.backend()) == shell::FolderStatus::selected);
        };
        CHECK(shell::browse_batch(L"outer title", L"C:\\outer initial", outer_output, outer.backend()) == shell::FolderStatus::selected);
        CHECK(outer_output == outer.decoded && inner_output == inner.decoded);
        CHECK(outer.caption_after_callback == L"outer title" && inner.caption == L"inner title");
        initial_selection(outer, L"C:\\outer initial"); initial_selection(inner, L"C:\\inner initial");
        released_once(outer); released_once(inner);
    });
    run_case("cancel_preserves_output", [] {
        for (bool batch : {false, true}) {
            Fake f; f.cancel = true; std::wstring output = unchanged;
            const auto result = batch ? shell::browse_batch(batch_title, L"", output, f.backend())
                                      : shell::browse_database(fake_window(), database_title, output, f.backend());
            CHECK(result == shell::FolderStatus::cancelled && output == unchanged);
            CHECK(f.browse_calls == 1 && f.path_calls == 0 && f.free_calls == 0 && f.freed == nullptr);
            CHECK(f.execute_calls == 0 && f.sent.empty());
        }
    });
    run_case("unicode_and_unc_paths", [] {
        const std::array<std::wstring_view, 4> paths{
            L"C:\\", L"D:\\spaces and \u00e9\\\u6570\u636e\\\U0001f4f7",
            L"\\\\server\\share\\\u0422\u0435\u0441\u0442", L"\\\\?\\C:\\literal path"};
        for (auto path : paths) {
            Fake f; f.decoded = path; std::wstring output = unchanged;
            CHECK(shell::browse_batch(batch_title, L"", output, f.backend()) == shell::FolderStatus::selected);
            CHECK(output == path); released_once(f);
        }
    });
    run_case("max_path_terminated_boundary", [] {
        Fake f; f.decoded.assign(MAX_PATH - 1, L'x'); std::wstring output = unchanged;
        CHECK(shell::browse_batch(batch_title, L"", output, f.backend()) == shell::FolderStatus::selected);
        CHECK(output == f.decoded && output.size() == MAX_PATH - 1);
        released_once(f);
    });
    run_case("decode_false_preserves_output", [] {
        Fake f; f.decode = Decode::false_result; std::wstring output = unchanged;
        CHECK(shell::browse_database(fake_window(), database_title, output, f.backend()) == shell::FolderStatus::path_failure);
        CHECK(output == unchanged); released_once(f);
    });
    run_case("decode_empty_preserves_output", [] {
        Fake f; f.decode = Decode::empty; std::wstring output = unchanged;
        CHECK(shell::browse_batch(batch_title, L"", output, f.backend()) == shell::FolderStatus::path_failure);
        CHECK(output == unchanged); released_once(f);
    });
    run_case("decode_unterminated_preserves_output", [] {
        Fake f; f.decode = Decode::unterminated; std::wstring output = unchanged;
        CHECK(shell::browse_batch(batch_title, L"", output, f.backend()) == shell::FolderStatus::path_failure);
        CHECK(output == unchanged); released_once(f);
    });
    run_case("decode_exception_releases_pidl", [] {
        Fake f; f.decode = Decode::exception; std::wstring output = unchanged;
        bool observed = false;
        try { (void)shell::browse_batch(batch_title, L"", output, f.backend()); }
        catch (const std::runtime_error& error) { observed = std::string_view(error.what()) == "injected path conversion failure"; }
        CHECK(observed && output == unchanged); released_once(f);
    });
    run_case("embedded_nul_folder_rejected", [] {
        const std::wstring_view invalid(L"a\0b", 3);
        for (unsigned mode = 0; mode < 3; ++mode) {
            Fake f; std::wstring output = unchanged;
            const auto result = mode == 0 ? shell::browse_batch(invalid, L"", output, f.backend()) :
                mode == 1 ? shell::browse_batch(batch_title, invalid, output, f.backend()) :
                shell::browse_database(fake_window(), invalid, output, f.backend());
            CHECK(result == shell::FolderStatus::invalid_argument && output == unchanged);
            no_calls(f);
        }
    });
    run_case("required_backend_validation", [] {
        for (unsigned mode = 0; mode < 4; ++mode) {
            Fake f; auto api = f.backend(); std::wstring output = unchanged;
            if (mode == 0) api.browse = nullptr;
            if (mode == 1) api.path = nullptr;
            if (mode == 2) api.free = nullptr;
            if (mode == 3) api.send = nullptr;
            CHECK(shell::browse_batch(batch_title, L"", output, api) == shell::FolderStatus::invalid_argument);
            CHECK(output == unchanged); no_calls(f);
            if (mode < 3) {
                CHECK(shell::browse_database(fake_window(), database_title, output, api) == shell::FolderStatus::invalid_argument);
                CHECK(output == unchanged); no_calls(f);
            }
        }
    });
    run_case("literal_link_dispatch", [] {
        const std::array<std::wstring_view, 6> targets{
            L"", L"https://example.invalid/a%20b?q=\u6570\u636e#part",
            L"http://example.invalid/\u0422\u0435\u0441\u0442", L"mailto:user@example.invalid",
            L"C:\\spaces and \u00e9\\file.txt", L"  literal target \"quoted\"  "};
        for (auto target : targets) {
            Fake f; auto api = f.backend();
            api.browse = nullptr; api.path = nullptr; api.free = nullptr; api.send = nullptr;
            const auto result = shell::open_link(target, api);
            CHECK(result.valid && result.succeeded() && result.code == f.launch_code);
            CHECK(f.execute_calls == 1 && f.launch_owner == nullptr && f.launch_verb == L"open");
            CHECK(f.launch_target == target && f.launch_parameters_null && f.launch_directory_null);
            CHECK(f.launch_show == SW_SHOWNORMAL && f.browse_calls == 0 && f.path_calls == 0 && f.free_calls == 0);
        }
    });
    run_case("launch_error_success_boundaries", [] {
        static_assert(sizeof(INT_PTR) == 8, "P2.3b targets x64 and ARM64");
        const std::array<INT_PTR, 15> codes{0, 1, 2, 5, 8, 26, 27, 28, 29, 30, 31, 32, 33,
            static_cast<INT_PTR>(UINT64_C(0x100000020)), (std::numeric_limits<INT_PTR>::max)()};
        for (INT_PTR code : codes) {
            Fake f; f.launch_code = code;
            const auto result = shell::open_link(L"https://example.invalid/", f.backend());
            CHECK(result.valid && result.code == code && result.succeeded() == (code > 32));
            CHECK(f.execute_calls == 1);
        }
    });
    run_case("invalid_link_no_dispatch", [] {
        Fake f;
        const auto invalid = shell::open_link(std::wstring_view(L"ab\0cd", 5), f.backend());
        CHECK(!invalid.valid && !invalid.succeeded() && invalid.code == 0); no_calls(f);
        auto api = f.backend(); api.execute = nullptr;
        const auto missing = shell::open_link(L"https://example.invalid/", api);
        CHECK(!missing.valid && !missing.succeeded() && missing.code == 0); no_calls(f);
    });
    run_case("real_unicode_pidl_roundtrip", [] {
        Apartment apartment;
        TemporaryDirectory directory;
        // GetTempPathW may contain an 8.3 alias. Establish the expected spelling
        // and directory identity independently before parsing or service calls;
        // still parse the original path so alias expansion remains exercised.
        std::wstring expected(32768, L'\0');
        SetLastError(ERROR_SUCCESS);
        const DWORD expected_length = GetLongPathNameW(directory.path().c_str(), expected.data(),
                                                       static_cast<DWORD>(expected.size()));
        const DWORD expected_error = GetLastError();
        if (expected_length == 0 || expected_length >= expected.size()) {
            std::cerr << "PIDL_DIAGNOSTIC expected_long_length=" << expected_length << " error=" << expected_error << '\n';
            diagnose_native_path("original", directory.path());
        }
        CHECK(expected_length > 0 && expected_length < expected.size());
        expected.resize(expected_length);
        CHECK(expected.size() < MAX_PATH);
        const auto expected_identity = directory_identity("original-before-service", directory.path());
        ActualPidl f;
        CHECK(SUCCEEDED(SHParseDisplayName(directory.path().c_str(), nullptr, &f.value, 0, nullptr)));
        CHECK(f.value != nullptr);
        std::wstring output = unchanged;
        CHECK(shell::browse_database(nullptr, database_title, output, f.backend()) == shell::FolderStatus::selected);
        CHECK(f.browsed == 1 && f.decoded == 1 && f.freed == 1 && f.value == nullptr);
        SetLastError(ERROR_SUCCESS);
        const int comparison = CompareStringOrdinal(expected.c_str(), -1, output.c_str(), -1, TRUE);
        const DWORD comparison_error = GetLastError();
        const auto actual_identity = directory_identity("actual-after-service", output);
        const bool same_identity = expected_identity.dwVolumeSerialNumber == actual_identity.dwVolumeSerialNumber &&
            expected_identity.nFileIndexHigh == actual_identity.nFileIndexHigh &&
            expected_identity.nFileIndexLow == actual_identity.nFileIndexLow;
        if (comparison != CSTR_EQUAL || !same_identity) {
            std::cerr << "PIDL_DIAGNOSTIC CompareStringOrdinal=" << comparison << " error=" << comparison_error << '\n';
            std::cerr << "PIDL_DIAGNOSTIC same_identity=" << same_identity
                      << " expected_volume=" << expected_identity.dwVolumeSerialNumber
                      << " expected_index_high=" << expected_identity.nFileIndexHigh << " expected_index_low=" << expected_identity.nFileIndexLow
                      << " actual_volume=" << actual_identity.dwVolumeSerialNumber
                      << " actual_index_high=" << actual_identity.nFileIndexHigh << " actual_index_low=" << actual_identity.nFileIndexLow << '\n';
            diagnose_native_path("original", directory.path());
            diagnose_native_path("expected-long", expected);
            diagnose_native_path("actual", output);
        }
        CHECK(comparison == CSTR_EQUAL);
        CHECK(same_identity);
        CHECK(output.ends_with(L"_\u0422\u0435\u0441\u0442 \u6570\u636e \u00e9"));
        directory.remove();
    });
    std::cout << "PASS native_shell_service\n";
}

std::string json_string(std::wstring_view value) {
    static constexpr char hex[] = "0123456789abcdef";
    std::string result = "\"";
    for (wchar_t unit : value) {
        const auto n = static_cast<unsigned>(static_cast<unsigned short>(unit));
        if (unit == L'"' || unit == L'\\') {
            result += '\\'; result += static_cast<char>(unit);
        } else if (n < 0x20 || n >= 0x80) {
            result += "\\u";
            result += hex[(n >> 12) & 15]; result += hex[(n >> 8) & 15];
            result += hex[(n >> 4) & 15]; result += hex[n & 15];
        } else {
            result += static_cast<char>(unit);
        }
    }
    result += '"';
    return result;
}

class ProbeWindow final {
    HWND value_ = CreateWindowExW(0, L"STATIC", L"P2.3b Native Shell Probe",
        WS_OVERLAPPEDWINDOW | WS_VISIBLE, CW_USEDEFAULT, CW_USEDEFAULT, 420, 160,
        nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
public:
    ProbeWindow() { CHECK(value_ != nullptr); UpdateWindow(value_); }
    ~ProbeWindow() { if (value_) DestroyWindow(value_); }
    HWND get() const noexcept { return value_; }
    ProbeWindow(const ProbeWindow&) = delete;
    ProbeWindow& operator=(const ProbeWindow&) = delete;
};

void browse_probe(std::wstring_view kind, std::wstring_view initial) {
    CHECK(kind == L"batch" || kind == L"settings");
    Apartment apartment;
    ProbeWindow owner;
    std::wstring path;
    const auto status = kind == L"batch" ? shell::browse_batch(batch_title, initial, path) :
        shell::browse_database(owner.get(), database_title, path);
    const char* name = nullptr;
    switch (status) {
    case shell::FolderStatus::selected: name = "selected"; break;
    case shell::FolderStatus::cancelled: name = "cancelled"; break;
    case shell::FolderStatus::path_failure: name = "path_failure"; break;
    case shell::FolderStatus::invalid_argument: name = "invalid_argument"; break;
    }
    CHECK(name != nullptr);
    std::cout << "{\"kind\":" << json_string(kind) << ",\"status\":\"" << name <<
        "\",\"path\":" << json_string(path) << ",\"owner_restored\":" <<
        (IsWindowEnabled(owner.get()) ? "true" : "false") << "}\n";
}
} // namespace

int wmain(int argc, wchar_t** argv) {
    try {
        if (argc == 1) {
            tests();
        } else if (argc == 4 && std::wstring_view(argv[1]) == L"--browse") {
            browse_probe(argv[2], argv[3]);
        } else {
            throw std::runtime_error("usage: NativeShellTest.exe [--browse batch|settings initial]");
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
