// Run one exact UI observer on a disposable desktop in the existing
// interactive hosted-runner window station. This changes no desktop ACL,
// session, foreground-lock setting, user setting or product implementation.
// Win32 contracts: CreateDesktopW, SwitchDesktop, STARTUPINFOW.lpDesktop and
// Thread Connection to a Desktop, learn.microsoft.com/windows/win32.
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <array>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>

namespace {

[[noreturn]] void fail(const char* operation, DWORD fallback = ERROR_INVALID_DATA)
{
    const auto error = GetLastError();
    throw std::system_error(static_cast<int>(error ? error : fallback), std::system_category(), operation);
}
void require(bool condition, const char* operation)
{
    if (!condition) { SetLastError(ERROR_INVALID_DATA); fail(operation); }
}

std::wstring object_name(HANDLE object)
{
    wchar_t name[512]{};
    DWORD size = 0;
    if (!GetUserObjectInformationW(object, UOI_NAME, name, sizeof(name), &size)) fail("desktop object name");
    return name;
}

std::string json_string(std::wstring_view value)
{
    std::string text = "\"";
    for (const wchar_t character : value) {
        if (character >= 32 && character <= 126 && character != L'\\' && character != L'\"')
            text += static_cast<char>(character);
        else {
            char escape[7]{};
            std::snprintf(escape, sizeof(escape), "\\u%04x", static_cast<unsigned>(character));
            text += escape;
        }
    }
    return text + '"';
}

class Evidence final {
public:
    explicit Evidence(const wchar_t* path) {
        require(!std::filesystem::exists(path), "exclusive desktop evidence path");
        file_.open(std::filesystem::path(path), std::ios::out | std::ios::binary);
        require(file_.good(), "desktop evidence create");
    }
    void field(const char* key, std::wstring_view value) {
        file_ << "{\"" << key << "\":" << json_string(value) << "}\n";
        file_.flush();
        require(file_.good(), "desktop evidence write");
    }
    void number(const char* key, DWORD value) { field(key, std::to_wstring(value)); }
private:
    std::ofstream file_;
};

class Desktop final {
public:
    explicit Desktop(Evidence& evidence) : evidence_(evidence) {}
    ~Desktop() { close(); }
    void open() {
        wchar_t environment[32]{};
        require(GetEnvironmentVariableW(L"RUNNER_ENVIRONMENT", environment, 32) != 0 &&
                std::wstring_view(environment) == L"github-hosted", "disposable hosted runner required");
        DWORD session = 0;
        if (!ProcessIdToSessionId(GetCurrentProcessId(), &session)) fail("runner session");
        evidence_.number("session", session);
        require(session != 0, "interactive runner session required");
        const auto station = GetProcessWindowStation();
        if (!station) fail("runner window station");
        USEROBJECTFLAGS flags{};
        DWORD needed = 0;
        if (!GetUserObjectInformationW(station, UOI_FLAGS, &flags, sizeof(flags), &needed)) fail("runner station flags");
        evidence_.number("station_flags", flags.dwFlags);
        const auto stationName = object_name(station);
        evidence_.field("station", stationName);
        require((flags.dwFlags & WSF_VISIBLE) != 0, "visible runner window station required");
        originalThread_ = GetThreadDesktop(GetCurrentThreadId());
        if (!originalThread_) fail("runner thread desktop");
        evidence_.field("thread_before", object_name(originalThread_));
        originalInput_ = OpenInputDesktop(0, FALSE, DESKTOP_READOBJECTS | DESKTOP_SWITCHDESKTOP);
        if (!originalInput_) fail("open existing input desktop");
        originalInputName_ = object_name(originalInput_);
        evidence_.field("input_before", originalInputName_);
        require(_wcsicmp(originalInputName_.c_str(), L"Winlogon") != 0 &&
                _wcsicmp(originalInputName_.c_str(), L"ScreenSaver") != 0,
                "ordinary unlocked input desktop required");
        cursorSaved_ = GetCursorPos(&originalCursor_) != FALSE;
        const auto name = L"JPEGsnoopNativeUi_" + std::to_wstring(GetCurrentProcessId()) + L"_" + std::to_wstring(GetTickCount64());
        constexpr DWORD rights = DESKTOP_CREATEWINDOW | DESKTOP_CREATEMENU | DESKTOP_ENUMERATE |
                                 DESKTOP_READOBJECTS | DESKTOP_WRITEOBJECTS | DESKTOP_SWITCHDESKTOP;
        created_ = CreateDesktopW(name.c_str(), nullptr, nullptr, 0, rights, nullptr);
        if (!created_) fail("create owned test desktop");
        createdName_ = object_name(created_);
        evidence_.field("created", createdName_);
        evidence_.number("created_access", rights);
        evidence_.field("thread_after_create", object_name(GetThreadDesktop(GetCurrentThreadId())));
        if (!SwitchDesktop(created_)) fail("activate owned test desktop", ERROR_ACCESS_DENIED);
        switched_ = true;
        const auto active = OpenInputDesktop(0, FALSE, DESKTOP_READOBJECTS);
        if (!active) fail("verify owned input desktop");
        const auto activeName = object_name(active);
        CloseDesktop(active);
        evidence_.field("input_active", activeName);
        require(activeName == createdName_, "owned desktop must receive actual input");
        qualifiedName_ = stationName + L"\\" + createdName_;
    }
    const std::wstring& name() const noexcept { return qualifiedName_; }
    DWORD close() noexcept {
        DWORD error = ERROR_SUCCESS;
        if (switched_) {
            SetLastError(ERROR_SUCCESS);
            if (!SwitchDesktop(originalInput_)) error = GetLastError() ? GetLastError() : ERROR_ACCESS_DENIED;
            switched_ = false;
        }
        if (originalThread_ && GetThreadDesktop(GetCurrentThreadId()) != originalThread_) {
            if (!SetThreadDesktop(originalThread_) && !error) error = GetLastError();
        }
        if (cursorSaved_ && !error) SetCursorPos(originalCursor_.x, originalCursor_.y);
        cursorSaved_ = false;
        if (created_) {
            if (!CloseDesktop(created_) && !error) error = GetLastError();
            created_ = nullptr;
        }
        if (originalInput_) {
            try {
                const auto active = OpenInputDesktop(0, FALSE, DESKTOP_READOBJECTS);
                if (!active) { if (!error) error = GetLastError(); }
                else {
                    const auto activeName = object_name(active);
                    CloseDesktop(active);
                    evidence_.field("input_restored", activeName);
                    if (activeName != originalInputName_ && !error) error = ERROR_INVALID_DATA;
                }
                evidence_.number("cleanup_error", error);
            } catch (...) { if (!error) error = ERROR_WRITE_FAULT; }
            CloseDesktop(originalInput_);
            originalInput_ = nullptr;
        }
        originalThread_ = nullptr;
        return error;
    }
private:
    Evidence& evidence_;
    HDESK originalInput_ = nullptr, originalThread_ = nullptr, created_ = nullptr;
    std::wstring originalInputName_, createdName_, qualifiedName_;
    POINT originalCursor_{};
    bool cursorSaved_ = false, switched_ = false;
};

std::wstring quote(std::wstring_view argument)
{
    std::wstring command = L"\"";
    std::size_t slashes = 0;
    for (const wchar_t character : argument) {
        if (character == L'\\') { ++slashes; continue; }
        command.append(character == L'\"' ? slashes * 2 + 1 : slashes, L'\\');
        command += character;
        slashes = 0;
    }
    command.append(slashes * 2, L'\\');
    command += L'\"';
    return command;
}

class Process final {
public:
    ~Process() {
        // The job owns every GUI descendant, including controller failure or
        // timeout. Closing this handle terminates the entire owned tree.
        if (job_) { CloseHandle(job_); job_ = nullptr; }
        if (information_.hProcess) {
            if (WaitForSingleObject(information_.hProcess, 0) == WAIT_TIMEOUT) {
                TerminateProcess(information_.hProcess, ERROR_CANCELLED);
                WaitForSingleObject(information_.hProcess, 5000);
            }
            CloseHandle(information_.hProcess);
        }
        if (information_.hThread) CloseHandle(information_.hThread);
        for (const auto handle : standard_) if (handle) CloseHandle(handle);
    }
    // Keep an actual all-descendants readback on error and timeout too. The
    // outer Shell-fixture owner must not restore shared state while a GUI
    // child can still write it. Normal run() assertions remain unchanged.
    DWORD drain(Evidence& evidence) noexcept {
        DWORD error = ERROR_SUCCESS;
        const auto lastError = []() { const auto value = GetLastError(); return value ? value : ERROR_INVALID_DATA; };
        bool terminated = false;
        DWORD remaining = 0;
        if (job_) {
            JOBOBJECT_BASIC_ACCOUNTING_INFORMATION accounting{};
            if (!QueryInformationJobObject(job_, JobObjectBasicAccountingInformation,
                                           &accounting, sizeof(accounting), nullptr)) error = lastError();
            else {
                remaining = accounting.ActiveProcesses;
                if (remaining) {
                    terminated = true;
                    if (!TerminateJobObject(job_, ERROR_CANCELLED)) error = lastError();
                    const auto deadline = GetTickCount64() + 5000;
                    do {
                        if (!QueryInformationJobObject(job_, JobObjectBasicAccountingInformation,
                                                       &accounting, sizeof(accounting), nullptr)) {
                            if (!error) error = lastError();
                            break;
                        }
                        remaining = accounting.ActiveProcesses;
                        if (!remaining) break;
                        Sleep(10);
                    } while (GetTickCount64() < deadline);
                }
            }
        }
        // Before assignment the only possible owned process is suspended;
        // it cannot have started a descendant. Retain its wait result too.
        if (information_.hProcess) {
            auto wait = WaitForSingleObject(information_.hProcess, 0);
            if (wait == WAIT_TIMEOUT && !assigned_) {
                terminated = true;
                if (!TerminateProcess(information_.hProcess, ERROR_CANCELLED) && !error) error = lastError();
                wait = WaitForSingleObject(information_.hProcess, 5000);
            }
            if (wait != WAIT_OBJECT_0 && !error) error = wait == WAIT_TIMEOUT ? ERROR_TIMEOUT : lastError();
        }
        if (remaining && !error) error = ERROR_TIMEOUT;
        try {
            evidence.number("owned_cleanup_terminated", terminated ? 1 : 0);
            evidence.number("owned_cleanup_processes_remaining", remaining);
            evidence.number("owned_cleanup_error", error);
        } catch (...) { if (!error) error = ERROR_WRITE_FAULT; }
        return error;
    }
    DWORD run(const std::wstring& desktop, int argc, wchar_t** argv, DWORD timeout, Evidence& evidence) {
        std::wstring command;
        for (int index = 0; index < argc; ++index) {
            if (index) command += L' ';
            command += quote(argv[index]);
        }
        const auto process = GetCurrentProcess();
        const std::array<DWORD, 3> names{STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE};
        for (std::size_t index = 0; index < names.size(); ++index) {
            const auto handle = GetStdHandle(names[index]);
            if (!handle || handle == INVALID_HANDLE_VALUE ||
                !DuplicateHandle(process, handle, process, &standard_[index], 0, TRUE, DUPLICATE_SAME_ACCESS))
                fail("duplicate observer standard handle");
        }
        STARTUPINFOW startup{};
        startup.cb = sizeof(startup);
        startup.lpDesktop = const_cast<wchar_t*>(desktop.c_str());
        startup.dwFlags = STARTF_USESTDHANDLES;
        startup.hStdInput = standard_[0]; startup.hStdOutput = standard_[1]; startup.hStdError = standard_[2];
        job_ = CreateJobObjectW(nullptr, nullptr);
        if (!job_) fail("create owned observer job");
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if (!SetInformationJobObject(job_, JobObjectExtendedLimitInformation, &limits, sizeof(limits)))
            fail("own observer descendants");
        if (!CreateProcessW(argv[0], command.data(), nullptr, nullptr, TRUE, CREATE_SUSPENDED,
                            nullptr, nullptr, &startup, &information_))
            fail("start observer on owned desktop");
        if (!AssignProcessToJobObject(job_, information_.hProcess)) fail("assign owned observer job");
        assigned_ = true;
        if (ResumeThread(information_.hThread) == static_cast<DWORD>(-1)) fail("resume owned observer");
        evidence.number("observer_process", information_.dwProcessId);
        evidence.number("kill_owned_descendants_on_close", 1);
        evidence.number("timeout_ms", timeout);
        const auto wait = WaitForSingleObject(information_.hProcess, timeout);
        if (wait != WAIT_OBJECT_0) {
            if (wait == WAIT_TIMEOUT) {
                TerminateJobObject(job_, ERROR_TIMEOUT);
                WaitForSingleObject(information_.hProcess, 5000);
                SetLastError(ERROR_TIMEOUT);
            }
            fail("bounded owned observer wait");
        }
        DWORD result = 0;
        if (!GetExitCodeProcess(information_.hProcess, &result)) fail("observer exit status");
        evidence.number("observer_exit", result);
        JOBOBJECT_BASIC_ACCOUNTING_INFORMATION accounting{};
        for (unsigned attempt = 0; attempt < 100; ++attempt) {
            if (!QueryInformationJobObject(job_, JobObjectBasicAccountingInformation,
                                           &accounting, sizeof(accounting), nullptr)) fail("observer job accounting");
            if (!accounting.ActiveProcesses) break;
            Sleep(10);
        }
        evidence.number("owned_processes_remaining", accounting.ActiveProcesses);
        require(accounting.ActiveProcesses == 0, "observer descendants must exit before desktop restore");
        return result;
    }
private:
    HANDLE job_ = nullptr;
    bool assigned_ = false;
    PROCESS_INFORMATION information_{};
    std::array<HANDLE, 3> standard_{};
};

} // namespace

int wmain(int argc, wchar_t** argv)
{
    try {
        require(argc >= 5 && std::wstring_view(argv[3]) == L"--",
                "usage: EVIDENCE.jsonl TIMEOUT_SECONDS -- OBSERVER [ARGUMENTS]");
        wchar_t* end = nullptr;
        const unsigned long seconds = wcstoul(argv[2], &end, 10);
#if defined(JPEGSNOOP_PROFILE_COLLECTION_DESKTOP)
        // Only the separate PGO controller is built with this switch. Its
        // EXACT-instrumented training keeps the full corpus and can take
        // longer than an ordinary UI observation. All other builds retain
        // the original 600-second maximum; the actual requested bound is
        // always retained in the desktop evidence.
        require(end && !*end && seconds >= 10 && seconds <= 1020, "bounded profile-collection observer timeout 10..1020 seconds");
#else
        require(end && !*end && seconds >= 10 && seconds <= 600, "bounded observer timeout 10..600 seconds");
#endif
        Evidence evidence(argv[1]);
        Desktop desktop(evidence);
        DWORD result = 241;
        {
            Process observer;
            try {
                desktop.open();
                // The observed process must exit before the input desktop is
                // restored, including every error/timeout path.
                result = observer.run(desktop.name(), argc - 4, argv + 4, seconds * 1000, evidence);
            } catch (const std::system_error& error) {
                evidence.number("operation_error", static_cast<DWORD>(error.code().value()));
                std::fprintf(stderr, "FAIL native UI desktop: %s\n", error.what());
            } catch (const std::exception& error) {
                evidence.number("operation_error", ERROR_UNHANDLED_EXCEPTION);
                std::fprintf(stderr, "FAIL native UI desktop: %s\n", error.what());
            }
            const auto ownedCleanup = observer.drain(evidence);
            if (ownedCleanup) result = 244;
        } // Release the dead process/thread handles before closing its desktop.
        const auto cleanup = desktop.close();
        if (cleanup) {
            std::fprintf(stderr, "FAIL native UI desktop cleanup: %lu\n", cleanup);
            result = 242;
        }
        return static_cast<int>(result);
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL native UI desktop runner: %s\n", error.what());
        return 243;
    }
}
