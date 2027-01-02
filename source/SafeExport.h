// JPEGsnoop Modern - transactional, no-overwrite streaming export.
// GPL-2.0-or-later. A recovered file becomes visible under its final name
// only after its bytes have been copied, flushed, and the writer closed.
#pragma once

#include <algorithm>
#include <atomic>
#include <functional>
#include <map>
#include <mutex>
#include <utility>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include <cstring>
#include <limits>
#include <memory>
#include <string>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <sys/types.h>
#include <unistd.h>
#endif

namespace safeexport {

// Optional diagnostics describe the first terminal failure of one CopyRange
// call. Read/write counts belong to the failing chunk at its source offset;
// other stages describe the whole range and bytes accepted by the writer.
struct Failure {
    std::string stage;
    int error = 0;
    unsigned long dosError = 0;
    unsigned long win32Error = 0;
    std::uint64_t offset = 0, requested = 0, actual = 0;
};

inline std::wstring DescribeFailure(const Failure& failure)
{
    if (failure.stage.empty()) return {};
    // The public structure may be supplied by callers: keep its stage bounded
    // and single-line without truncating any numeric diagnostic value.
    std::wstring stage;
    const std::size_t count = (std::min)(failure.stage.size(), std::size_t(48));
    stage.reserve(count + 3);
    for (std::size_t i = 0; i < count; ++i) {
        const unsigned char c = static_cast<unsigned char>(failure.stage[i]);
        stage += ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                  (c >= '0' && c <= '9') || c == '_') ? static_cast<wchar_t>(c) : L'?';
    }
    if (count != failure.stage.size()) stage += L"...";
    return L"stage=" + stage + L" errno=" + std::to_wstring(failure.error) +
        L" dos=" + std::to_wstring(failure.dosError) +
        L" Win32=" + std::to_wstring(failure.win32Error) +
        L" offset=" + std::to_wstring(failure.offset) +
        L" requested=" + std::to_wstring(failure.requested) +
        L" actual=" + std::to_wstring(failure.actual);
}

namespace detail {
using File = std::unique_ptr<FILE, int(*)(FILE*)>;

struct ErrorCodes {
    int error = 0;
    unsigned long dosError = 0, win32Error = 0;
};

inline void ClearCrtError() noexcept
{
#ifdef _WIN32
    _set_doserrno(0);
#endif
    errno = 0;
}

inline ErrorCodes CrtError(int error) noexcept
{
    ErrorCodes result;
    result.error = error;
#ifdef _WIN32
    _get_doserrno(&result.dosError);
#endif
    return result;
}

inline void RecordFailure(Failure* failure, const char* stage, const ErrorCodes& codes,
    std::uint64_t offset, std::uint64_t requested, std::uint64_t actual)
{
    if (!failure || !failure->stage.empty()) return;
    failure->error = codes.error;
    failure->dosError = codes.dosError;
    failure->win32Error = codes.win32Error;
    failure->offset = offset;
    failure->requested = requested;
    failure->actual = actual;
    failure->stage = stage;
}

#ifdef _WIN32
inline bool HasWindowsNamespace(const std::wstring& path)
{
    return path.compare(0, 4, L"\\\\?\\") == 0 ||
        path.compare(0, 4, L"\\\\.\\") == 0;
}

// Explicit extended-length paths work without a longPathAware manifest or
// LongPathsEnabled registry setting, including on Windows 7. Keep ordinary
// short paths exactly as supplied; extended paths must first be absolute.
inline std::wstring NativePath(const std::wstring& path)
{
    if (path.empty() || HasWindowsNamespace(path)) return path;
    wchar_t shortPath[MAX_PATH] = {};
    const DWORD shortLength = ::GetFullPathNameW(path.c_str(), MAX_PATH, shortPath, nullptr);
    if (!shortLength) return path; // Let the actual I/O operation report failure.
    if (shortLength < MAX_PATH) {
        if (path.size() < MAX_PATH) return path;
        return std::wstring(shortPath, shortLength);
    }
    std::vector<wchar_t> full(static_cast<std::size_t>(shortLength) + 1);
    for (;;) {
        const DWORD length = ::GetFullPathNameW(path.c_str(),
            static_cast<DWORD>(full.size()), full.data(), nullptr);
        if (!length) return path;
        if (length < full.size()) {
            std::wstring absolute(full.data(), length);
            std::replace(absolute.begin(), absolute.end(), L'/', L'\\');
            if (absolute.compare(0, 2, L"\\\\") == 0)
                return L"\\\\?\\UNC\\" + absolute.substr(2);
            return L"\\\\?\\" + absolute;
        }
        full.resize(static_cast<std::size_t>(length) + 1);
    }
}
#else
inline const std::wstring& NativePath(const std::wstring& path) { return path; }
#endif

inline File OpenNew(const std::wstring& path, int& error, ErrorCodes* codes = nullptr)
{
	FILE* handle = nullptr;
#ifdef _WIN32
	const std::wstring native = NativePath(path);
	if (codes) ClearCrtError();
	error = static_cast<int>(_wfopen_s(&handle, native.c_str(), L"wbx"));
	if (!handle && codes) *codes = CrtError(error);
#else
	const std::string narrow(path.begin(), path.end());
	if (codes) ClearCrtError();
	handle = std::fopen(narrow.c_str(), "wbx");
	error = handle ? 0 : errno;
	if (!handle && codes) *codes = CrtError(error);
#endif
	return File(handle, &std::fclose);
}

inline void Delete(const std::wstring& path) noexcept
{
#ifdef _WIN32
    // Already-normalized temporary paths and ordinary short paths need no
    // allocation, so cleanup still succeeds during an allocation failure.
    if (HasWindowsNamespace(path)) { _wremove(path.c_str()); return; }
    wchar_t full[MAX_PATH] = {};
    const DWORD length = ::GetFullPathNameW(path.c_str(), MAX_PATH, full, nullptr);
    if (!length || (length < MAX_PATH && path.size() < MAX_PATH)) {
        _wremove(path.c_str()); return;
    }
    try { const std::wstring native = NativePath(path); _wremove(native.c_str()); }
    catch (...) { _wremove(path.c_str()); }
#else
    try {
        const std::string narrow(path.begin(), path.end());
        std::remove(narrow.c_str());
    } catch (...) {} // Destruction must never throw during stack unwinding.
#endif
}

// Declared before the FILE owner so the handle closes before cleanup on Windows.
struct TemporaryCleanup {
    const std::wstring& path;
    bool owned = false;
    explicit TemporaryCleanup(const std::wstring& value) : path(value) {}
    ~TemporaryCleanup() noexcept { if (owned) Delete(path); }
};

inline bool Seek(FILE* source, std::uint64_t at)
{
	// Win32 headers define min/max macros in legacy MFC translation units.
	if (at > static_cast<std::uint64_t>((std::numeric_limits<std::int64_t>::max)()))
		return false;
#ifdef _WIN32
	return _fseeki64(source, static_cast<__int64>(at), SEEK_SET) == 0;
#else
	return fseeko(source, static_cast<off_t>(at), SEEK_SET) == 0;
#endif
}

inline std::wstring CandidateName(const std::wstring& wanted, unsigned attempt)
{
	if (!attempt) return NativePath(wanted);
	wchar_t suffix[24] = {};
#ifdef _WIN32
	swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#else
	std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#endif
	std::wstring candidate(wanted);
	const std::size_t slash = candidate.find_last_of(L"\\/");
	const std::size_t dot = candidate.find_last_of(L'.');
	candidate.insert(dot == std::wstring::npos ||
		(slash != std::wstring::npos && dot < slash) ? candidate.size() : dot,
		suffix);
	return NativePath(candidate);
}

// Keep a short, independent temporary leaf: a valid final component must
// not fail just because a suffix was appended to a long original name.
inline std::wstring ShortTemporaryName(const std::wstring& wanted, unsigned attempt)
{
    static std::atomic<std::uint64_t> sequence(0);
#ifdef _WIN32
    const unsigned long process = ::GetCurrentProcessId();
#else
    const unsigned long process = static_cast<unsigned long>(::getpid());
#endif
    const std::size_t slash = wanted.find_last_of(L"\\/");
    const std::wstring directory = slash == std::wstring::npos ? L"" : wanted.substr(0, slash + 1);
    return directory + L".jpegsnoop.writing." + std::to_wstring(process) + L"." +
        std::to_wstring(sequence.fetch_add(1)) + L"." + std::to_wstring(attempt);
}

inline std::wstring FitComponentName(const std::wstring& wanted)
{
    const std::size_t slash = wanted.find_last_of(L"\\/");
    const std::size_t begin = slash == std::wstring::npos ? 0 : slash + 1;
    const std::wstring leaf = wanted.substr(begin);
    // Reserve room for a collision suffix, and preserve the export variant
    // and extension at the end. The full source name stays in the journal.
    if (leaf.size() <= 230) return NativePath(wanted);
    std::uint64_t hash = 14695981039346656037ULL;
    for (wchar_t c : leaf) { hash ^= static_cast<std::uint32_t>(c); hash *= 1099511628211ULL; }
    wchar_t hex[17] = {};
    static const wchar_t digits[] = L"0123456789abcdef";
    for (unsigned i = 0; i < 16; ++i) hex[15 - i] = digits[(hash >> (i * 4)) & 15];
    std::size_t keep = 230 - 17 - 64;
    if (keep && leaf[keep - 1] >= 0xd800 && leaf[keep - 1] <= 0xdbff) --keep;
    std::size_t tail = leaf.size() - 64;
    if (leaf[tail] >= 0xdc00 && leaf[tail] <= 0xdfff) ++tail;
    return NativePath(wanted.substr(0, begin) + leaf.substr(0, keep) + L"~" + hex + leaf.substr(tail));
}

constexpr unsigned copySlots = 8;
constexpr std::size_t copyScratchBytes = 1024 * 1024;
constexpr std::size_t smallScratchBytes = 64 * 1024;
constexpr std::size_t compareScratchBytes = 64 * 1024;
// Keep the established 1 MiB transaction size for ordinary copies. Under
// contention use smaller independent transfers without blocking callbacks
// or waiting while holding the exact-content index lock.
class CopyScratch final {
    struct Slot {
        std::atomic_flag busy = ATOMIC_FLAG_INIT;
        std::vector<unsigned char> bytes;
    };
    Slot* held_ = nullptr;
    std::vector<unsigned char>* bytes_ = nullptr;
public:
    CopyScratch() {
        static Slot slots[copySlots];
        for (auto& slot : slots) {
            if (slot.busy.test_and_set(std::memory_order_acquire)) continue;
            try {
                if (slot.bytes.empty()) slot.bytes.resize(copyScratchBytes);
            } catch (...) {
                slot.busy.clear(std::memory_order_release);
                throw;
            }
            held_ = &slot;
            bytes_ = &slot.bytes;
            return;
        }
        static thread_local std::vector<unsigned char> overflowBuffer(smallScratchBytes);
        bytes_ = &overflowBuffer;
    }
    ~CopyScratch() {
        if (held_) held_->busy.clear(std::memory_order_release);
    }
    CopyScratch(const CopyScratch&) = delete;
    CopyScratch& operator=(const CopyScratch&) = delete;
    unsigned char* data() noexcept { return bytes_->data(); }
    unsigned char operator[](std::size_t i) const noexcept { return (*bytes_)[i]; }
    std::size_t size() const noexcept { return bytes_->size(); }
};

inline File OpenRead(const std::wstring& path)
{
    FILE* handle = nullptr;
#ifdef _WIN32
    const std::wstring native = NativePath(path);
    if (_wfopen_s(&handle, native.c_str(), L"rb")) handle = nullptr;
#else
    handle = std::fopen(std::string(path.begin(), path.end()).c_str(), "rb");
#endif
    return File(handle, &std::fclose);
}

inline bool Size(FILE* file, std::uint64_t& bytes)
{
#ifdef _WIN32
    if (_fseeki64(file, 0, SEEK_END)) return false;
    const __int64 end = _ftelli64(file);
#else
    if (fseeko(file, 0, SEEK_END)) return false;
    const off_t end = ftello(file);
#endif
    if (end < 0) return false;
    bytes = static_cast<std::uint64_t>(end);
    return Seek(file, 0);
}

#ifdef _WIN32
// A closed repair's grade is known only after verification. On NTFS,
// moving hundreds of files between the same two directories serializes
// otherwise independent workers. Give the SAME closed file an exclusive
// private name next to its destination, then retire its old private name.
// This is never used for a source or a published file. The final publication
// still uses MoveFileExW with WRITE_THROUGH, without replacement. Volumes
// without hard links take the original cross-directory rename path.
inline bool StageClosedRepair(std::wstring& temporary, const std::wstring& wanted)
{
    const auto source = NativePath(temporary);
    auto local = NativePath(ShortTemporaryName(wanted, 0));
    const auto directory = source.find_last_of(L"/\\") + 1;
    if (directory == local.find_last_of(L"/\\") + 1 &&
        !source.compare(0, directory, local, 0, directory)) return true;
    TemporaryCleanup pending(local);
    if (!::CreateHardLinkW(local.c_str(), source.c_str(), nullptr)) return false;
    pending.owned = true;
    if (!::DeleteFileW(source.c_str())) return false;
    // No throwing operations between retiring the old name and transferring
    // ownership to the caller's TemporaryCleanup (bound to temporary).
    temporary.swap(local);
    pending.owned = false;
    return true;
}
#endif

inline bool Publish(const std::wstring& temporary, const std::wstring& finalName,
	bool& alreadyExists, ErrorCodes* codes = nullptr)
{
#ifdef _WIN32
	const std::wstring nativeTemporary = NativePath(temporary);
	const std::wstring nativeFinal = NativePath(finalName);
	if (codes) ::SetLastError(ERROR_SUCCESS);
	if (::MoveFileExW(nativeTemporary.c_str(), nativeFinal.c_str(), MOVEFILE_WRITE_THROUGH))
		return true;
	const DWORD error = ::GetLastError();
	if (codes) { *codes = ErrorCodes{}; codes->win32Error = error; }
	// When a previous result is open for reading, Windows may return
	// ACCESS_DENIED rather than ALREADY_EXISTS for the same collision.
	alreadyExists = error == ERROR_FILE_EXISTS || error == ERROR_ALREADY_EXISTS ||
		(error == ERROR_ACCESS_DENIED &&
		::GetFileAttributesW(nativeFinal.c_str()) != INVALID_FILE_ATTRIBUTES);
	return false;
#else
	const std::string from(temporary.begin(), temporary.end());
	const std::string to(finalName.begin(), finalName.end());
	if (codes) ClearCrtError();
	if (::link(from.c_str(), to.c_str()) == 0) {
		::unlink(from.c_str());
		return true;
	}
	const int error = errno;
	if (codes) *codes = CrtError(error);
	alreadyExists = error == EEXIST;
	return false;
#endif
}
} // namespace detail

namespace detail {
// Stage exactly once. A repair can apply its bounded edits before the
// mandatory flush and checked close, without publishing a second .writing
// name or opening the candidate for update after it has been closed.
template<class Finish>
inline bool WritePrivateRange(FILE* source, std::uint64_t start, std::uint64_t bytes,
    const std::wstring& target, std::wstring& temporary, TemporaryCleanup& cleanup,
    Failure* failure, Finish finish, const std::wstring* nearby = nullptr)
{
	if (!source || !bytes) {
		detail::RecordFailure(failure, "invalid_arguments", {}, start, bytes, 0);
		return false;
	}
	if (failure) detail::ClearCrtError();
	if (!detail::Seek(source, start)) {
		const auto codes = failure ? detail::CrtError(errno) : detail::ErrorCodes{};
		detail::RecordFailure(failure, "seek", codes, start, bytes, 0);
		return false;
	}
	const std::uint64_t requested = bytes;
	std::uint64_t copied = 0;
	// Temporary files are in the SAME directory and have no image extension.
	// Even if the process crashes, an unfinished .writing file cannot be
	// mistaken for a complete .jpg/.webp/.dng/etc.
	detail::File output(nullptr, &std::fclose);
	detail::ErrorCodes createError;
    // Only the directory of a previous successful result is a hint. Use an
    // independent exclusive temporary name. If the directory disappeared or
    // cannot be written, retain the original creation path and retry budget.
    if (nearby && !nearby->empty()) {
        temporary = detail::NativePath(detail::ShortTemporaryName(*nearby, 0));
        int error = 0;
        output = detail::OpenNew(temporary, error);
        cleanup.owned = static_cast<bool>(output);
    }
	for (unsigned n = 0; !output && n < 1000000; ++n) {
		temporary = detail::NativePath(detail::ShortTemporaryName(target, n));
		int error = 0;
		output = detail::OpenNew(temporary, error, failure ? &createError : nullptr);
		if (output) { cleanup.owned = true; break; }
		if (error != EEXIST) {
			detail::RecordFailure(failure, "create_temp", createError, start, requested, 0);
			return false;
		}
	}
	if (!output) {
		detail::RecordFailure(failure, "create_temp", createError, start, requested, 0);
		return false;
	}
	detail::CopyScratch buffer;
	bool okay = true;
	while (bytes) {
		const std::size_t take = static_cast<std::size_t>(
			std::min<std::uint64_t>(bytes, buffer.size()));
		if (failure) detail::ClearCrtError();
		const std::size_t read = std::fread(buffer.data(), 1, take, source);
		if (read != take) {
			const auto codes = failure ? detail::CrtError(errno) : detail::ErrorCodes{};
			detail::RecordFailure(failure, "read", codes, start + copied, take, read);
			okay = false;
			break;
		}
		if (failure) detail::ClearCrtError();
		const std::size_t wrote = std::fwrite(buffer.data(), 1, take, output.get());
		if (wrote != take) {
			const auto codes = failure ? detail::CrtError(errno) : detail::ErrorCodes{};
			detail::RecordFailure(failure, "write", codes, start + copied, take, wrote);
			okay = false;
			break;
		}
		bytes -= take;
		copied += take;
	}
    if (okay) okay = finish(output.get());
	if (okay) {
		if (failure) detail::ClearCrtError();
		okay = std::fflush(output.get()) == 0;
		if (!okay) {
			const auto codes = failure ? detail::CrtError(errno) : detail::ErrorCodes{};
			detail::RecordFailure(failure, "flush", codes, start + copied, requested, copied);
		}
	}
	FILE* handle = output.release();
	if (failure) detail::ClearCrtError();
	if (std::fclose(handle) != 0) {
		const auto codes = failure ? detail::CrtError(errno) : detail::ErrorCodes{};
		detail::RecordFailure(failure, "close", codes, start + copied, requested, copied);
		okay = false;
	}
    return okay;
}

// The file stayed private until both structural and pixel verification
// finished. The destination may also be the separate unverified group.
inline bool PublishRepair(std::wstring& temporary, TemporaryCleanup& cleanup,
                          const std::wstring& wanted, std::wstring& published)
{
#ifdef _WIN32
    StageClosedRepair(temporary, wanted);
#endif
    const auto target = FitComponentName(wanted);
    for (unsigned n = 0; n < 1000000; ++n) {
        auto candidate = CandidateName(target, n);
        bool exists = false;
        if (Publish(temporary, candidate, exists)) {
            cleanup.owned = false;
            published = std::move(candidate);
            return true;
        }
        if (!exists) break;
    }
    return false;
}
} // namespace detail

inline bool CopyRange(FILE* source, std::uint64_t start, std::uint64_t bytes,
	const std::wstring& wanted, std::wstring& written, Failure* failure = nullptr)
{
	written.clear();
	if (failure) *failure = Failure{};
	const std::wstring target = detail::FitComponentName(wanted);
	std::wstring temporary;
	detail::TemporaryCleanup cleanup(temporary);
    if (!detail::WritePrivateRange(source, start, bytes, target, temporary, cleanup,
                                   failure, [](FILE*) { return true; })) return false;
	detail::ErrorCodes publishError;
	for (unsigned n = 0; n < 1000000; ++n) {
		const std::wstring candidate = detail::CandidateName(target, n);
		bool exists = false;
		if (detail::Publish(temporary, candidate, exists, failure ? &publishError : nullptr)) {
			cleanup.owned = false;
			written = candidate;
			return true;
		}
		if (!exists) break;
	}
	detail::RecordFailure(failure, "publish", publishError, start + bytes, bytes, bytes);
	return false;
}

// Used only for JPEG 2000. A hash selects comparison candidates; a result
// is reused ONLY after an exact comparison of every byte, under a lock that
// also covers publication. Different formats use separate index instances.
class ExactContentIndex {
public:
    using Observer = std::function<void(const std::wstring&, std::uint64_t,
        std::uint64_t, const std::wstring&, bool)>;

    void SetObserver(Observer observer) { observer_ = std::move(observer); }
    void RecordOccurrence(const std::wstring& source, std::uint64_t offset,
        std::uint64_t bytes, const std::wstring& output, bool reused) const {
        if (observer_) observer_(source, offset, bytes, output, reused);
    }

    bool AddExisting(const std::wstring& path) {
        const std::wstring native = detail::NativePath(path);
        detail::File file = detail::OpenRead(native);
        std::uint64_t bytes = 0, hash = 0;
        if (!file || !detail::Size(file.get(), bytes) || !bytes ||
            !Hash(file.get(), 0, bytes, hash)) return false;
        std::lock_guard<std::mutex> guard(mutex_);
        auto& paths = buckets_[Key(bytes, hash)];
        if (std::find(paths.begin(), paths.end(), native) == paths.end()) paths.push_back(native);
        return true;
    }

    bool CopyRange(FILE* source, std::uint64_t start, std::uint64_t bytes,
        const std::wstring& wanted, std::wstring& written, bool& reused) {
        written.clear(); reused = false;
        std::uint64_t hash = 0;
        if (!source || !bytes || !Hash(source, start, bytes, hash)) return false;
        std::lock_guard<std::mutex> guard(mutex_);
        auto& paths = buckets_[Key(bytes, hash)];
        for (auto it = paths.begin(); it != paths.end();) {
            detail::File previous = detail::OpenRead(*it);
            std::uint64_t length = 0;
            if (!previous || !detail::Size(previous.get(), length) || length != bytes) {
                it = paths.erase(it); continue;
            }
            const int same = Equal(source, start, previous.get(), bytes);
            if (same < 0) return false; // Never mistake an input I/O failure for a match.
            if (same) { written = *it; reused = true; return true; }
            ++it;
        }
        if (!safeexport::CopyRange(source, start, bytes, wanted, written)) return false;
        paths.push_back(written);
        return true;
    }

private:
    using Key = std::pair<std::uint64_t, std::uint64_t>;
    std::mutex mutex_;
    std::map<Key, std::vector<std::wstring>> buckets_;
    Observer observer_;

    static bool Hash(FILE* file, std::uint64_t start, std::uint64_t bytes,
        std::uint64_t& hash) {
        if (!detail::Seek(file, start)) return false;
        detail::CopyScratch data;
        hash = 14695981039346656037ULL;
        while (bytes) {
            const std::size_t take = static_cast<std::size_t>(
                std::min<std::uint64_t>(bytes, data.size()));
            if (std::fread(data.data(), 1, take, file) != take) return false;
            for (std::size_t i = 0; i < take; ++i) { hash ^= data[i]; hash *= 1099511628211ULL; }
            bytes -= take;
        }
        return true;
    }

    static int Equal(FILE* source, std::uint64_t start, FILE* previous,
        std::uint64_t bytes) {
        if (!detail::Seek(source, start)) return -1;
        if (!detail::Seek(previous, 0)) return 0;
        static thread_local std::vector<unsigned char> left(detail::compareScratchBytes), right(detail::compareScratchBytes);
        while (bytes) {
            const std::size_t take = static_cast<std::size_t>(
                std::min<std::uint64_t>(bytes, left.size()));
            if (std::fread(left.data(), 1, take, source) != take) return -1;
            if (std::fread(right.data(), 1, take, previous) != take) return 0;
            if (std::memcmp(left.data(), right.data(), take)) return 0;
            bytes -= take;
        }
        return 1;
    }
};

} // namespace safeexport
