// Recovery format selection using the original dialog and bitmap resources.
// JPEGsnoop, GPL-2.0-or-later.
#pragma once
#include "Dialogs.h"

namespace jpeg_ui {

struct FormatSelectModel {
    std::wstring selection = L"*";
};

ModalResult show_format_select(const DialogContext&, FormatSelectModel&) noexcept;

// Read-only, current-owner-thread access to an existing native format row.
// The data value is the original global format index, not an allocation address.
bool get_format_row(HWND list, int row, int& checked, std::uintptr_t& data) noexcept;
// The original dialog leaves its CCheckListBox check style at zero. Invalid or
// foreign controls return UINT_MAX; these helpers never modify a list.
UINT format_check_style(HWND list) noexcept;

} // namespace jpeg_ui
