// JPEGsnoop native application configuration services. GPL-2.0-or-later.
#pragma once
#include "Configuration.h"
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

namespace jpegsnoop::app {
// The caller owns root and the optional message owner for the service lifetime.
// Default product storage remains in the existing per-user Registry subtree.
ConfigurationServices WindowsConfigurationServices(HKEY root = HKEY_CURRENT_USER,
                                                   HWND messageOwner = nullptr);
std::wstring DefaultDatabaseDirectory(HWND messageOwner = nullptr);
std::wstring LocalConfigurationDate();
} // namespace jpegsnoop::app
