// JPEGsnoop native resource dialogs, second isolated cohort.
// Behavioral source: SettingsDlg, OffsetDlg, DecodeDetailDlg, LookupDlg and
// DbManageDlg, Copyright (C) 2017 Calvin Hass, GPL-2.0-or-later.
// First-cohort files are frozen independently; this file does not extend its
// qualification claim or change the production project.
#pragma once
#include "Dialogs.h"
#include <functional>
#include <string_view>
#include <vector>

namespace jpeg_ui {

struct SettingsModel {
    std::wstring database_directory;
    std::uint32_t maximum_scan_errors = 0;
};

struct SettingsActions {
    void* context = nullptr;
    // Called with the Settings dialog as owner and the original prompt.
    // A cancelled/failed/empty selection leaves the dialog object unchanged.
    bool (*browse_directory)(void*, HWND, std::wstring_view, std::wstring&) = nullptr;
    std::wstring (*default_directory)(void*) = nullptr;
    // This is an immediate action, including when the user later cancels.
    void (*reset_coach)(void*) = nullptr;
};

struct OffsetModel {
    // The existing manual-offset UI edits a 32-bit value. Physical 64-bit
    // reader positions belong to the core and are not widened by this port.
    std::uint32_t value = 0;
};

struct DecodeDetailModel {
    std::uint32_t mcu_x = 0;
    std::uint32_t mcu_y = 0;
    std::uint32_t mcu_length = 0;
    bool enabled = false;
    std::uint32_t load_x = 0;
    std::uint32_t load_y = 0;
    std::uint32_t load_length = 0;
};

struct LookupModel {
    std::uint32_t width = 0;
    std::uint32_t height = 0;
    std::uint32_t pixel_x = 0;
    std::uint32_t pixel_y = 0;
    std::wstring offset_text = L"Not Calculated";
};

struct LookupAction {
    void* context = nullptr;
    void (*lookup)(void*, std::uint32_t x, std::uint32_t y,
                   std::uint32_t& byte, std::uint32_t& bit) = nullptr;
};

struct DatabaseRow {
    std::wstring make;
    std::wstring model;
    std::wstring quality;
};

struct DatabaseManageModel {
    std::vector<DatabaseRow> rows;
    // Original positional indices, matching GetRemainIndices. The old
    // InsertEntry ignored its separate index/signature arguments.
    std::vector<std::uint32_t> remaining_indices;
    // Called synchronously on OK before EndDialog can enable the owner.
    std::function<void()> on_accept;
};

ModalResult show_settings(const DialogContext&, SettingsModel&, const SettingsActions&) noexcept;
ModalResult show_offset(const DialogContext&, OffsetModel&) noexcept;
ModalResult show_decode_detail(const DialogContext&, DecodeDetailModel&) noexcept;
ModalResult show_lookup(const DialogContext&, LookupModel&, const LookupAction&) noexcept;
ModalResult show_database_manage(const DialogContext&, DatabaseManageModel&) noexcept;

// Object mutations and core commits are deliberately separate. Browse,
// Default, Load Coords, Recalc and Remove can mutate these dialog models
// before Cancel. The caller applies accepted settings/deletions only on OK;
// reset_coach already happened when its button was pressed.

} // namespace jpeg_ui
