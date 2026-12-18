// JPEGsnoop native UI migration: resource-based modal dialogs.
// Behavioral reference: the original GPL-2.0-or-later dialog implementations
// by Calvin Hass and the modern VideoRangeDlg implementation in this tree.
// This first cohort contains four dialogs, not the complete application UI.
#pragma once

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <cstdint>
#include <string>

namespace jpeg_ui {

// The caller owns both handles for the complete synchronous modal call.
// resources supplies the original RT_DIALOG/font/icon payloads. It may be a
// resource-only module in a qualification host or the application HINSTANCE.
struct DialogContext {
    HINSTANCE resources = nullptr;
    HWND owner = nullptr;
    const wchar_t* application_caption = L"JPEGsnoop";
    // The complete application centers newly created system dialogs on their
    // owner. Standalone resource hosts may retain the OS placement policy.
    bool center_system_dialogs = false;
};

struct ModalResult {
    INT_PTR value = -1;
    DWORD error = ERROR_SUCCESS;
    bool accepted() const noexcept { return value == IDOK; }
    bool cancelled() const noexcept { return value == IDCANCEL; }
    bool failed() const noexcept { return value == -1; }
};

struct AboutModel {
    std::wstring version;
};

struct ExportJpegModel {
    bool overlays = false;
    bool insert_dht = false;
    std::wstring offset_start;
    bool force_eoi = false;
    bool ignore_eoi = false;
    bool force_soi = false;
    bool extract_all = false;
};

enum class TiffFormat : int { none = -1, rgb8 = 0, rgb16 = 1, ycc8 = 2 };

struct ExportTiffModel {
    TiffFormat format = TiffFormat::rgb8;
    std::wstring filename;
};

struct VideoRangeModel {
    std::uint32_t minimum_value = 2048;
    std::uint32_t maximum_value = 20;
    int minimum_unit = 0;
    int maximum_unit = 3;
};

const wchar_t* architecture_name() noexcept;
ModalResult show_about(const DialogContext&, const AboutModel&) noexcept;
ModalResult show_export_jpeg(const DialogContext&, ExportJpegModel&) noexcept;
ModalResult show_export_tiff(const DialogContext&, ExportTiffModel&) noexcept;
ModalResult show_video_range(const DialogContext&, VideoRangeModel&) noexcept;

// Cancel contracts deliberately follow the old dialog objects:
// - JPEG: no edit is transferred on Cancel.
// - TIFF: initialization resets format to RGB8 even if the user later cancels.
// - Video: each attempted OK transfers values in DDX order before range/unit
//   validation. A subsequent Cancel retains those transferred object values.
// The outer caller decides whether to apply a returned model to core state.

} // namespace jpeg_ui
