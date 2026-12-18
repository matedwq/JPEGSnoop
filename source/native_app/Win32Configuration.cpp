// JPEGsnoop native application configuration services. GPL-2.0-or-later.
// Directory selection preserves the supported Windows path in SnoopConfig.cpp.
#include "Win32Configuration.h"
#include "../NativeRegistry.h"
#include <shlobj.h>
#include <shlwapi.h>
#include <ctime>
#include <cwchar>
#include <stdexcept>

namespace jpegsnoop::app {
namespace {
std::wstring address(std::wstring_view key) {
    std::wstring value = L"Software\\ImpulseAdventure\\JPEGsnoop\\";
    value.append(key);
    return value;
}

void createDirectories(std::wstring_view path) {
    // Match the original sequence of best-effort CreateDirectory calls, using
    // bounded owned text rather than its fixed 256-character stack buffer.
    std::wstring prefix;
    for (wchar_t ch : path) {
        if ((ch == L'\\' || ch == L'/') && !prefix.empty() && prefix.back() != L':')
            (void)::CreateDirectoryW(prefix.c_str(), nullptr);
        prefix.push_back(ch);
    }
    if (!prefix.empty()) (void)::CreateDirectoryW(prefix.c_str(), nullptr);
}
} // namespace

std::wstring DefaultDatabaseDirectory(HWND messageOwner) {
    wchar_t path[MAX_PATH]{};
    if (::SHGetSpecialFolderPathW(nullptr, path, CSIDL_APPDATA, TRUE)) {
        if (!::PathAppendW(path, L"\\JPEGsnoop"))
            throw std::runtime_error("default database directory exceeds the legacy path limit");
        createDirectories(path);
        return path;
    }
    ::MessageBoxW(messageOwner,
        L"Problem trying to locate suitable directory; please choose manually",
        L"JPEGsnoop", MB_OK);
    wchar_t executable[1024]{};
    const DWORD length = ::GetModuleFileNameW(nullptr, executable, 1024);
    if (!length || length == 1024)
        throw std::runtime_error("cannot obtain the executable directory");
    std::wstring folder(executable, length);
    const auto last = folder.find_last_of(L'\\');
    if (last != std::wstring::npos) folder.resize(last + 1);
    return folder;
}

std::wstring LocalConfigurationDate() {
    const std::time_t now = std::time(nullptr);
    std::tm local{};
    if (localtime_s(&local, &now)) throw std::runtime_error("cannot obtain local configuration date");
    wchar_t value[16]{};
    if (!std::wcsftime(value, 16, L"%Y%m%d", &local))
        throw std::runtime_error("cannot format local configuration date");
    return value;
}

ConfigurationServices WindowsConfigurationServices(HKEY root, HWND messageOwner) {
    ConfigurationServices services;
    services.readNumber = [root](std::wstring_view key, std::uint32_t& value) {
        DWORD number = 0;
        if (jpeg_registry::read_dword(root, address(key), number) != ERROR_SUCCESS) return false;
        value = number;
        return true;
    };
    services.readString = [root](std::wstring_view key, std::wstring& value) {
        return jpeg_registry::read_string(root, address(key), value) == ERROR_SUCCESS;
    };
    services.writeNumber = [root](std::wstring_view key, std::uint32_t value) {
        return jpeg_registry::write_dword(root, address(key), value) == ERROR_SUCCESS;
    };
    services.writeString = [root](std::wstring_view key, std::wstring_view value) {
        return jpeg_registry::write_string(root, address(key), value) == ERROR_SUCCESS;
    };
    services.defaultDatabaseDirectory = [messageOwner] { return DefaultDatabaseDirectory(messageOwner); };
    services.currentDate = LocalConfigurationDate;
    return services;
}
} // namespace jpegsnoop::app
