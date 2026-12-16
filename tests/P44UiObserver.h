// Additive read-only observer for the actual complete original/native apps.
// Test snapshots call Initialize once. No production file includes this header.
#pragma once
#include "P41UiCapture.h"
#include <commctrl.h>
#include <memory>

namespace p44_observer {
inline constexpr UINT focus_message = WM_APP + 0x544;
inline constexpr UINT health_message = WM_APP + 0x54f;
inline constexpr LRESULT healthy = 0x504434;
inline constexpr UINT_PTR subclass_id = 0x504434;

struct State;
inline LRESULT CALLBACK Window(HWND, UINT, WPARAM, LPARAM, UINT_PTR, DWORD_PTR) noexcept;
inline LRESULT CALLBACK Activation(int, WPARAM, LPARAM) noexcept;

struct State {
    std::filesystem::path directory;
    HHOOK hook = nullptr;
    DWORD error = ERROR_SUCCESS;
    ~State() { if (hook) UnhookWindowsHookEx(hook); }
};
inline thread_local std::unique_ptr<State> state;

inline LRESULT CALLBACK Window(HWND window, UINT message, WPARAM first, LPARAM second,
                               UINT_PTR subclass, DWORD_PTR opaque) noexcept
{
    auto* observation = reinterpret_cast<State*>(opaque);
    if (message == jpeg_ui_capture::request_message)
        return jpeg_ui_capture::Request(reinterpret_cast<HWND>(first), observation->directory, second);
    if (message == focus_message) return reinterpret_cast<LRESULT>(GetFocus());
    if (message == health_message) return observation->error ? -static_cast<LRESULT>(observation->error) : healthy;
    if (message == WM_NCDESTROY) RemoveWindowSubclass(window, Window, subclass);
    return DefSubclassProc(window, message, first, second);
}

inline LRESULT CALLBACK Activation(int code, WPARAM first, LPARAM second) noexcept
{
    // Activation is only an attachment opportunity. The hook changes no focus,
    // size, position, visibility, style, input, data or activation decision.
    if (code == HCBT_ACTIVATE && state) {
        const auto window = reinterpret_cast<HWND>(first);
        DWORD process = 0;
        if (GetWindowThreadProcessId(window, &process) == GetCurrentThreadId() && process == GetCurrentProcessId()) {
            DWORD_PTR present = 0;
            if (!GetWindowSubclass(window, Window, subclass_id, &present) &&
                !SetWindowSubclass(window, Window, subclass_id, reinterpret_cast<DWORD_PTR>(state.get()))) {
                const auto error = GetLastError();
                state->error = error ? error : ERROR_INVALID_WINDOW_HANDLE;
            }
        }
    }
    return CallNextHookEx(state ? state->hook : nullptr, code, first, second);
}

inline void Initialize()
{
    if (state) throw std::runtime_error("P44 duplicate observer initialization");
    std::array<wchar_t, 32768> path{};
    const auto length = GetEnvironmentVariableW(L"P44_CAPTURE_DIRECTORY", path.data(), static_cast<DWORD>(path.size()));
    if (!length || length >= path.size()) throw std::runtime_error("P44 missing owned capture directory");
    auto observation = std::make_unique<State>();
    observation->directory = std::filesystem::path(path.data());
    if (!observation->directory.is_absolute()) throw std::runtime_error("P44 capture directory is not absolute");
    state = std::move(observation);
    state->hook = SetWindowsHookExW(WH_CBT, Activation, nullptr, GetCurrentThreadId());
    if (!state->hook) throw std::runtime_error("P44 cannot attach read-only UI observer");
}
} // namespace p44_observer
