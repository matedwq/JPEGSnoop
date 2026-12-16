// Original application file-error text without the MFC exception owner.
// GPL-2.0-or-later.
#pragma once
#include <cstdint>
#include <string>
#include <string_view>

namespace jpegsnoop::app {
unsigned FileExceptionCause(std::uint32_t windowsError) noexcept;
std::wstring FileExceptionMessage(unsigned cause, std::wstring_view path);
std::wstring CurrentFileOpenError(std::wstring_view path);
}
