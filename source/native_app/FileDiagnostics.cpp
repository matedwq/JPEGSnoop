// Original application file-error text without the MFC exception owner.
// GPL-2.0-or-later.
#include "FileDiagnostics.h"
#include <cerrno>
#include <cstdlib>
#include <iterator>

namespace jpegsnoop::app {
unsigned FileExceptionCause(std::uint32_t error) noexcept {
    switch (error) {
    case 0: return 0;
    case 2: return 2; // ERROR_FILE_NOT_FOUND
    case 3: return 3; // ERROR_PATH_NOT_FOUND
    case 4: return 4; // ERROR_TOO_MANY_OPEN_FILES
    case 5: return 5; // ERROR_ACCESS_DENIED
    case 6: return 6; // ERROR_INVALID_HANDLE
    case 16: return 7; // ERROR_CURRENT_DIRECTORY
    case 18: return 2; // ERROR_NO_MORE_FILES
    case 19: return 5; // ERROR_WRITE_PROTECT
    case 32: return 11; // ERROR_SHARING_VIOLATION
    case 33: return 12; // ERROR_LOCK_VIOLATION
    case 38: return 14; // ERROR_HANDLE_EOF
    case 39: case 112: return 13; // Disk full
    default: return 1;
    }
}

std::wstring FileExceptionMessage(unsigned cause, std::wstring_view path) {
    // Exact English application resource strings observed in the independently
    // built frozen executable (RT_STRING 0xf1a0..0xf1ae, language 1033).
    // The application has no localized replacement resource tables.
    static constexpr std::wstring_view messages[]{
        L"No error occurred.",
        L"An unknown error occurred while accessing %1.",
        L"%1 was not found.",
        L"%1 contains an incorrect path.",
        L"Could not open %1 because there are too many open files.",
        L"Access to %1 was denied.",
        L"An incorrect file handle was associated with %1.",
        L"Could not remove %1 because it is the current directory.",
        L"Could not create %1 because the directory is full.",
        L"Seek failed on %1",
        L"Encountered a hardware I/O error while accessing %1.",
        L"Encountered a sharing violation while accessing %1.",
        L"Encountered a locking violation while accessing %1.",
        L"Disk full while accessing %1.",
        L"Attempted to access %1 past its end."
    };
    std::wstring message(messages[cause < std::size(messages) ? cause : 1]);
    const auto insertion = message.find(L"%1");
    if (insertion != std::wstring::npos)
        message.replace(insertion, 2, path.empty() ? L"an unnamed file" : path);
    // CJPEGsnoopCore uses a 512-TCHAR GetErrorMessage buffer.
    if (message.size() > 511) message.resize(511);
    return message;
}

std::wstring CurrentFileOpenError(std::wstring_view path) {
#ifdef _WIN32
    unsigned long error = 0;
    if (_get_doserrno(&error)) error = 1;
    return FileExceptionMessage(FileExceptionCause(static_cast<std::uint32_t>(error)), path);
#else
    const auto cause = errno == ENOENT ? 2u : errno == EACCES ? 5u :
        errno == EMFILE || errno == ENFILE ? 4u : 1u;
    return FileExceptionMessage(cause, path);
#endif
}
}
