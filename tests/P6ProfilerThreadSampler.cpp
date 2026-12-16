// Bounded read-only diagnostic for three pinned, child-owned x64 executables.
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
#include <vector>
#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "version.lib")

#if !defined(_M_X64)
#error This fixed retained-executable diagnostic is x64 only.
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
struct Role {
    const char* name; U64 size; const char* sha; DWORD carve; DWORD bytes; const char* bodySha; DWORD vectorSlot; DWORD probes;
};
constexpr std::array<Role, 3> Roles{{
    {"historical-instrumented", 3607040, "ec45dcde9d6b33e3d6b0d4a5ed9046d387da9530348995d6cd3dd5d6966ebf38",
     0x223e24, 12299, "3bcc567fd3bf50009a6f589c9c8b915168a3c01996e81d4503995d4e82c77f53", 0x33c4a8, 383},
    {"current-instrumented", 3609088, "11e815d1162f8b21f1b29d0ba6044cdf7facba9191ca9f226e1d5e3441817a36",
     0x223e14, 12299, "fed7f70bd3fe5ba5ca9757c7a75dc9e05338d4a84d71eec12d8bf9a4f4f9463f", 0x33c4a8, 383},
    {"current-off", 2448896, "996aa965af029544f8834fe71f23385c1744bb53a3aa4e9efb485083fefe4465",
     0xd8884, 8876, "ddef9498b52131245ce023bddd7881f610437adcd0a4bddac71555caa51ccd39", 0, 0}
}};
struct Image {
    std::vector<unsigned char> bytes, body;
    std::vector<DWORD> probes;
    DWORD imageSize{};
};
Image VerifyImage(const fs::path& path, const Role& role) {
    Image image; image.bytes = ReadFileBytes(path, 8 * 1024 * 1024);
    Need(image.bytes.size() == role.size && Sha(image.bytes) == role.sha, "pinned executable identity");
    Need(image.bytes.size() >= sizeof(IMAGE_DOS_HEADER), "DOS header size");
    IMAGE_DOS_HEADER dos{}; std::memcpy(&dos, image.bytes.data(), sizeof(dos));
    Need(dos.e_magic == IMAGE_DOS_SIGNATURE && dos.e_lfanew >= 0, "DOS header");
    const std::size_t pe = static_cast<std::size_t>(dos.e_lfanew);
    Need(pe <= image.bytes.size() && sizeof(IMAGE_NT_HEADERS64) <= image.bytes.size() - pe, "PE header bound");
    IMAGE_NT_HEADERS64 nt{}; std::memcpy(&nt, image.bytes.data() + pe, sizeof(nt));
    Need(nt.Signature == IMAGE_NT_SIGNATURE && nt.FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64 &&
         nt.OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC, "x64 PE identity");
    image.imageSize = nt.OptionalHeader.SizeOfImage;
    Need(role.carve < image.imageSize && role.bytes <= image.imageSize - role.carve, "CarveFile image bound");
    Need(!role.vectorSlot || (role.vectorSlot < image.imageSize && 8 <= image.imageSize - role.vectorSlot), "PGO vector image bound");
    const std::size_t sections = pe + sizeof(DWORD) + sizeof(IMAGE_FILE_HEADER) + nt.FileHeader.SizeOfOptionalHeader;
    bool found = false;
    for (WORD i = 0; i != nt.FileHeader.NumberOfSections; ++i) {
        const std::size_t at = sections + static_cast<std::size_t>(i) * sizeof(IMAGE_SECTION_HEADER);
        Need(at <= image.bytes.size() && sizeof(IMAGE_SECTION_HEADER) <= image.bytes.size() - at, "PE section bound");
        IMAGE_SECTION_HEADER section{}; std::memcpy(&section, image.bytes.data() + at, sizeof(section));
        if (role.carve < section.VirtualAddress || role.carve - section.VirtualAddress >= section.SizeOfRawData) continue;
        const DWORD offset = role.carve - section.VirtualAddress;
        Need(role.bytes <= section.SizeOfRawData - offset && (section.Characteristics & IMAGE_SCN_MEM_EXECUTE), "CarveFile section");
        const U64 raw = U64(section.PointerToRawData) + offset;
        Need(raw <= image.bytes.size() && role.bytes <= image.bytes.size() - raw && !found, "CarveFile raw bound");
        image.body.assign(image.bytes.begin() + static_cast<std::ptrdiff_t>(raw),
                          image.bytes.begin() + static_cast<std::ptrdiff_t>(raw + role.bytes)); found = true;
    }
    Need(found && Sha(image.body) == role.bodySha, "pinned CarveFile bytes");
    const unsigned char prefix[]{0xf0, 0x49, 0xff, 0x84, 0x24};
    if (role.probes) {
        for (DWORD at = 0; at + 9 <= role.bytes; ++at)
            if (std::memcmp(image.body.data() + at, prefix, sizeof(prefix)) == 0) image.probes.push_back(at);
    }
    Need(image.probes.size() == role.probes, "source-bound probe count");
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
std::vector<Module> Modules(DWORD pid) {
    Handle snapshot(CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid));
    Need(snapshot.value != INVALID_HANDLE_VALUE, "module snapshot");
    MODULEENTRY32W row{}; row.dwSize = sizeof(row);
    Need(Module32FirstW(snapshot.value, &row) != FALSE, "first module");
    std::vector<Module> result;
    do { result.push_back({reinterpret_cast<U64>(row.modBaseAddr), row.modBaseSize, row.szExePath, row.szModule}); }
    while (Module32NextW(snapshot.value, &row));
    Need(GetLastError() == ERROR_NO_MORE_FILES, "module enumeration");
    return result;
}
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
struct ThreadSample {
    DWORD tid{}, owner{}, suspend{MAXDWORD}, resume{MAXDWORD}, suspendError{}, contextError{}, resumeError{}, probeError{};
    bool contextOkay{}, probePresent{};
    U64 begin{}, end{}, threadCreation{};
    alignas(CONTEXT) CONTEXT context{};
    std::array<unsigned char, 9> probe{};
};
// There is no allocation, JSON output, module query, target lock acquisition,
// or throwing operation between SuspendThread and its paired ResumeThread.
struct Suspension {
    HANDLE thread; ThreadSample& row; bool active{};
    Suspension(HANDLE h, ThreadSample& result) noexcept : thread(h), row(result) {
        row.begin = GetTickCount64(); row.suspend = SuspendThread(thread);
        if (row.suspend == MAXDWORD) row.suspendError = GetLastError(); else active = true;
    }
    void Resume() noexcept {
        if (!active) return;
        row.resume = ResumeThread(thread); row.resumeError = row.resume == MAXDWORD ? GetLastError() : 0;
        active = false; row.end = GetTickCount64();
    }
    ~Suspension() { Resume(); }
};
void Capture(HANDLE process, HANDLE thread, U64 imageBase, const Image& image, const Role& role, ThreadSample& row) noexcept {
    Suspension suspended(thread, row);
    if (!suspended.active) { row.end = GetTickCount64(); return; }
    row.context.ContextFlags = CONTEXT_CONTROL | CONTEXT_INTEGER;
    row.contextOkay = GetThreadContext(thread, &row.context) != FALSE;
    if (!row.contextOkay) row.contextError = GetLastError();
    if (row.contextOkay && row.context.Rip >= imageBase + role.carve &&
        row.context.Rip - imageBase - role.carve < role.bytes) {
        const DWORD at = static_cast<DWORD>(row.context.Rip - imageBase - role.carve);
        if (std::binary_search(image.probes.begin(), image.probes.end(), at)) {
            row.probePresent = true;
            ExactRead(process, row.context.Rip, row.probe.data(), row.probe.size(), row.probeError);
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
std::string Alignment(const ThreadSample& row) {
    if (!row.probePresent || row.probeError) return "null";
    const auto& b = row.probe;
    if (b[0] != 0xf0 || (b[1] != 0x49 && b[1] != 0x41) || b[2] != 0xff || b[3] != 0x84 || b[4] != 0x24) return "null";
    std::int32_t displacement{}; std::memcpy(&displacement, b.data() + 5, sizeof(displacement));
    const U64 base = row.context.R12;
    if ((displacement < 0 && base < static_cast<U64>(-static_cast<std::int64_t>(displacement))) ||
        (displacement >= 0 && base > std::numeric_limits<U64>::max() - static_cast<U64>(displacement))) return "null";
    const U64 address = displacement < 0 ? base - static_cast<U64>(-static_cast<std::int64_t>(displacement)) :
                                          base + static_cast<U64>(displacement);
    const unsigned width = b[1] == 0x49 ? 8u : 4u;
    return "{\"width\":" + std::to_string(width) + ",\"displacement\":" + std::to_string(displacement) +
           ",\"address\":" + Quote(Hex(address)) + ",\"mod8\":" + std::to_string(address % 8) +
           ",\"mod64\":" + std::to_string(address % 64) + ",\"crosses_64_byte_line\":" +
           (address % 64 + width > 64 ? "true" : "false") + ",\"counter_memory_read\":false}";
}
std::string ThreadJson(const ThreadSample& row, const std::array<U64, 4>& times, const std::vector<Module>& modules) {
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
        ",\"module\":" + located + ",\"probe_present\":" + (row.probePresent ? "true" : "false") +
        ",\"probe_error\":" + std::to_string(row.probeError) + ",\"probe_bytes\":" + Quote(BytesHex(row.probe.data(), row.probe.size())) +
        ",\"alignment_at_known_live_instruction\":" + Alignment(row);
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
        ",\"carve_rva\":" + std::to_string(role.carve) + ",\"carve_bytes\":" + std::to_string(role.bytes) +
        ",\"probe_count\":" + std::to_string(image.probes.size()) + ",\"image\":{" + FileIdentity(exe, true) + "}");
    unsigned errors = 0, sampled = 0, missed = 0; bool runtimeSeen = false; std::string ending = "fixed_budget";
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
        try {
            const auto modules = Modules(pid);
            U64 base{};
            for (const auto& module : modules) {
                log.Row("\"event\":\"module\",\"slot\":" + std::to_string(slot) + ",\"module\":" + ModuleJson(module));
                if (_wcsicmp(module.path.c_str(), exe.c_str()) == 0) { Need(!base && module.size == image.imageSize, "main module identity"); base = module.base; }
                if (_wcsicmp(module.name.c_str(), L"pgort140.dll") == 0 && !runtimeSeen) {
                    log.Row("\"event\":\"loaded_runtime\",\"slot\":" + std::to_string(slot) + ",\"module\":" + ModuleJson(module) +
                            ",\"file\":{" + FileIdentity(module.path, true) + "}"); runtimeSeen = true;
                }
            }
            Need(base != 0 && base <= std::numeric_limits<U64>::max() - image.imageSize, "mapped image bound");
            std::vector<unsigned char> live(role.bytes); DWORD readError{};
            Need(ExactRead(process.value, base + role.carve, live.data(), live.size(), readError), "bounded live CarveFile read");
            const auto rawName = "live-carve-" + std::to_string(slot) + ".bin";
            { std::ofstream bytes(out / rawName, std::ios::binary); bytes.exceptions(std::ios::failbit | std::ios::badbit);
              bytes.write(reinterpret_cast<const char*>(live.data()), static_cast<std::streamsize>(live.size())); }
            log.Row("\"event\":\"live_code\",\"slot\":" + std::to_string(slot) + ",\"path\":" + Quote(rawName) +
                ",\"rva\":" + std::to_string(role.carve) + ",\"bytes\":" + std::to_string(live.size()) + ",\"sha256\":" + Quote(Sha(live)) +
                ",\"matches_static\":" + (live == image.body ? "true" : "false"));
            if (role.vectorSlot) {
                U64 pointer{}; Need(ExactRead(process.value, base + role.vectorSlot, &pointer, sizeof(pointer), readError), "bounded PGO vector slot read");
                log.Row("\"event\":\"profile_vector_slot\",\"slot\":" + std::to_string(slot) + ",\"rva\":" +
                        std::to_string(role.vectorSlot) + ",\"pointer\":" + Quote(Hex(pointer)));
            }
            Handle threads(CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)); Need(threads.value != INVALID_HANDLE_VALUE, "thread snapshot");
            THREADENTRY32 entry{}; entry.dwSize = sizeof(entry); Need(Thread32First(threads.value, &entry) != FALSE, "first thread");
            std::vector<DWORD> ids;
            do { if (entry.th32OwnerProcessID == pid) ids.push_back(entry.th32ThreadID); } while (Thread32Next(threads.value, &entry));
            Need(GetLastError() == ERROR_NO_MORE_FILES, "thread enumeration");
            for (const DWORD tid : ids) {
                if (WaitForSingleObject(process.value, 0) == WAIT_OBJECT_0) break;
                try {
                    VerifyOwner(process.value, pid, creation);
                    Handle thread(OpenThread(THREAD_QUERY_INFORMATION | THREAD_GET_CONTEXT | THREAD_SUSPEND_RESUME | SYNCHRONIZE, FALSE, tid));
                    Need(thread.value != nullptr, "owned thread open");
                    ThreadSample row; row.tid = tid; row.owner = GetProcessIdOfThread(thread.value);
                    Need(row.owner == pid && GetThreadId(thread.value) == tid, "owned thread identity");
                    const auto times = Times(thread.value, true); row.threadCreation = times[0];
                    Need(times[0] >= creation && WaitForSingleObject(thread.value, 0) == WAIT_TIMEOUT, "owned live thread creation");
                    Capture(process.value, thread.value, base, image, role, row);
                    const bool balanced = row.suspend == MAXDWORD || row.resume == row.suspend + 1;
                    if (!balanced) CriticalResumeFailure(process.value, critical);
                    log.Row(ThreadJson(row, times, modules) + ",\"slot\":" + std::to_string(slot));
                    if (row.suspendError || row.contextError || row.resumeError || row.probeError || !balanced || row.suspend != 0) ++errors;
                } catch (const std::exception& error) {
                    ++errors; log.Row("\"event\":\"thread_error\",\"slot\":" + std::to_string(slot) + ",\"tid\":" +
                                     std::to_string(tid) + ",\"error\":" + Quote(std::string(error.what())));
                }
            }
            ++sampled;
        } catch (const std::exception& error) {
            ++errors; log.Row("\"event\":\"slot_error\",\"slot\":" + std::to_string(slot) + ",\"error\":" + Quote(std::string(error.what())));
        }
    }
    VerifyOwner(process.value, pid, creation);
    if ((role.vectorSlot != 0) != runtimeSeen) ++errors;
    const bool processEnded = WaitForSingleObject(process.value, 0) == WAIT_OBJECT_0;
    log.Row("\"event\":\"finished\",\"status\":\"DIAGNOSTIC_ONLY\",\"acceptance\":\"UNRESOLVED\",\"release_ready\":false,"
        "\"ending\":" + Quote(ending) + ",\"sampled_slots\":" + std::to_string(sampled) + ",\"missed_slots\":" +
        std::to_string(missed) + ",\"errors\":" + std::to_string(errors) + ",\"runtime_seen\":" + (runtimeSeen ? "true" : "false") +
        ",\"process_exit_time_valid\":" + std::string(processEnded ? "true" : "false") +
        ",\"process_times\":" + TimesJson(Times(process.value, false)));
    return errors ? 2 : 0;
}
} // namespace
int wmain(int argc, wchar_t** argv) {
    try { return Execute(argc, argv); }
    catch (const std::exception& error) { const std::string text = std::string("Sampler failed: ") + error.what() + '\n';
        DWORD written{}; WriteFile(GetStdHandle(STD_ERROR_HANDLE), text.data(), static_cast<DWORD>(text.size()), &written, nullptr); return 3; }
}
