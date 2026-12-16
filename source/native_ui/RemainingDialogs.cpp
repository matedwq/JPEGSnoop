// Native resource dialogs; original behavior Copyright (C) 2017 Calvin Hass.
// GPL-2.0-or-later. No framework globals, window wrappers or data exchange.
#include "RemainingDialogs.h"
#include "DialogRuntime.h"
#include "FormatSelectDialog.h"
#include "../ExportSizeRange.h"
#include "../NativeShell.h"
#include "../resource.h"
#include <algorithm>
#include <array>
#include <cwchar>
#include <cwctype>
#include <new>
#include <string_view>
#include <system_error>
#include <vector>

namespace jpeg_ui {
namespace {
using detail::control;
using detail::get_check;
using detail::get_text;
using detail::get_unsigned;
using detail::set_check;
using detail::set_text;
using detail::set_unsigned;

template<class SessionType, class... Arguments>
ModalResult modal(WORD id, const DialogContext& context, Arguments&&... arguments) noexcept
{
    try {
        SessionType session(context, std::forward<Arguments>(arguments)...);
        return session.run(id);
    } catch (const std::bad_alloc&) { return {-1, ERROR_NOT_ENOUGH_MEMORY}; }
      catch (const std::system_error& error) { return {-1, static_cast<DWORD>(error.code().value())}; }
      catch (...) { return {-1, ERROR_UNHANDLED_EXCEPTION}; }
}

void require_child(const ModalResult& result)
{
    if (result.failed()) throw std::system_error(static_cast<int>(
        result.error ? result.error : ERROR_INVALID_DATA), std::system_category());
}

class DatabaseSubmit final : public detail::Session {
public:
    DatabaseSubmit(const DialogContext& context, DatabaseSubmitModel& model) : Session(context), model_(model) {}
private:
    DatabaseSubmitModel& model_;
    bool initialize() override {
        set_text(window_, IDC_SIG, model_.signature);
        set_text(window_, IDC_MODEL, model_.model);
        set_text(window_, IDC_SOFTWARE, model_.software);
        set_text(window_, IDC_MAKE, model_.make);
        set_text(window_, IDC_QUAL, model_.quality);
        set_text(window_, IDC_USER_SOFTWARE, model_.user_software);
        constexpr int ids[]{IDC_RADIO_CAM, IDC_RADIO_SW, IDC_RADIO_UNKNOWN};
        for (int i = 0; i != 3; ++i) set_check(window_, ids[i], model_.source == i);
        set_text(window_, IDC_NOTES, model_.notes);
        return true;
    }
    void exchange() {
        model_.signature = get_text(window_, IDC_SIG);
        model_.model = get_text(window_, IDC_MODEL);
        model_.software = get_text(window_, IDC_SOFTWARE);
        model_.make = get_text(window_, IDC_MAKE);
        model_.quality = get_text(window_, IDC_QUAL);
        model_.user_software = get_text(window_, IDC_USER_SOFTWARE);
        model_.source = -1;
        constexpr int ids[]{IDC_RADIO_CAM, IDC_RADIO_SW, IDC_RADIO_UNKNOWN};
        for (int i = 0; i != 3; ++i) if (get_check(window_, ids[i])) model_.source = i;
        model_.notes = get_text(window_, IDC_NOTES);
    }
    bool accept() override {
        exchange();
        if (model_.source == 1 && model_.user_software.empty()) {
            message(L"You indicated that this file is processed. Please enter software name.");
            return false;
        }
        exchange();
        return true;
    }
};

constexpr wchar_t terms_text[] =
    L"JPEGsnoop\r\nCopyright (C) 2018 Calvin Hass\r\n\r\n"
    L"This program is free software; you can redistribute it and/or modify\r\n"
    L"it under the terms of the GNU General Public License as published by\r\n"
    L"the Free Software Foundation; either version 2 of the License, or\r\n"
    L"(at your option) any later version.\r\n\r\n"
    L"This program is distributed in the hope that it will be useful,\r\n"
    L"but WITHOUT ANY WARRANTY; without even the implied warranty of\r\n"
    L"MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the\r\n"
    L"GNU General Public License for more details.\r\n\r\n"
    L"You should have received a copy of the GNU General Public License\r\n"
    L"along with this program.  If not, see <http://www.gnu.org/licenses/>.\r\n";

class Terms final : public detail::Session {
public:
    Terms(const DialogContext& context, TermsModel& model) : Session(context), model_(model) {}
private:
    TermsModel& model_;
    bool initialize() override {
        set_text(window_, IDC_EULA, terms_text);
        set_check(window_, IDC_EULA_OK, model_.agreed);
        return true;
    }
    bool accept() override {
        model_.agreed = get_check(window_, IDC_EULA_OK);
        if (!model_.agreed) { message(L"You need to agree to the terms or else click EXIT"); return false; }
        return true;
    }
};

class Note final : public detail::Session {
public:
    Note(const DialogContext& context, NoteModel& model) : Session(context), model_(model) {}
private:
    NoteModel& model_;
    bool initialize() override {
        set_text(window_, IDC_MSG, model_.message);
        set_check(window_, IDC_COACH_OFF, model_.coach_off);
        return true;
    }
    bool accept() override {
        model_.message = get_text(window_, IDC_MSG);
        model_.coach_off = get_check(window_, IDC_COACH_OFF);
        return true;
    }
};

class Overlay final : public detail::Session {
public:
    Overlay(const DialogContext& context, OverlayModel& model, const OverlayAction& action)
        : Session(context), model_(model), action_(action) {
        if (model_.initialize_offset) {
            wchar_t text[16]{};
            std::swprintf(text, std::size(text), L"0x%08X", static_cast<unsigned>(model_.offset));
            offset_ = text;
        }
    }
private:
    OverlayModel& model_;
    const OverlayAction& action_;
    std::wstring offset_, current_hex_, current_binary_;
    void display() {
        set_text(window_, IDC_OVRPOS, offset_);
        set_text(window_, IDC_OVRCUR, current_hex_);
        set_text(window_, IDC_OVRNEW, model_.replacement_hex);
        set_unsigned(window_, IDC_OVRLEN, model_.length);
        set_check(window_, IDC_OVREN, model_.enabled);
        set_text(window_, IDC_OVRCURBIN, current_binary_);
    }
    bool exchange() {
        offset_ = get_text(window_, IDC_OVRPOS);
        current_hex_ = get_text(window_, IDC_OVRCUR);
        model_.replacement_hex = get_text(window_, IDC_OVRNEW);
        if (!get_unsigned(window_, IDC_OVRLEN, model_.length, context_.application_caption)) return false;
        model_.enabled = get_check(window_, IDC_OVREN);
        current_binary_ = get_text(window_, IDC_OVRCURBIN);
        return true;
    }
    void load() {
        if (!action_.read) return;
        (void)exchange(); // The original Load continues after failed exchange.
        static_assert(sizeof(unsigned long) == 4, "original Windows strtoul width");
        model_.offset = static_cast<std::uint32_t>(std::wcstoul(offset_.c_str(), nullptr, 16));
        std::array<std::uint8_t, 16> bytes{};
        for (std::uint32_t i = 0; i != bytes.size(); ++i)
            bytes[i] = action_.read(action_.context, model_.offset + i, true);
        wchar_t text[80]{};
        std::swprintf(text, std::size(text), L"0x %02X %02X %02X %02X %02X %02X %02X %02X ...",
            static_cast<unsigned>(bytes[0]), static_cast<unsigned>(bytes[1]),
            static_cast<unsigned>(bytes[2]), static_cast<unsigned>(bytes[3]),
            static_cast<unsigned>(bytes[4]), static_cast<unsigned>(bytes[5]),
            static_cast<unsigned>(bytes[6]), static_cast<unsigned>(bytes[7]));
        current_hex_ = text;
        current_binary_ = L"0b ";
        for (unsigned i = 0; i != 8; ++i) {
            for (int bit = 7; bit >= 0; --bit) current_binary_ += (bytes[i] & (1U << bit)) ? L'1' : L'0';
            current_binary_ += L' ';
        }
        current_binary_ += L" ...";
        display();
    }
    bool initialize() override {
        display();
        if (!SetWindowPos(window_, nullptr, 50, 50, 0, 0, SWP_NOSIZE))
            throw std::system_error(static_cast<int>(GetLastError()), std::system_category());
        load();
        return true;
    }
    bool complete(bool apply) {
        (void)exchange();
        model_.offset = static_cast<std::uint32_t>(std::wcstoul(offset_.c_str(), nullptr, 16));
        model_.apply = apply;
        return exchange();
    }
    bool accept() override { return complete(false); }
    bool command(WORD id, WORD code, HWND) override {
        if (code != BN_CLICKED) return false;
        if (id == IDC_OVR_LOAD) { load(); return true; }
        if (id == IDC_APPLY) { if (complete(true)) EndDialog(window_, IDOK); return true; }
        return false;
    }
};

std::wstring canonical_directory(const std::wstring& requested)
{
    const DWORD needed = GetFullPathNameW(requested.c_str(), 0, nullptr, nullptr);
    if (!needed) return {};
    std::vector<wchar_t> full(static_cast<std::size_t>(needed) + 1, 0);
    const DWORD length = GetFullPathNameW(requested.c_str(), static_cast<DWORD>(full.size()), full.data(), nullptr);
    if (!length || length >= full.size()) return {};
    std::wstring ancestor(full.data(), length);
    std::vector<std::wstring> missing;
    while (GetFileAttributesW(ancestor.c_str()) == INVALID_FILE_ATTRIBUTES) {
        const auto slash = ancestor.find_last_of(L"\\/");
        if (slash == std::wstring::npos || slash + 1 == ancestor.size()) return {};
        missing.push_back(ancestor.substr(slash + 1));
        ancestor.resize(slash == 2 && ancestor.size() >= 3 && ancestor[1] == L':' ? 3 : slash);
    }
    const HANDLE handle = CreateFileW(ancestor.c_str(), FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    if (handle == INVALID_HANDLE_VALUE) return {};
    struct Close { HANDLE value; ~Close() { CloseHandle(value); } } close{handle};
    const DWORD needed_resolved = GetFinalPathNameByHandleW(handle, nullptr, 0, FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);
    std::vector<wchar_t> resolved(static_cast<std::size_t>(needed_resolved) + 1, 0);
    const DWORD copied = needed_resolved ? GetFinalPathNameByHandleW(handle, resolved.data(),
        static_cast<DWORD>(resolved.size()), FILE_NAME_NORMALIZED | VOLUME_NAME_DOS) : 0;
    if (!copied || copied >= resolved.size()) return {};
    std::wstring result(resolved.data(), copied);
    if (result.compare(0, 8, L"\\\\?\\UNC\\") == 0) result = L"\\\\" + result.substr(8);
    else if (result.compare(0, 4, L"\\\\?\\") == 0) result.erase(0, 4);
    for (auto it = missing.rbegin(); it != missing.rend(); ++it) {
        if (!result.empty() && result.back() != L'\\') result += L'\\';
        result += *it;
    }
    while (result.size() > 3 && result.back() == L'\\') result.pop_back();
    return result;
}

bool same_or_subdirectory(const std::wstring& parent, const std::wstring& possible_child)
{
    if (parent.empty() || possible_child.empty()) return false;
    if (CompareStringOrdinal(parent.c_str(), static_cast<int>(parent.size()), possible_child.c_str(),
        static_cast<int>(possible_child.size()), TRUE) == CSTR_EQUAL) return true;
    auto prefix = parent;
    if (prefix.back() != L'\\') prefix += L'\\';
    return possible_child.size() > prefix.size() && CompareStringOrdinal(prefix.c_str(),
        static_cast<int>(prefix.size()), possible_child.c_str(), static_cast<int>(prefix.size()), TRUE) == CSTR_EQUAL;
}

void trim(std::wstring& value)
{
    const auto space = [](wchar_t ch) { return std::iswspace(ch) != 0; };
    const auto first = std::find_if_not(value.begin(), value.end(), space);
    if (first == value.end()) { value.clear(); return; }
    const auto last = std::find_if_not(value.rbegin(), value.rend(), space).base();
    value = std::wstring(first, last);
}

class Batch final : public detail::Session {
public:
    Batch(const DialogContext& context, BatchModel& model) : Session(context), model_(model) {}
private:
    BatchModel& model_;
    void display() {
        set_check(window_, IDC_CHECK_SUBDIRS, model_.recurse);
        set_text(window_, IDC_EDIT_DIR_SRC, model_.source_directory);
        set_text(window_, IDC_EDIT_DIR_DST, model_.log_directory);
        set_text(window_, IDC_EDIT_DIR_EXTRACT, model_.extraction_directory);
        set_text(window_, IDC_EDIT_FORMATS, model_.formats);
        set_unsigned(window_, IDC_EDIT_WORKERS, model_.workers);
        set_unsigned(window_, IDC_EDIT_MIN_EXPORT_VALUE, model_.minimum_value);
        set_unsigned(window_, IDC_EDIT_EXPORT_LIMIT_MB, model_.maximum_value);
        SendMessageW(control(window_, IDC_COMBO_MIN_EXPORT_UNIT), CB_SETCURSEL, static_cast<WPARAM>(model_.minimum_unit), 0);
        SendMessageW(control(window_, IDC_COMBO_MAX_EXPORT_UNIT), CB_SETCURSEL, static_cast<WPARAM>(model_.maximum_unit), 0);
        set_check(window_, IDC_CHECK_JPEG_AUTO_REPAIR, model_.auto_repair);
        set_check(window_, IDC_CHECK_REPAIR_EXISTING, model_.repair_existing);
    }
    bool exchange() {
        model_.recurse = get_check(window_, IDC_CHECK_SUBDIRS);
        model_.source_directory = get_text(window_, IDC_EDIT_DIR_SRC);
        model_.log_directory = get_text(window_, IDC_EDIT_DIR_DST);
        model_.extraction_directory = get_text(window_, IDC_EDIT_DIR_EXTRACT);
        model_.formats = get_text(window_, IDC_EDIT_FORMATS);
        if (!get_unsigned(window_, IDC_EDIT_WORKERS, model_.workers, context_.application_caption)) return false;
        if (model_.workers < 1 || model_.workers > 128) {
            message(L"Please enter an integer between 1 and 128.");
            const auto edit = control(window_, IDC_EDIT_WORKERS);
            SetFocus(edit); SendMessageW(edit, EM_SETSEL, 0, -1);
            return false;
        }
        if (!get_unsigned(window_, IDC_EDIT_MIN_EXPORT_VALUE, model_.minimum_value, context_.application_caption)) return false;
        if (!get_unsigned(window_, IDC_EDIT_EXPORT_LIMIT_MB, model_.maximum_value, context_.application_caption)) return false;
        model_.minimum_unit = static_cast<int>(SendMessageW(control(window_, IDC_COMBO_MIN_EXPORT_UNIT), CB_GETCURSEL, 0, 0));
        model_.maximum_unit = static_cast<int>(SendMessageW(control(window_, IDC_COMBO_MAX_EXPORT_UNIT), CB_GETCURSEL, 0, 0));
        model_.auto_repair = get_check(window_, IDC_CHECK_JPEG_AUTO_REPAIR);
        model_.repair_existing = get_check(window_, IDC_CHECK_REPAIR_EXISTING);
        return true;
    }
    bool initialize() override {
        display();
        constexpr const wchar_t* units[]{L"Bytes (B)", L"KiB", L"MiB", L"GiB"};
        for (const auto text : units) {
            SendMessageW(control(window_, IDC_COMBO_MIN_EXPORT_UNIT), CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(text));
            SendMessageW(control(window_, IDC_COMBO_MAX_EXPORT_UNIT), CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(text));
        }
        SendMessageW(control(window_, IDC_COMBO_MIN_EXPORT_UNIT), CB_SETCURSEL, static_cast<WPARAM>(model_.minimum_unit), 0);
        SendMessageW(control(window_, IDC_COMBO_MAX_EXPORT_UNIT), CB_SETCURSEL, static_cast<WPARAM>(model_.maximum_unit), 0);
        return true;
    }
    bool accept() override {
        if (!exchange()) return false;
        if (model_.minimum_unit < 0 || model_.maximum_unit < 0 ||
            !modernexport::ValidUnit(static_cast<unsigned>(model_.minimum_unit)) || !modernexport::ValidUnit(static_cast<unsigned>(model_.maximum_unit))) {
            message(L"Select a valid export size unit for both limits."); return false;
        }
        const auto minimum = modernexport::ToBytes(model_.minimum_value, model_.minimum_unit);
        const auto maximum = modernexport::ToBytes(model_.maximum_value, model_.maximum_unit);
        if (!model_.repair_existing && maximum && minimum > maximum) {
            message(L"Minimum extracted file size cannot exceed the maximum."); return false;
        }
        const auto video_minimum = modernexport::ToBytes(model_.video.minimum_value, model_.video.minimum_unit);
        const auto video_maximum = modernexport::ToBytes(model_.video.maximum_value, model_.video.maximum_unit);
        if (!model_.repair_existing && video_maximum && video_minimum > video_maximum) {
            message(L"Check the separate Video export range: minimum exceeds maximum."); return false;
        }
        trim(model_.source_directory); trim(model_.log_directory); trim(model_.extraction_directory);
        if (model_.source_directory.empty() || model_.extraction_directory.empty() ||
            (!model_.repair_existing && model_.log_directory.empty())) {
            message(model_.repair_existing ? L"JPEG Repair requires an input JPG folder and an extraction destination."
                : L"Select input, log and extraction directories."); return false;
        }
        if (model_.repair_existing && model_.log_directory.empty()) model_.log_directory = model_.source_directory;
        if (!model_.repair_existing) {
            const auto source = canonical_directory(model_.source_directory);
            const auto extraction = canonical_directory(model_.extraction_directory);
            if (source.empty() || extraction.empty()) {
                message(L"Unable to resolve the input or extraction directory. Check that the paths are accessible."); return false;
            }
            if (same_or_subdirectory(source, extraction) || same_or_subdirectory(extraction, source)) {
                message(L"Input and extraction directories must not overlap (including junctions and symbolic links). Choose an independent output folder.");
                return false;
            }
        }
        model_.extract_all = true;
        // The original base OnOK exchanges the controls again after the
        // derived validation. Preserve that observable model order exactly.
        return exchange();
    }
    bool command(WORD id, WORD code, HWND) override {
        if (code != BN_CLICKED) return false;
        if (id == IDC_CHECK_REPAIR_EXISTING) {
            if (!exchange()) return true;
            constexpr int ids[]{IDC_BTN_FORMATS, IDC_BTN_VIDEO_RANGE, IDC_CHECK_JPEG_AUTO_REPAIR,
                IDC_EDIT_FORMATS, IDC_EDIT_EXPORT_LIMIT_MB, IDC_EDIT_MIN_EXPORT_VALUE,
                IDC_COMBO_MIN_EXPORT_UNIT, IDC_COMBO_MAX_EXPORT_UNIT};
            for (const auto item : ids) EnableWindow(control(window_, item), !model_.repair_existing);
            return true;
        }
        if (id == IDC_BTN_VIDEO_RANGE) {
            auto video = model_.video;
            auto context = context_; context.owner = window_;
            const auto result = show_video_range(context, video);
            require_child(result);
            if (result.accepted()) model_.video = video;
            return true;
        }
        if (id == IDC_BTN_FORMATS) {
            (void)exchange();
            FormatSelectModel formats{model_.formats};
            auto context = context_; context.owner = window_;
            const auto result = show_format_select(context, formats);
            require_child(result);
            if (result.accepted()) { model_.formats = std::move(formats.selection); display(); }
            return true;
        }
        const bool source = id == IDC_BTN_DIR_SRC_BROWSE;
        const bool log = id == IDC_BTN_DIR_DST_BROWSE;
        if (!source && !log && id != IDC_BTN_DIR_EXTRACT_BROWSE) return false;
        (void)exchange();
        auto& current = source ? model_.source_directory : log ? model_.log_directory : model_.extraction_directory;
        const wchar_t* prompt = source ? L"Select input image folder" : log ? L"Select output log folder" : L"Select extracted image destination";
        std::wstring selected;
        if (jpeg_shell::browse_batch(prompt, current, selected) == jpeg_shell::FolderStatus::selected && !selected.empty()) {
            current = selected;
            if (source) model_.log_directory = selected;
            display();
        }
        return true;
    }
};
} // namespace

ModalResult show_database_submit(const DialogContext& context, DatabaseSubmitModel& model) noexcept
{ return modal<DatabaseSubmit>(IDD_DBSUBMITDLG, context, model); }
ModalResult show_terms(const DialogContext& context, TermsModel& model) noexcept
{ return modal<Terms>(IDD_TERMSDLG, context, model); }
ModalResult show_note(const DialogContext& context, NoteModel& model) noexcept
{ return modal<Note>(IDD_NOTEDLG, context, model); }
ModalResult show_overlay(const DialogContext& context, OverlayModel& model, const OverlayAction& action) noexcept
{ return modal<Overlay>(IDD_OVERLAYBUFDLG, context, model, action); }
ModalResult show_batch(const DialogContext& context, BatchModel& model) noexcept
{ return modal<Batch>(IDD_BATCHDLG, context, model); }

} // namespace jpeg_ui
