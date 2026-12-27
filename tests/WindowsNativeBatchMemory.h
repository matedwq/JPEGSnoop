// GPL-2.0-or-later. Test harness only, shared by the two timing drivers.
#pragma once
#include <cwchar>
#include <windows.h>

namespace batch_test {
// Anonymous events inherited only by the measured child. Hold a successful
// process live until the external monitor has read its final peak counters.
inline bool FinishMemoryObservation() noexcept {
    wchar_t handles[64]{};
    const DWORD length = ::GetEnvironmentVariableW(L"JPEGSNOOP_TEST_MEMORY_EVENTS", handles, 64);
    if (!length) return ::GetLastError() == ERROR_ENVVAR_NOT_FOUND;
    if (length >= 64) return false;
    wchar_t* delimiter = nullptr;
    const auto ready = std::wcstoull(handles, &delimiter, 10);
    if (!ready || *delimiter != L',') return false;
    wchar_t* end = nullptr;
    const auto sampled = std::wcstoull(delimiter + 1, &end, 10);
    if (!sampled || sampled == ready || *end != L'\0') return false;
    const auto request = reinterpret_cast<HANDLE>(static_cast<ULONG_PTR>(ready));
    const auto response = reinterpret_cast<HANDLE>(static_cast<ULONG_PTR>(sampled));
    return ::SetEvent(request) && ::WaitForSingleObject(response, 30000) == WAIT_OBJECT_0;
}
}
