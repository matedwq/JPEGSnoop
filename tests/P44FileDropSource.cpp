// An ordinary external OLE file-drag source for complete-product tests.
// It never injects code or sends a private command to the target application.
// The controller presses this source window, moves the physical pointer to
// the declared owned log HWND and releases the button. CF_HDROP provides
// Windows' documented WM_DROPFILES compatibility for non-OLE targets:
// https://learn.microsoft.com/windows/win32/shell/clipboard#cf_hdrop
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <ole2.h>
#include <shlobj.h>
#include <wrl/client.h>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using Microsoft::WRL::ComPtr;
void require(bool value, const char* reason) { if (!value) throw std::runtime_error(reason); }
void check(HRESULT value, const char* reason) { require(SUCCEEDED(value), reason); }

std::string quote(std::wstring_view value) {
    std::string result = "\"";
    for (const wchar_t character : value) {
        if (character >= 32 && character <= 126 && character != L'\\' && character != L'\"')
            result += static_cast<char>(character);
        else {
            char escaped[7]{};
            std::snprintf(escaped, sizeof(escaped), "\\u%04x", static_cast<unsigned>(character));
            result += escaped;
        }
    }
    return result + '"';
}

struct State {
    HWND target = nullptr;
    DWORD targetPid = 0;
    std::filesystem::path evidence;
    std::vector<std::wstring> paths;
    ComPtr<IDataObject> data;
    bool positioned = false;
    bool started = false;
    bool cancelled = false;
    bool validRelease = false;
    unsigned callbacks = 0;
    DWORD effect = 0;
    HRESULT result = E_PENDING;
    POINT release{};
    ULONGLONG startedAt = 0;
    int exitCode = 1;

    void save() const {
        std::string text = "{\"method\":\"physical OLE CF_HDROP\",\"target_pid\":" + std::to_string(targetPid)
            + ",\"target_hwnd\":" + std::to_string(reinterpret_cast<std::uintptr_t>(target))
            + ",\"source_positioned\":" + (positioned ? "true" : "false")
            + ",\"button_down_received\":" + (started ? "true" : "false")
            + ",\"release_on_owned_target\":" + (validRelease ? "true" : "false")
            + ",\"query_continue_calls\":" + std::to_string(callbacks)
            + ",\"hresult\":" + std::to_string(static_cast<unsigned long>(result))
            + ",\"effect\":" + std::to_string(effect)
            + ",\"release_point\":[" + std::to_string(release.x) + ',' + std::to_string(release.y)
            + "],\"files\":[";
        for (std::size_t index = 0; index < paths.size(); ++index) {
            if (index) text += ',';
            text += quote(paths[index]);
        }
        text += "]}\n";
        const HANDLE file = CreateFileW(evidence.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
        require(file != INVALID_HANDLE_VALUE, "exclusive drop evidence");
        DWORD written = 0;
        const bool okay = WriteFile(file, text.data(), static_cast<DWORD>(text.size()), &written, nullptr)
            && written == text.size();
        const bool closed = CloseHandle(file) != FALSE;
        require(okay && closed, "complete drop evidence");
    }
};

class DropSource final : public IDropSource {
public:
    explicit DropSource(State& state) : state_(state) {}
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID iid, void** output) override {
        if (!output) return E_POINTER;
        *output = nullptr;
        if (iid != IID_IUnknown && iid != IID_IDropSource) return E_NOINTERFACE;
        *output = static_cast<IDropSource*>(this); AddRef(); return S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return ++references_; }
    ULONG STDMETHODCALLTYPE Release() override {
        const ULONG count = --references_; if (!count) delete this; return count;
    }
    HRESULT STDMETHODCALLTYPE QueryContinueDrag(BOOL escape, DWORD keys) override {
        ++state_.callbacks;
        if (escape || state_.cancelled || GetTickCount64() - state_.startedAt > 15000) return DRAGDROP_S_CANCEL;
        if (keys & MK_LBUTTON) return S_OK;
        if (!GetCursorPos(&state_.release)) return DRAGDROP_S_CANCEL;
        const HWND under = WindowFromPoint(state_.release);
        DWORD process = 0;
        const DWORD thread = GetWindowThreadProcessId(under, &process);
        state_.validRelease = thread && process == state_.targetPid
            && (under == state_.target || IsChild(state_.target, under));
        return state_.validRelease ? DRAGDROP_S_DROP : DRAGDROP_S_CANCEL;
    }
    HRESULT STDMETHODCALLTYPE GiveFeedback(DWORD) override { return DRAGDROP_S_USEDEFAULTCURSORS; }
private:
    State& state_;
    ULONG references_ = 1;
};

LRESULT CALLBACK procedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    auto* state = reinterpret_cast<State*>(GetWindowLongPtrW(window, GWLP_USERDATA));
    if (message == WM_NCCREATE) {
        state = static_cast<State*>(reinterpret_cast<CREATESTRUCTW*>(lparam)->lpCreateParams);
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(state));
    }
    if (state) {
        // The source has to process the physical move, not just become visible.
        // Only the helper owns these properties. No product HWND is modified.
        if (message == WM_MOUSEMOVE && !state->positioned && !(wparam & MK_LBUTTON)) {
            RECT bounds{};
            if (GetForegroundWindow() == window && GetClientRect(window, &bounds)
                && static_cast<short>(LOWORD(lparam)) == bounds.right / 2
                && static_cast<short>(HIWORD(lparam)) == bounds.bottom / 2) {
                state->positioned = SetPropW(window, L"P44.SourcePositioned", window) != FALSE;
            }
        }
        if (message == WM_LBUTTONDOWN && !state->started) {
            state->started = true; state->startedAt = GetTickCount64();
            try {
                require(state->positioned && (wparam & MK_LBUTTON)
                        && SetPropW(window, L"P44.ButtonDown", window), "unprepared physical drag");
                ComPtr<IDropSource> source;
                source.Attach(new DropSource(*state));
                state->result = DoDragDrop(state->data.Get(), source.Get(), DROPEFFECT_COPY, &state->effect);
                state->save();
                state->exitCode = state->result == DRAGDROP_S_DROP && state->effect == DROPEFFECT_COPY
                    && state->validRelease && state->callbacks ? 0 : 1;
            } catch (const std::exception& error) {
                std::fprintf(stderr, "file drag: %s\n", error.what()); state->exitCode = 1;
            }
            DestroyWindow(window); return 0;
        }
        if (message == WM_CLOSE) { state->cancelled = true; if (!state->started) DestroyWindow(window); return 0; }
        if (message == WM_DESTROY) {
            RemovePropW(window, L"P44.SourcePositioned");
            RemovePropW(window, L"P44.ButtonDown");
            PostQuitMessage(state->exitCode); return 0;
        }
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

void prepare_data(State& state) {
    std::vector<PIDLIST_ABSOLUTE> allocated;
    std::vector<PCIDLIST_ABSOLUTE> items;
    allocated.reserve(state.paths.size());
    items.reserve(state.paths.size());
    try {
        for (const auto& path : state.paths) {
            PIDLIST_ABSOLUTE item = nullptr;
            check(SHParseDisplayName(path.c_str(), nullptr, &item, 0, nullptr), "parse owned drop item");
            allocated.push_back(item); items.push_back(item);
        }
        ComPtr<IShellItemArray> array;
        check(SHCreateShellItemArrayFromIDLists(static_cast<UINT>(items.size()), items.data(), &array), "create drop item array");
        check(array->BindToHandler(nullptr, BHID_DataObject, IID_PPV_ARGS(&state.data)), "create actual Shell data object");
    } catch (...) { for (auto* item : allocated) CoTaskMemFree(item); throw; }
    for (auto* item : allocated) CoTaskMemFree(item);
    FORMATETC format{CF_HDROP, nullptr, DVASPECT_CONTENT, -1, TYMED_HGLOBAL};
    check(state.data->QueryGetData(&format), "CF_HDROP available");
    STGMEDIUM medium{};
    check(state.data->GetData(&format, &medium), "read declared CF_HDROP");
    bool exact = medium.tymed == TYMED_HGLOBAL
        && DragQueryFileW(static_cast<HDROP>(medium.hGlobal), 0xffffffffU, nullptr, 0) == state.paths.size();
    for (UINT index = 0; exact && index < state.paths.size(); ++index) {
        wchar_t path[32768]{};
        const UINT length = DragQueryFileW(static_cast<HDROP>(medium.hGlobal), index, path, 32768);
        exact = length && state.paths[index] == path;
    }
    ReleaseStgMedium(&medium);
    require(exact, "CF_HDROP preserves every supplied filename and order");
}
} // namespace

int wmain(int argc, wchar_t** argv) {
    bool ole = false;
    try {
        require(argc >= 5 && argc <= 7, "usage: evidence.json target-hwnd target-pid file [file ...]");
        State state;
        state.evidence = argv[1];
        state.target = reinterpret_cast<HWND>(static_cast<std::uintptr_t>(std::stoull(argv[2])));
        state.targetPid = static_cast<DWORD>(std::stoul(argv[3]));
        require(state.evidence.is_absolute() && !std::filesystem::exists(state.evidence), "owned new evidence path");
        DWORD process = 0;
        require(GetWindowThreadProcessId(state.target, &process) && process == state.targetPid
            && IsWindowVisible(state.target), "declared owned visible drop target");
        for (int index = 4; index < argc; ++index) {
            const std::filesystem::path path(argv[index]);
            const auto attributes = GetFileAttributesW(path.c_str());
            require(path.is_absolute() && attributes != INVALID_FILE_ATTRIBUTES
                && !(attributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)), "owned regular drop input");
            if (!state.paths.empty()) require(path.parent_path() == std::filesystem::path(state.paths.front()).parent_path(), "flat Shell data object");
            state.paths.push_back(path.native());
        }
        check(OleInitialize(nullptr), "drop source OleInitialize"); ole = true;
        prepare_data(state);
        const HINSTANCE instance = GetModuleHandleW(nullptr);
        WNDCLASSW type{}; type.lpfnWndProc = procedure; type.hInstance = instance;
        type.lpszClassName = L"P44.Owned.FileDrop.Source";
        type.hCursor = LoadCursorW(nullptr, IDC_ARROW);
        type.hbrBackground = reinterpret_cast<HBRUSH>(static_cast<INT_PTR>(COLOR_BTNFACE + 1));
        require(RegisterClassW(&type) != 0, "register drop source");
        MONITORINFO monitor{}; monitor.cbSize = sizeof(monitor);
        require(GetMonitorInfoW(MonitorFromWindow(state.target, MONITOR_DEFAULTTONEAREST), &monitor) != FALSE, "drop monitor");
        const HWND window = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_TOPMOST, type.lpszClassName,
            L"P44 Owned File Drop Source", WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU,
            monitor.rcWork.right - 220, monitor.rcWork.top + 20, 200, 110,
            nullptr, nullptr, instance, &state);
        require(window != nullptr, "create drop source");
        ShowWindow(window, SW_SHOWNORMAL); UpdateWindow(window);
        MSG message{};
        while (GetMessageW(&message, nullptr, 0, 0) > 0) { TranslateMessage(&message); DispatchMessageW(&message); }
        state.data.Reset();
        OleUninitialize(); ole = false;
        return state.exitCode;
    } catch (const std::exception& error) {
        if (ole) OleUninitialize();
        std::fprintf(stderr, "file drop source: %s\n", error.what()); return 2;
    }
}
