// Bounded read-only diagnostic for four roles of two source-sealed, child-owned x64 executables.
// This is not a product component or a profiler acceptance test.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <Windows.h>
#include <TlHelp32.h>
#include <bcrypt.h>
#include <intrin.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "version.lib")

#if !defined(_M_X64)
#error This fixed runtime/atomicity diagnostic is x64 only.
#endif

namespace {
using U64 = std::uint64_t;
namespace fs = std::filesystem;
struct Handle {
    HANDLE value{};
    explicit Handle(HANDLE h = nullptr) noexcept : value(h) {}
    ~Handle() { if (value && value != INVALID_HANDLE_VALUE) CloseHandle(value); }
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
};
void Need(bool okay, const char* message) {
    if (!okay) throw std::runtime_error(std::string(message) + " (Win32 " + std::to_string(GetLastError()) + ")");
}
U64 FileTime(const FILETIME& t) noexcept { return (U64(t.dwHighDateTime) << 32) | t.dwLowDateTime; }
std::string Hex(U64 value) { std::ostringstream s; s << "0x" << std::hex << value; return s.str(); }
std::string Utf8(const std::wstring& value) {
    if (value.empty()) return {};
    Need(value.size() <= static_cast<std::size_t>(std::numeric_limits<int>::max()), "UTF-16 bound");
    const int n = static_cast<int>(value.size());
    const int count = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(), n, nullptr, 0, nullptr, nullptr);
    Need(count > 0, "UTF-16 conversion size");
    std::string result(static_cast<std::size_t>(count), '\0');
    Need(WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(), n, result.data(), count, nullptr, nullptr) == count,
         "UTF-16 conversion");
    return result;
}
std::string Quote(const std::string& value) {
    std::ostringstream s; s << '"';
    for (unsigned char c : value) {
        if (c == '\\' || c == '"') s << '\\' << static_cast<char>(c);
        else if (c < 32) s << "\\u" << std::hex << std::setfill('0') << std::setw(4) << static_cast<unsigned>(c) << std::dec;
        else s << static_cast<char>(c);
    }
    s << '"'; return s.str();
}
std::string Quote(const std::wstring& value) { return Quote(Utf8(value)); }
std::string BytesHex(const unsigned char* p, std::size_t n) {
    static constexpr char alphabet[] = "0123456789abcdef";
    std::string s(n * 2, '0');
    for (std::size_t i = 0; i != n; ++i) { s[i * 2] = alphabet[p[i] >> 4]; s[i * 2 + 1] = alphabet[p[i] & 15]; }
    return s;
}
std::vector<unsigned char> ReadFileBytes(const fs::path& path, U64 limit) {
    const U64 length = fs::file_size(path);
    Need(length <= limit && length <= static_cast<U64>(std::numeric_limits<std::streamsize>::max()), "file size bound");
    std::vector<unsigned char> result(static_cast<std::size_t>(length));
    std::ifstream in(path, std::ios::binary); in.exceptions(std::ios::failbit | std::ios::badbit);
    if (!result.empty()) in.read(reinterpret_cast<char*>(result.data()), static_cast<std::streamsize>(length));
    return result;
}
std::string Sha(const unsigned char* data, std::size_t size) {
    Need(size <= std::numeric_limits<ULONG>::max(), "SHA input bound");
    BCRYPT_ALG_HANDLE algorithm{};
    Need(BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) >= 0, "SHA provider");
    struct CloseAlgorithm { BCRYPT_ALG_HANDLE h; ~CloseAlgorithm() { BCryptCloseAlgorithmProvider(h, 0); } } closer{algorithm};
    std::array<unsigned char, 32> digest{};
    Need(BCryptHash(algorithm, nullptr, 0, const_cast<PUCHAR>(data), static_cast<ULONG>(size),
                    digest.data(), static_cast<ULONG>(digest.size())) >= 0, "SHA digest");
    return BytesHex(digest.data(), digest.size());
}
std::string Sha(const std::vector<unsigned char>& bytes) { return Sha(bytes.data(), bytes.size()); }
struct Log {
    std::ofstream stream;
    explicit Log(const fs::path& path) : stream(path, std::ios::binary) { stream.exceptions(std::ios::failbit | std::ios::badbit); }
    void Row(const std::string& fields) { stream << '{' << fields << ",\"tick_ms\":" << GetTickCount64() << "}\n"; stream.flush(); }
};
// This header is generated from both completed links and four fixed roles, sealed BEFORE
// the sampler is compiled or any product is launched. It contains only bounded
// image-owned code ranges and exact instruction boundaries; no runtime address.
struct Probe {
    DWORD offset; unsigned char size; std::array<unsigned char, 15> code;
    bool lockPrefix; unsigned char operandBytes;
};
struct Region {
    const char* name; DWORD rva; DWORD bytes; const char* sha;
    const Probe* probes; std::size_t probeCount;
};
struct Role {
    const char* name; U64 size; const char* sha; DWORD vectorSlot;
    std::array<Region, 3> regions;
};
#include "P6RuntimeAtomicityDescriptors.h"
static_assert(Roles.size() == 4);
struct Image {
    std::vector<unsigned char> bytes;
    std::array<std::vector<unsigned char>, 3> bodies;
    DWORD imageSize{};
};
Image VerifyImage(const fs::path& path, const Role& role) {
    Image image; image.bytes = ReadFileBytes(path, 16 * 1024 * 1024);
    Need(image.bytes.size() == role.size && Sha(image.bytes) == role.sha, "sealed executable identity");
    Need(image.bytes.size() >= sizeof(IMAGE_DOS_HEADER), "DOS header size");
    IMAGE_DOS_HEADER dos{}; std::memcpy(&dos, image.bytes.data(), sizeof(dos));
    Need(dos.e_magic == IMAGE_DOS_SIGNATURE && dos.e_lfanew >= 0, "DOS header");
    const std::size_t pe = static_cast<std::size_t>(dos.e_lfanew);
    Need(pe <= image.bytes.size() && sizeof(IMAGE_NT_HEADERS64) <= image.bytes.size() - pe, "PE header bound");
    IMAGE_NT_HEADERS64 nt{}; std::memcpy(&nt, image.bytes.data() + pe, sizeof(nt));
    Need(nt.Signature == IMAGE_NT_SIGNATURE && nt.FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64 &&
         nt.OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC, "x64 PE identity");
    image.imageSize = nt.OptionalHeader.SizeOfImage;
    Need(role.vectorSlot && role.vectorSlot < image.imageSize && 8 <= image.imageSize - role.vectorSlot, "PGO vector image bound");
    const std::size_t sections = pe + sizeof(DWORD) + sizeof(IMAGE_FILE_HEADER) + nt.FileHeader.SizeOfOptionalHeader;
    bool vectorFound = false;
    for (std::size_t index = 0; index != role.regions.size(); ++index) {
        const Region& region = role.regions[index]; bool found = false;
        Need(region.bytes && region.bytes <= 32768 && region.rva < image.imageSize &&
             region.bytes <= image.imageSize - region.rva, "sealed region limit");
        Need(region.probeCount && region.probeCount <= 4096, "sealed probe count");
        for (WORD i = 0; i != nt.FileHeader.NumberOfSections; ++i) {
            const std::size_t at = sections + static_cast<std::size_t>(i) * sizeof(IMAGE_SECTION_HEADER);
            Need(at <= image.bytes.size() && sizeof(IMAGE_SECTION_HEADER) <= image.bytes.size() - at, "PE section bound");
            IMAGE_SECTION_HEADER section{}; std::memcpy(&section, image.bytes.data() + at, sizeof(section));
            if (role.vectorSlot >= section.VirtualAddress && role.vectorSlot - section.VirtualAddress < section.SizeOfRawData) {
                Need(8 <= section.SizeOfRawData - (role.vectorSlot - section.VirtualAddress) &&
                     !(section.Characteristics & IMAGE_SCN_MEM_EXECUTE), "image-owned vector section");
                vectorFound = true;
            }
            if (region.rva < section.VirtualAddress || region.rva - section.VirtualAddress >= section.SizeOfRawData) continue;
            const DWORD offset = region.rva - section.VirtualAddress;
            Need(region.bytes <= section.SizeOfRawData - offset && (section.Characteristics & IMAGE_SCN_MEM_EXECUTE), "sealed code section");
            const U64 raw = U64(section.PointerToRawData) + offset;
            Need(raw <= image.bytes.size() && region.bytes <= image.bytes.size() - raw && !found, "sealed code raw bound");
            image.bodies[index].assign(image.bytes.begin() + static_cast<std::ptrdiff_t>(raw),
                                        image.bytes.begin() + static_cast<std::ptrdiff_t>(raw + region.bytes)); found = true;
        }
        Need(found && Sha(image.bodies[index]) == region.sha, "sealed whole-function bytes");
        DWORD previousEnd{};
        for (std::size_t p = 0; p != region.probeCount; ++p) {
            const Probe& probe = region.probes[p];
            Need(probe.size && probe.size <= 15 && probe.offset >= previousEnd && probe.offset < region.bytes &&
                 probe.size <= region.bytes - probe.offset, "sealed instruction bounds/order");
            Need(probe.operandBytes == 4 || probe.operandBytes == 8, "sealed memory increment operand width");
            Need(std::memcmp(image.bodies[index].data() + probe.offset, probe.code.data(), probe.size) == 0,
                 "sealed instruction bytes");
            previousEnd = probe.offset + probe.size;
        }
    }
    Need(vectorFound, "sealed vector section found");
    return image;
}
std::array<U64, 4> Times(HANDLE handle, bool thread) {
    FILETIME created{}, ended{}, kernel{}, user{};
    Need((thread ? GetThreadTimes(handle, &created, &ended, &kernel, &user) :
                   GetProcessTimes(handle, &created, &ended, &kernel, &user)) != FALSE, "process/thread FILETIME");
    return {FileTime(created), FileTime(ended), FileTime(kernel), FileTime(user)};
}
std::string TimesJson(const std::array<U64, 4>& values) {
    return "[" + std::to_string(values[0]) + ',' + std::to_string(values[1]) + ',' +
           std::to_string(values[2]) + ',' + std::to_string(values[3]) + ']';
}
void VerifyOwner(HANDLE process, DWORD pid, U64 creation) {
    Need(GetProcessId(process) == pid && Times(process, false)[0] == creation, "inherited creation-handle identity");
}
std::wstring ProcessPath(HANDLE process) {
    std::wstring path(32768, L'\0'); DWORD n = static_cast<DWORD>(path.size());
    Need(QueryFullProcessImageNameW(process, 0, path.data(), &n) != FALSE, "owned process image path");
    path.resize(n); return path;
}
struct Module { U64 base; DWORD size; std::wstring path, name; };
std::vector<Module> Modules(HANDLE process, HANDLE stop, DWORD pid, U64 creation, U64 due, U64 started,
                            unsigned slot, unsigned& selectedAttempt, Log& log);
std::string ModuleJson(const Module& module) {
    return "{\"base\":" + Quote(Hex(module.base)) + ",\"size\":" + std::to_string(module.size) +
           ",\"path\":" + Quote(module.path) + ",\"name\":" + Quote(module.name) + '}';
}
std::string FileIdentity(const fs::path& path, bool versionRequired) {
    const auto bytes = ReadFileBytes(path, 64 * 1024 * 1024);
    std::string result = "\"path\":" + Quote(path.wstring()) + ",\"bytes\":" + std::to_string(bytes.size()) +
                         ",\"sha256\":" + Quote(Sha(bytes));
    DWORD ignored{}; const DWORD size = GetFileVersionInfoSizeW(path.c_str(), &ignored);
    const DWORD sizeError = size ? 0 : GetLastError();
    if (!size) { Need(!versionRequired, "loaded runtime version resource"); return result + ",\"version_error\":" + std::to_string(sizeError); }
    std::vector<unsigned char> data(size);
    Need(GetFileVersionInfoW(path.c_str(), 0, size, data.data()) != FALSE, "version resource");
    VS_FIXEDFILEINFO* fixed{}; UINT length{};
    Need(VerQueryValueW(data.data(), L"\\", reinterpret_cast<void**>(&fixed), &length) &&
         length >= sizeof(VS_FIXEDFILEINFO) && fixed->dwSignature == 0xfeef04bd, "fixed version resource");
    auto version = [](DWORD high, DWORD low) { return "[" + std::to_string(HIWORD(high)) + ',' +
        std::to_string(LOWORD(high)) + ',' + std::to_string(HIWORD(low)) + ',' + std::to_string(LOWORD(low)) + ']'; };
    return result + ",\"file_version\":" + version(fixed->dwFileVersionMS, fixed->dwFileVersionLS) +
                    ",\"product_version\":" + version(fixed->dwProductVersionMS, fixed->dwProductVersionLS);
}
void Host(Log& log) {
    SYSTEM_INFO system{}; GetNativeSystemInfo(&system);
    log.Row("\"event\":\"host\",\"pid\":" + std::to_string(GetCurrentProcessId()) +
        ",\"architecture\":" + std::to_string(system.wProcessorArchitecture) + ",\"processors\":" +
        std::to_string(system.dwNumberOfProcessors) + ",\"page_size\":" + std::to_string(system.dwPageSize));
    int registers[4]{}; __cpuidex(registers, 0, 0); const unsigned maximum = static_cast<unsigned>(registers[0]);
    auto leaf = [&log](unsigned number) {
        int values[4]{}; __cpuidex(values, static_cast<int>(number), 0);
        std::string row = "\"event\":\"cpuid\",\"leaf\":" + std::to_string(number) + ",\"subleaf\":0,\"registers\":[";
        for (int i = 0; i != 4; ++i) { if (i) row += ','; row += std::to_string(static_cast<unsigned>(values[i])); }
        log.Row(row + ']');
    };
    leaf(0); if (maximum >= 1) {
        leaf(1); __cpuidex(registers, 1, 0);
        if ((static_cast<unsigned>(registers[2]) & 0x80000000u) != 0) leaf(0x40000000u);
    }
    if (maximum >= 7) leaf(7);
    __cpuidex(registers, static_cast<int>(0x80000000u), 0);
    const unsigned extended = static_cast<unsigned>(registers[0]); leaf(0x80000000u);
    for (unsigned number = 0x80000002u; number <= 0x80000004u && number <= extended; ++number) leaf(number);
}
bool ExactRead(HANDLE process, U64 address, void* buffer, SIZE_T bytes, DWORD& error) noexcept {
    SIZE_T done{}; const BOOL okay = ReadProcessMemory(process, reinterpret_cast<const void*>(address), buffer, bytes, &done);
    error = okay && done == bytes ? 0 : (okay ? ERROR_PARTIAL_COPY : GetLastError());
    return error == 0;
}
struct Gate {
    const char* reason{}; U64 tick{}; DWORD error{};
};
Gate SamplingGate(HANDLE process, HANDLE stop, U64 due, U64 started) noexcept {
    const DWORD alive = WaitForSingleObject(process, 0);
    if (alive != WAIT_TIMEOUT) {
        const DWORD error = alive == WAIT_OBJECT_0 ? 0 : GetLastError();
        return {alive == WAIT_OBJECT_0 ? "target_exit" : "process_wait_error", GetTickCount64(), error};
    }
    const DWORD stopped = WaitForSingleObject(stop, 0);
    if (stopped != WAIT_TIMEOUT) {
        const DWORD error = stopped == WAIT_OBJECT_0 ? 0 : GetLastError();
        return {stopped == WAIT_OBJECT_0 ? "owner_stop" : "stop_wait_error", GetTickCount64(), error};
    }
    const U64 now = GetTickCount64();
    if (now >= started + 60000) return {"fixed_budget", now, 0};
    if (now >= due + 1000) return {"slot_expired", now, 0};
    return {nullptr, now, 0};
}
struct EndSlot { Gate gate; const char* phase; DWORD threadId{}; };
void RequireSlot(HANDLE process, HANDLE stop, U64 due, U64 started, const char* phase, DWORD threadId = 0) {
    const Gate gate = SamplingGate(process, stop, due, started);
    if (gate.reason) throw EndSlot{gate, phase, threadId};
}
void SnapshotSkipped(Log& log, unsigned slot, unsigned attempt, DWORD pid, U64 creation,
                     U64 due, U64 started, const Gate& gate) {
    log.Row("\"event\":\"module_snapshot_skipped\",\"slot\":" + std::to_string(slot) +
        ",\"attempt\":" + std::to_string(attempt) + ",\"called\":false,\"flags\":" +
        std::to_string(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32) + ",\"pid\":" + std::to_string(pid) +
        ",\"creation_filetime\":" + std::to_string(creation) + ",\"due_tick_ms\":" + std::to_string(due) +
        ",\"slot_end_tick_ms\":" + std::to_string(due + 1000) + ",\"budget_end_tick_ms\":" +
        std::to_string(started + 60000) + ",\"phase\":\"before_modules\",\"reason\":" +
        Quote(std::string(gate.reason)) + ",\"gate_tick_ms\":" + std::to_string(gate.tick) +
        ",\"gate_error\":" + std::to_string(gate.error));
}
std::vector<Module> Modules(HANDLE process, HANDLE stop, DWORD pid, U64 creation, U64 due, U64 started,
                            unsigned slot, unsigned& selectedAttempt, Log& log) {
    selectedAttempt = 0;
    for (unsigned attempt = 1; attempt <= 2; ++attempt) {
        Gate gate = SamplingGate(process, stop, due, started);
        if (gate.reason) {
            SnapshotSkipped(log, slot, attempt, pid, creation, due, started, gate);
            throw EndSlot{gate, "before_modules"};
        }
        const U64 ownerBegin = GetTickCount64();
        const DWORD ownerPid = GetProcessId(process);
        const U64 ownerCreation = Times(process, false)[0];
        const U64 ownerEnd = GetTickCount64();
        Need(ownerPid == pid && ownerCreation == creation, "module snapshot creation-handle identity");
        // Identity reads and any previous attempt's logging may consume this
        // original slot. Recheck process, stop and both deadlines immediately.
        gate = SamplingGate(process, stop, due, started);
        if (gate.reason) {
            SnapshotSkipped(log, slot, attempt, pid, creation, due, started, gate);
            throw EndSlot{gate, "before_modules"};
        }
        const U64 begin = GetTickCount64();
        if (begin >= started + 60000 || begin >= due + 1000) {
            gate = {begin >= started + 60000 ? "fixed_budget" : "slot_expired", begin, 0};
            SnapshotSkipped(log, slot, attempt, pid, creation, due, started, gate);
            throw EndSlot{gate, "before_modules"};
        }
        // No allocation, logging or sleep between the fresh gate and this call.
        Handle snapshot(CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid));
        const bool success = snapshot.value != INVALID_HANDLE_VALUE;
        const DWORD error = success ? 0 : GetLastError();
        const U64 end = GetTickCount64();
        log.Row("\"event\":\"module_snapshot_attempt\",\"slot\":" + std::to_string(slot) +
            ",\"attempt\":" + std::to_string(attempt) + ",\"called\":true,\"flags\":" +
            std::to_string(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32) + ",\"pid\":" + std::to_string(pid) +
            ",\"creation_filetime\":" + std::to_string(creation) + ",\"owner_pid\":" + std::to_string(ownerPid) +
            ",\"owner_creation_filetime\":" + std::to_string(ownerCreation) +
            ",\"owner_check_begin_tick\":" + std::to_string(ownerBegin) +
            ",\"owner_check_end_tick\":" + std::to_string(ownerEnd) + ",\"gate_tick_ms\":" +
            std::to_string(gate.tick) + ",\"process_alive\":true,\"stop_clear\":true,\"due_tick_ms\":" +
            std::to_string(due) + ",\"slot_end_tick_ms\":" + std::to_string(due + 1000) +
            ",\"budget_end_tick_ms\":" + std::to_string(started + 60000) + ",\"call_begin_tick\":" +
            std::to_string(begin) + ",\"call_end_tick\":" + std::to_string(end) + ",\"success\":" +
            (success ? "true" : "false") + ",\"win32_error\":" + std::to_string(error) +
            ",\"snapshot_handle\":" + Quote(Hex(reinterpret_cast<U64>(snapshot.value))));
        if (!success) {
            if (attempt == 1 && error == ERROR_BAD_LENGTH) continue;
            throw std::runtime_error("module snapshot (Win32 " + std::to_string(error) + ")");
        }
        RequireSlot(process, stop, due, started, "before_modules");
        MODULEENTRY32W row{}; row.dwSize = sizeof(row);
        // A successful snapshot gets exactly one enumeration; First/Next errors
        // never cause a second snapshot or a repeated enumeration operation.
        Need(Module32FirstW(snapshot.value, &row) != FALSE, "first module");
        std::vector<Module> result;
        do { result.push_back({reinterpret_cast<U64>(row.modBaseAddr), row.modBaseSize, row.szExePath, row.szModule}); }
        while (Module32NextW(snapshot.value, &row));
        Need(GetLastError() == ERROR_NO_MORE_FILES, "module enumeration");
        selectedAttempt = attempt;
        return result;
    }
    throw std::runtime_error("module snapshot fixed attempt bound");
}
struct CodeHit {
    bool present{}; unsigned region{}, probe{}; DWORD error{};
    std::array<unsigned char, 15> bytes{};
};
struct ThreadSample {
    DWORD tid{}, owner{}, suspend{MAXDWORD}, resume{MAXDWORD}, suspendError{}, contextError{}, resumeError{};
    bool contextOkay{};
    U64 begin{}, end{}, threadCreation{};
    alignas(CONTEXT) CONTEXT context{};
    CodeHit start, post; Gate skipped;
};
// There is no allocation, JSON output, module query, target lock acquisition,
// or throwing operation between SuspendThread and its paired ResumeThread.
struct Suspension {
    HANDLE thread; ThreadSample& row; bool active{};
    Suspension(HANDLE h, ThreadSample& result, U64 slotEnd, U64 budgetEnd) noexcept : thread(h), row(result) {
        row.begin = GetTickCount64();
        if (row.begin >= budgetEnd || row.begin >= slotEnd) {
            row.skipped = {row.begin >= budgetEnd ? "fixed_budget" : "slot_expired", row.begin, 0};
            row.end = row.begin; return;
        }
        row.suspend = SuspendThread(thread);
        if (row.suspend == MAXDWORD) row.suspendError = GetLastError(); else active = true;
    }
    void Resume() noexcept {
        if (!active) return;
        row.resume = ResumeThread(thread); row.resumeError = row.resume == MAXDWORD ? GetLastError() : 0;
        active = false; row.end = GetTickCount64();
    }
    ~Suspension() { Resume(); }
};
void Capture(HANDLE process, HANDLE stop, HANDLE thread, U64 imageBase, const Role& role,
             U64 due, U64 started, ThreadSample& row) noexcept {
    row.skipped = SamplingGate(process, stop, due, started);
    if (row.skipped.reason) return;
    Suspension suspended(thread, row, due + 1000, started + 60000);
    if (!suspended.active) { row.end = GetTickCount64(); return; }
    row.context.ContextFlags = CONTEXT_CONTROL | CONTEXT_INTEGER;
    row.contextOkay = GetThreadContext(thread, &row.context) != FALSE;
    if (!row.contextOkay) row.contextError = GetLastError();
    if (row.contextOkay) {
        for (unsigned index = 0; index != role.regions.size(); ++index) {
            const Region& region = role.regions[index];
            if (row.context.Rip < imageBase + region.rva || row.context.Rip - imageBase - region.rva >= region.bytes) continue;
            const DWORD at = static_cast<DWORD>(row.context.Rip - imageBase - region.rva);
            for (unsigned p = 0; p != region.probeCount; ++p) {
                const Probe& probe = region.probes[p];
                auto read = [&](CodeHit& hit) noexcept {
                    hit.present = true; hit.region = index; hit.probe = p;
                    ExactRead(process, imageBase + region.rva + probe.offset, hit.bytes.data(), probe.size, hit.error);
                };
                if (at == probe.offset) read(row.start);
                if (at == probe.offset + probe.size) read(row.post);
            }
        }
    }
    suspended.Resume();
}
void CriticalResumeFailure(HANDLE process, const fs::path& path) noexcept {
    // The Python owner observes this marker and terminates/joins the target
    // before it can terminate this sampler. If the owner dies, its existing
    // desktop Job Object terminates BOTH processes. Never exit while a live
    // target might still carry our suspension count.
    Handle file(CreateFileW(path.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr));
    if (file.value != INVALID_HANDLE_VALUE) {
        constexpr char message[] = "{\"status\":\"RESUME_UNPROVED\",\"target_must_join_before_sampler\":true}\n";
        DWORD written{}; WriteFile(file.value, message, sizeof(message) - 1, &written, nullptr); FlushFileBuffers(file.value);
    }
    WaitForSingleObject(process, INFINITE);
}
std::string CodeHitJson(const CodeHit& hit, const Role& role) {
    if (!hit.present) return "null";
    const Region& region = role.regions[hit.region]; const Probe& probe = region.probes[hit.probe];
    return "{\"region\":" + std::to_string(hit.region) + ",\"probe\":" + std::to_string(hit.probe) +
        ",\"rva\":" + std::to_string(region.rva + probe.offset) + ",\"bytes\":" +
        Quote(BytesHex(hit.bytes.data(), probe.size)) + ",\"read_error\":" + std::to_string(hit.error) +
        ",\"matches_sealed_instruction\":" + ((hit.error == 0 && std::memcmp(hit.bytes.data(), probe.code.data(), probe.size) == 0) ? "true" : "false") +
        ",\"sealed_lock_prefix\":" + (probe.lockPrefix ? "true" : "false") +
        ",\"sealed_operand_bytes\":" + std::to_string(probe.operandBytes) +
        ",\"classification\":\"decoded_memory_increment_candidate\",\"counter_semantics_proved\":false," +
        "\"execution_proved\":false,\"counter_memory_read\":false}";
}
std::string Registers(const CONTEXT& c) {
    const std::array<std::pair<const char*, U64>, 17> registers{{
        {"rax",c.Rax},{"rbx",c.Rbx},{"rcx",c.Rcx},{"rdx",c.Rdx},{"rsi",c.Rsi},{"rdi",c.Rdi},{"rbp",c.Rbp},{"rsp",c.Rsp},
        {"r8",c.R8},{"r9",c.R9},{"r10",c.R10},{"r11",c.R11},{"r12",c.R12},{"r13",c.R13},{"r14",c.R14},{"r15",c.R15},{"rip",c.Rip}
    }};
    std::string text = "{";
    for (std::size_t i = 0; i != registers.size(); ++i) {
        if (i) text += ','; text += Quote(std::string(registers[i].first)) + ':' + Quote(Hex(registers[i].second));
    }
    return text + '}';
}
std::string ThreadJson(const ThreadSample& row, const std::array<U64, 4>& times, const std::vector<Module>& modules, const Role& role) {
    std::string located = "null";
    if (row.contextOkay) for (const auto& module : modules) if (row.context.Rip >= module.base && row.context.Rip - module.base < module.size) {
        located = "{\"name\":" + Quote(module.name) + ",\"rva\":" + Quote(Hex(row.context.Rip - module.base)) + '}'; break;
    }
    return "\"event\":\"thread\",\"tid\":" + std::to_string(row.tid) + ",\"owner_pid\":" + std::to_string(row.owner) +
        ",\"creation_filetime\":" + std::to_string(row.threadCreation) + ",\"times\":" + TimesJson(times) + ",\"exit_time_valid\":false" +
        ",\"suspend_previous\":" + std::to_string(row.suspend) + ",\"resume_previous\":" + std::to_string(row.resume) +
        ",\"suspend_error\":" + std::to_string(row.suspendError) + ",\"context_error\":" + std::to_string(row.contextError) +
        ",\"resume_error\":" + std::to_string(row.resumeError) + ",\"pause_begin_tick\":" + std::to_string(row.begin) +
        ",\"pause_end_tick\":" + std::to_string(row.end) + ",\"context_okay\":" + (row.contextOkay ? "true" : "false") +
        ",\"rip\":" + Quote(Hex(row.context.Rip)) + ",\"rsp\":" + Quote(Hex(row.context.Rsp)) +
        ",\"r12\":" + Quote(Hex(row.context.R12)) + ",\"context_flags\":" + std::to_string(row.context.ContextFlags) +
        ",\"registers\":" + Registers(row.context) + ",\"module\":" + located +
        ",\"known_instruction_start\":" + CodeHitJson(row.start, role) +
        ",\"known_post_instruction_pc\":" + CodeHitJson(row.post, role);
}
U64 Number(const wchar_t* text) {
    wchar_t* end{}; const auto value = _wcstoui64(text, &end, 10);
    Need(end != text && *end == L'\0', "numeric argument"); return value;
}
int Execute(int argc, wchar_t** argv) {
    Need(argc == 9, "usage: role inherited-process pid creation start-tick inherited-stop exact-exe output");
    const U64 index = Number(argv[1]); Need(index < Roles.size(), "fixed role"); const Role& role = Roles[static_cast<std::size_t>(index)];
    Handle process(reinterpret_cast<HANDLE>(Number(argv[2]))), stop(reinterpret_cast<HANDLE>(Number(argv[6])));
    const U64 pidNumber = Number(argv[3]); Need(pidNumber > 0 && pidNumber <= MAXDWORD, "pid range");
    const DWORD pid = static_cast<DWORD>(pidNumber); const U64 creation = Number(argv[4]), started = Number(argv[5]);
    const fs::path exe = fs::absolute(argv[7]), out = fs::absolute(argv[8]);
    Need(fs::is_directory(out) && fs::is_empty(out), "fresh sampler directory");
    const fs::path critical = out / L"resume-unproved.json";
    Log log(out / L"samples.jsonl"); Host(log);
    VerifyOwner(process.value, pid, creation);
    Need(WaitForSingleObject(process.value, 0) == WAIT_TIMEOUT, "new owned process is alive");
    Need(_wcsicmp(ProcessPath(process.value).c_str(), exe.c_str()) == 0, "exact owned image path");
    const Image image = VerifyImage(exe, role);
    log.Row("\"event\":\"identity\",\"role\":" + Quote(std::string(role.name)) + ",\"pid\":" + std::to_string(pid) +
        ",\"creation_filetime\":" + std::to_string(creation) + ",\"start_tick_ms\":" + std::to_string(started) +
        ",\"context_size\":" + std::to_string(sizeof(CONTEXT)) + ",\"context_alignment\":" + std::to_string(alignof(CONTEXT)) +
        ",\"descriptor_sha256\":" + Quote(std::string(DescriptorSha256)) + ",\"region_count\":3" +
        ",\"image\":{" + FileIdentity(exe, true) + "}");
    unsigned errors = 0, sampled = 0, missed = 0, partial = 0; bool runtimeSeen = false; std::string ending = "fixed_budget";
    for (unsigned slot = 0; slot != 60; ++slot) {
        const U64 due = started + U64(slot) * 1000;
        HANDLE waits[]{process.value, stop.value};
        U64 now = GetTickCount64();
        if (now < due) {
            const DWORD wait = WaitForMultipleObjects(2, waits, FALSE, static_cast<DWORD>(due - now));
            if (wait == WAIT_OBJECT_0 || wait == WAIT_OBJECT_0 + 1) { ending = wait == WAIT_OBJECT_0 ? "target_exit" : "owner_stop"; break; }
            Need(wait == WAIT_TIMEOUT, "sample wait");
        }
        if (WaitForSingleObject(process.value, 0) == WAIT_OBJECT_0) { ending = "target_exit"; break; }
        if (WaitForSingleObject(stop.value, 0) == WAIT_OBJECT_0) { ending = "owner_stop"; break; }
        now = GetTickCount64();
        if (now >= due + 1000) { ++missed; log.Row("\"event\":\"missed_slot\",\"slot\":" + std::to_string(slot) + ",\"due_tick_ms\":" + std::to_string(due)); continue; }
        VerifyOwner(process.value, pid, creation);
        log.Row("\"event\":\"slot\",\"slot\":" + std::to_string(slot) + ",\"due_tick_ms\":" + std::to_string(due) +
                ",\"process_exit_time_valid\":false,\"process_times\":" + TimesJson(Times(process.value, false)));
        unsigned completedRegions = 0, completedThreads = 0, snapshotAttempt = 0; bool vectorRead = false;
        try {
            RequireSlot(process.value, stop.value, due, started, "before_modules");
            const auto modules = Modules(process.value, stop.value, pid, creation, due, started, slot, snapshotAttempt, log);
            U64 base{};
            for (const auto& module : modules) {
                log.Row("\"event\":\"module\",\"slot\":" + std::to_string(slot) +
                        ",\"snapshot_attempt\":" + std::to_string(snapshotAttempt) + ",\"module\":" + ModuleJson(module));
                if (_wcsicmp(module.path.c_str(), exe.c_str()) == 0) { Need(!base && module.size == image.imageSize, "main module identity"); base = module.base; }
                if (_wcsicmp(module.name.c_str(), L"pgort140.dll") == 0 && !runtimeSeen) {
                    log.Row("\"event\":\"loaded_runtime\",\"slot\":" + std::to_string(slot) + ",\"module\":" + ModuleJson(module) +
                            ",\"snapshot_attempt\":" + std::to_string(snapshotAttempt) +
                            ",\"file\":{" + FileIdentity(module.path, true) + "}"); runtimeSeen = true;
                }
            }
            Need(base != 0 && base <= std::numeric_limits<U64>::max() - image.imageSize, "mapped image bound");
            DWORD readError{};
            for (std::size_t regionIndex = 0; regionIndex != role.regions.size(); ++regionIndex) {
                const Region& region = role.regions[regionIndex]; std::vector<unsigned char> live(region.bytes);
                RequireSlot(process.value, stop.value, due, started, "before_live_code");
                const U64 readBegin = GetTickCount64();
                Need(ExactRead(process.value, base + region.rva, live.data(), live.size(), readError), "bounded sealed live code read");
                const U64 readEnd = GetTickCount64();
                const auto rawName = "live-" + std::string(region.name) + '-' + std::to_string(slot) + ".bin";
                { std::ofstream bytes(out / rawName, std::ios::binary); bytes.exceptions(std::ios::failbit | std::ios::badbit);
                  bytes.write(reinterpret_cast<const char*>(live.data()), static_cast<std::streamsize>(live.size())); }
                log.Row("\"event\":\"live_code\",\"slot\":" + std::to_string(slot) + ",\"region\":" + std::to_string(regionIndex) +
                    ",\"path\":" + Quote(rawName) + ",\"rva\":" + std::to_string(region.rva) +
                    ",\"bytes\":" + std::to_string(live.size()) + ",\"sha256\":" + Quote(Sha(live)) +
                    ",\"matches_static\":" + (live == image.bodies[regionIndex] ? "true" : "false") +
                    ",\"read_begin_tick\":" + std::to_string(readBegin) + ",\"read_end_tick\":" + std::to_string(readEnd));
                ++completedRegions;
            }
            if (role.vectorSlot) {
                RequireSlot(process.value, stop.value, due, started, "before_vector");
                const U64 readBegin = GetTickCount64();
                U64 pointer{}; Need(ExactRead(process.value, base + role.vectorSlot, &pointer, sizeof(pointer), readError), "bounded PGO vector slot read");
                const U64 readEnd = GetTickCount64();
                log.Row("\"event\":\"profile_vector_slot\",\"slot\":" + std::to_string(slot) + ",\"rva\":" +
                        std::to_string(role.vectorSlot) + ",\"pointer\":" + Quote(Hex(pointer)) +
                        ",\"bytes\":" + Quote(BytesHex(reinterpret_cast<const unsigned char*>(&pointer), sizeof(pointer))) +
                        ",\"counter_memory_read\":false,\"dynamic_target_read\":false" +
                        ",\"read_begin_tick\":" + std::to_string(readBegin) + ",\"read_end_tick\":" + std::to_string(readEnd));
                vectorRead = true;
            }
            RequireSlot(process.value, stop.value, due, started, "before_threads");
            Handle threads(CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)); Need(threads.value != INVALID_HANDLE_VALUE, "thread snapshot");
            THREADENTRY32 entry{}; entry.dwSize = sizeof(entry); Need(Thread32First(threads.value, &entry) != FALSE, "first thread");
            std::vector<DWORD> ids;
            do { if (entry.th32OwnerProcessID == pid) ids.push_back(entry.th32ThreadID); } while (Thread32Next(threads.value, &entry));
            Need(GetLastError() == ERROR_NO_MORE_FILES, "thread enumeration");
            for (const DWORD tid : ids) {
                RequireSlot(process.value, stop.value, due, started, "before_thread_open", tid);
                try {
                    VerifyOwner(process.value, pid, creation);
                    Handle thread(OpenThread(THREAD_QUERY_INFORMATION | THREAD_GET_CONTEXT | THREAD_SUSPEND_RESUME | SYNCHRONIZE, FALSE, tid));
                    Need(thread.value != nullptr, "owned thread open");
                    ThreadSample row; row.tid = tid; row.owner = GetProcessIdOfThread(thread.value);
                    Need(row.owner == pid && GetThreadId(thread.value) == tid, "owned thread identity");
                    const auto times = Times(thread.value, true); row.threadCreation = times[0];
                    Need(times[0] >= creation && WaitForSingleObject(thread.value, 0) == WAIT_TIMEOUT, "owned live thread creation");
                    Capture(process.value, stop.value, thread.value, base, role, due, started, row);
                    if (row.skipped.reason) throw EndSlot{row.skipped, "before_context", tid};
                    const bool balanced = row.suspend == MAXDWORD || row.resume == row.suspend + 1;
                    if (!balanced) CriticalResumeFailure(process.value, critical);
                    log.Row(ThreadJson(row, times, modules, role) + ",\"slot\":" + std::to_string(slot));
                    ++completedThreads;
                    if (row.suspendError || row.contextError || row.resumeError || row.start.error || row.post.error || !balanced || row.suspend != 0) ++errors;
                } catch (const std::exception& error) {
                    ++errors; log.Row("\"event\":\"thread_error\",\"slot\":" + std::to_string(slot) + ",\"tid\":" +
                                     std::to_string(tid) + ",\"error\":" + Quote(std::string(error.what())));
                }
            }
            ++sampled;
            log.Row("\"event\":\"slot_complete\",\"slot\":" + std::to_string(slot) +
                    ",\"completed_regions\":" + std::to_string(completedRegions) +
                    ",\"completed_threads\":" + std::to_string(completedThreads) + ",\"vector_read\":" + (vectorRead ? "true" : "false"));
        } catch (const EndSlot& ended) {
            ++partial;
            if (ended.gate.error || std::strstr(ended.gate.reason, "_error")) ++errors;
            log.Row("\"event\":\"partial_slot\",\"slot\":" + std::to_string(slot) +
                ",\"thread_id\":" + std::to_string(ended.threadId) + ",\"phase\":" + Quote(std::string(ended.phase)) + ",\"reason\":" + Quote(std::string(ended.gate.reason)) +
                ",\"gate_tick_ms\":" + std::to_string(ended.gate.tick) + ",\"gate_error\":" + std::to_string(ended.gate.error) +
                ",\"completed_regions\":" + std::to_string(completedRegions) + ",\"completed_threads\":" +
                std::to_string(completedThreads) + ",\"vector_read\":" + (vectorRead ? "true" : "false"));
            if (std::strcmp(ended.gate.reason, "slot_expired") != 0) { ending = ended.gate.reason; break; }
        } catch (const std::exception& error) {
            ++errors; log.Row("\"event\":\"slot_error\",\"slot\":" + std::to_string(slot) + ",\"error\":" + Quote(std::string(error.what())));
        }
    }
    VerifyOwner(process.value, pid, creation);
    if ((role.vectorSlot != 0) != runtimeSeen) ++errors;
    const bool processEnded = WaitForSingleObject(process.value, 0) == WAIT_OBJECT_0;
    log.Row("\"event\":\"finished\",\"status\":\"DIAGNOSTIC_ONLY\",\"acceptance\":\"UNRESOLVED\",\"release_ready\":false,"
        "\"ending\":" + Quote(ending) + ",\"sampled_slots\":" + std::to_string(sampled) + ",\"missed_slots\":" +
        std::to_string(missed) + ",\"partial_slots\":" + std::to_string(partial) + ",\"errors\":" + std::to_string(errors) + ",\"runtime_seen\":" + (runtimeSeen ? "true" : "false") +
        ",\"process_exit_time_valid\":" + std::string(processEnded ? "true" : "false") +
        ",\"process_times\":" + TimesJson(Times(process.value, false)));
    return errors ? 2 : 0;
}
} // namespace
int wmain(int argc, wchar_t** argv) {
    try { return Execute(argc, argv); }
    catch (const std::exception& error) { const std::string text = std::string("Runtime/atomicity sampler failed: ") + error.what() + '\n';
        DWORD written{}; WriteFile(GetStdHandle(STD_ERROR_HANDLE), text.data(), static_cast<DWORD>(text.size()), &written, nullptr); return 3; }
}
