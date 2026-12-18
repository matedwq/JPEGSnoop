// Native batch catalogue, retaining JPEGsnoopCore traversal. GPL-2.0-or-later.
// Original implementation: Copyright (C) 2017 Calvin Hass.
#include "BatchCatalog.h"
#include "NativePaths.h"
#include <limits>
#ifndef _WIN32
#include <sys/stat.h>
#endif

namespace jpegsnoop::app {
namespace {
#ifdef _WIN32
constexpr wchar_t Separator = L'\\';
#else
constexpr wchar_t Separator = L'/';
#endif
std::wstring Join(const std::wstring& a, const std::wstring& b) {
    return b.empty() ? a : a + Separator + b;
}
}

void BatchCatalog::Enumerate(const std::wstring& source, const std::wstring& destination,
                             bool recursive, bool extractAll) {
    visited_.clear(); files_.clear(); errors_.clear();
    Recurse(source, destination, L"", recursive, extractAll);
}

void BatchCatalog::Admit(const std::wstring& source, const std::wstring& destination,
                         const std::wstring& relative, bool extractAll) {
    const auto input = Join(source, relative);
    const std::wstring name = PathFileName(input);
    const auto at = name.find_last_of(L'.');
    std::wstring extension = at == std::wstring::npos ? std::wstring() : name.substr(at);
    for (auto& c : extension) c = static_cast<wchar_t>(std::towlower(c));
    if (!extractAll && extension != L".jpg" && extension != L".jpeg") return;
    const auto log = Join(destination, relative) + L".txt";
    if (log == relative || files_.size() == std::numeric_limits<unsigned>::max()) {
        errors_.push_back(input); return;
    }
    files_.push_back(input);
}

void BatchCatalog::Recurse(const std::wstring& source, const std::wstring& destination,
                           const std::wstring& relative, bool recursive, bool extractAll) {
    const auto directory = Join(source, relative);
    bool canRecurse = true;
#ifdef _WIN32
    HANDLE handle = CreateFileW(directory.c_str(), FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
        OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    BY_HANDLE_FILE_INFORMATION identity{};
    if (handle == INVALID_HANDLE_VALUE || !GetFileInformationByHandle(handle, &identity)) {
        if (handle != INVALID_HANDLE_VALUE) CloseHandle(handle);
        const auto attributes = GetFileAttributesW(directory.c_str());
        canRecurse = attributes != INVALID_FILE_ATTRIBUTES && !(attributes & FILE_ATTRIBUTE_REPARSE_POINT);
        if (!canRecurse) errors_.push_back(directory);
    } else {
        CloseHandle(handle);
        const auto id = (static_cast<std::uint64_t>(identity.nFileIndexHigh) << 32) | identity.nFileIndexLow;
        if (!visited_.insert({identity.dwVolumeSerialNumber, id}).second) return;
    }
    WIN32_FIND_DATAW data{};
    const auto wildcard = directory + L"\\*.*";
    HANDLE search = FindFirstFileW(wildcard.c_str(), &data);
    if (search == INVALID_HANDLE_VALUE) {
        const auto error = GetLastError();
        if (error != ERROR_FILE_NOT_FOUND && error != ERROR_NO_MORE_FILES) errors_.push_back(directory);
        return;
    }
    struct CloseSearch { HANDLE value; ~CloseSearch() { FindClose(value); } } close{search};
    for (;;) {
        const std::wstring name(data.cFileName);
        if (name != L"." && name != L"..") {
            const auto child = relative.empty() ? name : Join(relative, name);
            if (data.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
                if (recursive && canRecurse) Recurse(source, destination, child, recursive, extractAll);
            } else if (data.nFileSizeHigh || data.nFileSizeLow) {
                Admit(source, destination, child, extractAll);
            }
        }
        if (!FindNextFileW(search, &data)) {
            const auto error = GetLastError();
            if (error != ERROR_NO_MORE_FILES && error != ERROR_SUCCESS) errors_.push_back(directory);
            break;
        }
    }
#else
    // Test-host implementation. Windows qualification always executes the
    // actual Win32 branch above, preserving CFileFind's enumeration order.
    struct stat identity{};
    if (::stat(FilePath(directory).c_str(), &identity)) {
        std::error_code error;
        canRecurse = !std::filesystem::is_symlink(FilePath(directory), error) && !error;
        if (!canRecurse) errors_.push_back(directory);
    } else if (!visited_.insert({static_cast<std::uint64_t>(identity.st_dev),
                                static_cast<std::uint64_t>(identity.st_ino)}).second) return;
    std::error_code error;
    std::filesystem::directory_iterator it(FilePath(directory), error), end;
    if (error) { errors_.push_back(directory); return; }
    while (it != end) {
        const auto bytes = it->path().filename().string();
        const std::wstring name(bytes.begin(), bytes.end());
        const auto child = relative.empty() ? name : Join(relative, name);
        if (it->is_directory(error)) {
            if (!error && recursive && canRecurse) Recurse(source, destination, child, recursive, extractAll);
        } else {
            const auto size = it->file_size(error);
            if (!error && size) Admit(source, destination, child, extractAll);
        }
        if (error) { errors_.push_back(Join(source, child)); error.clear(); }
        it.increment(error);
        if (error) { errors_.push_back(directory); break; }
    }
#endif
}
} // namespace jpegsnoop::app
