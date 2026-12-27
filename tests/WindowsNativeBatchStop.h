// GPL-2.0-or-later. Shared by both Win32 test observers, never by a worker.
#pragma once
#include <cstdio>
#include <cwchar>
#include <string>
#include <vector>
#include <windows.h>

namespace batch_test {
class StopBoundary {
    std::vector<std::wstring> reports;
    std::string observed;
    DWORD age = 0;
    int originalPriority = THREAD_PRIORITY_NORMAL;

    std::string Snapshot() const {
        std::string bits;
        bits.reserve(reports.size());
        for (const auto& path : reports) {
            const DWORD attributes = ::GetFileAttributesW(path.c_str());
            if (attributes == INVALID_FILE_ATTRIBUTES) {
                const DWORD error = ::GetLastError();
                if (error != ERROR_FILE_NOT_FOUND && error != ERROR_PATH_NOT_FOUND) ::ExitProcess(105);
                bits += '0';
            } else {
                if (attributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) ::ExitProcess(106);
                bits += '1';
            }
        }
        return bits;
    }

public:
    HANDLE supervisor = nullptr;

    void Prepare(const wchar_t* logs) {
        // Only the 512-input qualification fixture opts in. Resolve all names
        // before starting work, with no filesystem probes in the Stop path.
        wchar_t flag[2]{};
        if (::GetEnvironmentVariableW(L"JPEGSNOOP_TEST_STOP_BOUNDARY", flag, 2) != 1 || flag[0] != L'1') return;
        for (unsigned i = 0; i < 512; ++i) {
            wchar_t tail[64]{};
            if (swprintf_s(tail, _countof(tail), L"\\nested_%ls\\stop%04u.bin_report.txt",
                    i % 2 ? L"\u0422\u0435\u0441\u0442" : L"\u6570\u636e", i) < 0) ::ExitProcess(107);
            reports.emplace_back(std::wstring(logs) + tail);
        }
        // Only the receiver needs to stay responsive under CPU saturation.
        originalPriority = ::GetThreadPriority(::GetCurrentThread());
        if (originalPriority == THREAD_PRIORITY_ERROR_RETURN ||
            !::SetThreadPriority(::GetCurrentThread(), THREAD_PRIORITY_ABOVE_NORMAL)) ::ExitProcess(108);
    }

    void BeforeStop() {
        if (reports.empty()) return;
        if (!supervisor || ::WaitForSingleObject(supervisor, 0) != WAIT_TIMEOUT) ::ExitProcess(109);
        age = static_cast<DWORD>(::GetTickCount64()) - static_cast<DWORD>(::GetMessageTime());
    }

    void AfterStop() {
        if (reports.empty()) return;
        if (!::SetThreadPriority(::GetCurrentThread(), originalPriority)) ::ExitProcess(110);
        // Once published, a report persists for this fresh run. A file absent
        // now was also absent at the earlier Stop store. Concurrent publication
        // can only make the lower bound on remaining work more conservative.
        observed = Snapshot();
    }

    void Joined(FILE* log) {
        supervisor = nullptr;
        if (reports.empty()) return;
        if (observed.empty() || std::fprintf(log,
                "NATIVE_STOP_BOUNDARY live=1 message_age_ms=%lu after_store=%s after_join=%s\n",
                age, observed.c_str(), Snapshot().c_str()) < 0) ::ExitProcess(111);
    }
};
}
