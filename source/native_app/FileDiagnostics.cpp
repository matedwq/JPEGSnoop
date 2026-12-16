// Original application file-error text without the MFC exception owner.
// GPL-2.0-or-later.
#include "FileDiagnostics.h"
#include <cerrno>
#include <cstdlib>
#include <iterator>

namespace jpegsnoop::app {
unsigned FileExceptionCause(std::uint32_t error) noexcept {
    // Observed from the frozen CFileException::OsErrorToException on all
    // 65,536 Win32 codes; includes its historical ERROR_INVALID_HANDLE mapping.
    switch (error) {
    case 0: return 0;
    case 2: case 6: case 18: case 107: return 2;
    case 3: case 15: case 17: case 34: case 52: case 53: case 55: case 67: case 70: case 85:
    case 111: case 123: case 124: case 125: case 144: case 154: case 161: case 206: case 208:
    case 267: return 3;
    case 4: case 36: case 68: case 113: return 4;
    case 5: case 12: case 19: case 29: case 54: case 58: case 64: case 65: case 71: case 80:
    case 82: case 86: case 170: case 183: case 999: return 5;
    case 11: case 26: case 60: case 66: case 114: case 182: case 191: case 193: return 6;
    case 16: case 145: return 7;
    case 62: return 8;
    case 24: case 25: case 27: case 30: case 131: case 132: return 9;
    case 20: case 21: case 22: case 23: case 57: case 59: case 88: case 117: case 995:
    case 996: case 997: return 10;
    case 32: return 11;
    case 33: case 108: case 167: return 12;
    case 39: case 112: return 13;
    case 38: return 14;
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
