// Native resource dialogs ported from the original JPEGsnoop application.
// Copyright (C) 2017 Calvin Hass; modifications GPL-2.0-or-later.
#pragma once
#include "Dialogs.h"
#include <utility>

namespace jpeg_ui {

struct DatabaseSubmitModel {
    std::wstring signature, make, model, software, quality, user_software, notes;
    int source = 0;
};

struct TermsModel { bool agreed = false; };
struct NoteModel { std::wstring message; bool coach_off = true; };

struct OverlayModel {
    bool enabled = false;
    std::uint32_t offset = 0;
    std::uint32_t length = 0;
    bool apply = false;
    std::wstring replacement_hex;
    std::wstring replacement_binary;
    // Distinguishes the original default and explicit-offset constructors.
    bool initialize_offset = false;
    OverlayModel() = default;
    OverlayModel(bool enable, std::uint32_t position, std::uint32_t size,
                 std::wstring hex, std::wstring binary)
        : enabled(enable), offset(position), length(size), replacement_hex(std::move(hex)),
          replacement_binary(std::move(binary)), initialize_offset(true) {}
};
struct OverlayAction {
    void* context = nullptr;
    // Like the old Buf callback: 32-bit offset arithmetic, clean=true, and
    // exactly 16 requests per Load Original. A missing callback is a no-op.
    std::uint8_t (*read)(void*, std::uint32_t offset, bool clean) = nullptr;
};

struct BatchModel {
    bool recurse = true;
    bool extract_all = true;
    std::wstring source_directory, log_directory, extraction_directory;
    std::wstring formats = L"*";
    std::uint32_t workers = 1;
    std::uint32_t minimum_value = 2048, maximum_value = 200;
    int minimum_unit = 0, maximum_unit = 2;
    VideoRangeModel video;
    bool auto_repair = false;
    bool repair_existing = false;
};

ModalResult show_database_submit(const DialogContext&, DatabaseSubmitModel&) noexcept;
ModalResult show_terms(const DialogContext&, TermsModel&) noexcept;
ModalResult show_note(const DialogContext&, NoteModel&) noexcept;
ModalResult show_overlay(const DialogContext&, OverlayModel&, const OverlayAction&) noexcept;
// The caller initializes STA COM before this modal call, as for NativeShell.
ModalResult show_batch(const DialogContext&, BatchModel&) noexcept;

} // namespace jpeg_ui
