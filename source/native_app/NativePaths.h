// Explicit text/filesystem adapters for the native application. GPL-2.0-or-later.
#pragma once
#include "../SafeExport.h"
#include "../native_forensic/Text.h"
#include <atomic>
#include <chrono>
#include <filesystem>
#include <string>
#include <string_view>
#include <system_error>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <shlobj.h>
#include <shlwapi.h>
#endif

namespace jpegsnoop::app {

inline std::wstring Wide(std::wstring_view value) { return std::wstring(value); }
inline std::wstring Wide(const wchar_t* value) { return value ? std::wstring(value) : std::wstring(); }
// CString(char*) used the host ANSI code page. Keep that explicit at the few
// remaining legacy diagnostic boundaries; filenames themselves stay UTF-16.
inline std::wstring Wide(const char* value) {
    if (!value || !*value) return {};
#ifdef _WIN32
    const int count = MultiByteToWideChar(CP_ACP, 0, value, -1, nullptr, 0);
    if (count <= 0) return {};
    std::wstring result(static_cast<std::size_t>(count), L'\0');
    if (!MultiByteToWideChar(CP_ACP, 0, value, -1, result.data(), count)) return {};
    result.pop_back();
    return result;
#else
    const std::string bytes(value);
    return std::wstring(bytes.begin(), bytes.end());
#endif
}

inline std::filesystem::path FilePath(std::wstring_view value) {
#ifdef _WIN32
    return std::filesystem::path(value);
#else
    // Same byte-widened POSIX test paths as the existing portable carvers.
    return std::filesystem::path(std::string(value.begin(), value.end()));
#endif
}

inline const wchar_t* PathFileName(const wchar_t* value) noexcept {
#ifdef _WIN32
    return PathFindFileNameW(value);
#else
    const wchar_t* result = value;
    if (value) for (auto p = value; *p; ++p) if (*p == L'/' || *p == L'\\') result = p + 1;
    return result;
#endif
}
inline const wchar_t* PathFileName(const std::wstring& value) noexcept { return PathFileName(value.c_str()); }

inline void BuildDirectoryForFile(const std::wstring& output) {
#ifdef _WIN32
    std::vector<wchar_t> path(output.begin(), output.end());
    path.push_back(L'\0');
    PathRemoveFileSpecW(path.data());
    SHCreateDirectoryExW(nullptr, path.data(), nullptr);
#else
    std::error_code error;
    std::filesystem::create_directories(FilePath(output).parent_path(), error);
#endif
}

inline bool FileSize(const std::wstring& path, std::uint64_t& bytes) noexcept {
#ifdef _WIN32
    WIN32_FILE_ATTRIBUTE_DATA attributes{};
    if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &attributes)) return false;
    bytes = (static_cast<std::uint64_t>(attributes.nFileSizeHigh) << 32) | attributes.nFileSizeLow;
    return true;
#else
    try {
        std::error_code error;
        const auto size = std::filesystem::file_size(FilePath(path), error);
        if (error) return false;
        bytes = size;
        return true;
    } catch (...) { return false; }
#endif
}

inline bool DirectoryExists(const std::wstring& path) noexcept {
#ifdef _WIN32
    const auto attributes = GetFileAttributesW(path.c_str());
    return attributes != INVALID_FILE_ATTRIBUTES && (attributes & FILE_ATTRIBUTE_DIRECTORY);
#else
    try {
        std::error_code error;
        return std::filesystem::is_directory(FilePath(path), error) && !error;
    } catch (...) { return false; }
#endif
}

inline std::uint32_t TickCount() noexcept {
#ifdef _WIN32
    return GetTickCount();
#else
    return static_cast<std::uint32_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
#endif
}

inline std::uint32_t ThreadIdentifier() noexcept {
#ifdef _WIN32
    return GetCurrentThreadId();
#else
    static std::atomic<std::uint32_t> next{1};
    static thread_local const std::uint32_t identifier = next.fetch_add(1);
    return identifier;
#endif
}

inline std::string ToUtf8(std::wstring_view value) {
#ifdef _WIN32
    if (value.size() > INT_MAX) throw std::length_error("UTF-16 text too large");
    const int count = WideCharToMultiByte(CP_UTF8, 0, value.data(), static_cast<int>(value.size()),
                                         nullptr, 0, nullptr, nullptr);
    if (count <= 0) return {};
    std::string result(static_cast<std::size_t>(count), '\0');
    WideCharToMultiByte(CP_UTF8, 0, value.data(), static_cast<int>(value.size()),
                        result.data(), count, nullptr, nullptr);
    return result;
#else
    std::string result;
    for (std::size_t i = 0; i < value.size(); ++i) {
        auto code = static_cast<std::uint32_t>(value[i]);
        if (code >= 0xd800 && code <= 0xdbff && i + 1 < value.size()) {
            const auto low = static_cast<std::uint32_t>(value[i + 1]);
            if (low >= 0xdc00 && low <= 0xdfff) { code = 0x10000 + ((code - 0xd800) << 10) + low - 0xdc00; ++i; }
        }
        if (code > 0x10ffff || (code >= 0xd800 && code <= 0xdfff)) code = 0xfffd;
        if (code <= 0x7f) result.push_back(static_cast<char>(code));
        else if (code <= 0x7ff) {
            result.push_back(static_cast<char>(0xc0 | (code >> 6)));
            result.push_back(static_cast<char>(0x80 | (code & 0x3f)));
        } else if (code <= 0xffff) {
            result.push_back(static_cast<char>(0xe0 | (code >> 12)));
            result.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3f)));
            result.push_back(static_cast<char>(0x80 | (code & 0x3f)));
        } else {
            result.push_back(static_cast<char>(0xf0 | (code >> 18)));
            result.push_back(static_cast<char>(0x80 | ((code >> 12) & 0x3f)));
            result.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3f)));
            result.push_back(static_cast<char>(0x80 | (code & 0x3f)));
        }
    }
    return result;
#endif
}
} // namespace jpegsnoop::app
