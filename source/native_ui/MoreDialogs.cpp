// JPEGsnoop original dialogs Copyright (C) 2017 Calvin Hass.
// Native Win32 port, GPL-2.0-or-later; original source files remain intact.
#include "MoreDialogs.h"
#include "DialogRuntime.h"
#include "../resource.h"
#include <array>
#include <cwchar>
#include <limits>
#include <new>
#include <stdexcept>
#include <utility>

namespace jpeg_ui {
namespace {

std::wstring hexadecimal(std::uint32_t value)
{
    std::array<wchar_t, 16> text{};
    const auto count = std::swprintf(text.data(), text.size(), L"0x%08X", static_cast<unsigned>(value));
    if (count != 10) throw std::runtime_error("offset formatting failed");
    return {text.data(), static_cast<std::size_t>(count)};
}

bool offset_number(std::wstring value, unsigned base, std::uint32_t& output)
{
    // General.cpp::Str2Uint32 semantics, including empty=>0, unsigned-long
    // saturation and CString::Mid(2,20) after a hexadecimal 0x prefix.
    for (auto& ch : value)
        if (ch >= L'a' && ch <= L'f') ch = static_cast<wchar_t>(ch - L'a' + L'A');
    if (base == 16 && value.size() >= 2 && value[0] == L'0' && (value[1] == L'x' || value[1] == L'X'))
        value = value.substr(2, 20);
    if (base != 10 && base != 16) return false;
    std::uint32_t parsed = 0;
    const auto maximum = (std::numeric_limits<std::uint32_t>::max)();
    for (const auto ch : value) {
        unsigned digit;
        if (ch >= L'0' && ch <= L'9') digit = static_cast<unsigned>(ch - L'0');
        else if (base == 16 && ch >= L'A' && ch <= L'F') digit = static_cast<unsigned>(ch - L'A') + 10;
        else return false;
        if (digit >= base) return false;
        if (parsed > (maximum - digit) / base) parsed = maximum;
        else parsed = parsed * base + digit;
    }
    output = parsed;
    return true;
}

template<class Action>
void radio_group(HWND dialog, int first_id, Action action)
{
    // Preserve the original resource's Z-order and WS_GROUP boundaries.
    // Offset's Decimal control precedes its Hex group; changing the resource
    // or treating the two numeric IDs as a contiguous group changes old UI.
    auto item = detail::control(dialog, first_id);
    int radio_index = 0;
    bool first = true;
    while (item) {
        const auto style = static_cast<DWORD>(GetWindowLongPtrW(item, GWL_STYLE));
        if (!first && (style & WS_GROUP)) break;
        if (SendMessageW(item, WM_GETDLGCODE, 0, 0) & DLGC_RADIOBUTTON)
            action(item, radio_index++);
        first = false;
        item = GetWindow(item, GW_HWNDNEXT);
    }
}

class SettingsSession final : public detail::Session {
public:
    SettingsSession(const DialogContext& context, SettingsModel& model, const SettingsActions& actions) noexcept
        : Session(context), model_(model), actions_(actions) {}
private:
    SettingsModel& model_;
    const SettingsActions& actions_;
    void output() {
        detail::set_text(window_, IDC_DB_DIR, model_.database_directory);
        detail::set_unsigned(window_, IDC_RPTERRMAX_SCANDECODE, model_.maximum_scan_errors);
    }
    bool initialize() override { output(); return true; }
    bool accept() override {
        model_.database_directory = detail::get_text(window_, IDC_DB_DIR);
        return detail::get_unsigned(window_, IDC_RPTERRMAX_SCANDECODE, model_.maximum_scan_errors,
                                    context_.application_caption);
    }
    bool command(WORD id, WORD notification, HWND) override {
        if (notification != BN_CLICKED) return false;
        if (id == IDC_DB_DIR_BROWSE) {
            std::wstring selected;
            if (actions_.browse_directory(actions_.context, window_, L"Please select folder for User Database", selected)
                && !selected.empty()) {
                model_.database_directory = std::move(selected);
                output();
            }
            return true;
        }
        if (id == IDC_DB_DIR_DEFAULT) {
            model_.database_directory = actions_.default_directory(actions_.context);
            output();
            return true;
        }
        if (id == IDC_COACH_RESET) {
            actions_.reset_coach(actions_.context);
            return true;
        }
        return false;
    }
};

class OffsetSession final : public detail::Session {
public:
    OffsetSession(const DialogContext& context, OffsetModel& model) noexcept : Session(context), model_(model) {}
private:
    OffsetModel& model_;
    unsigned base_ = 16;
    int radio_ = 0;
    std::wstring text_;
    void input() {
        text_ = detail::get_text(window_, IDC_OFFSETVAL);
        radio_ = -1;
        radio_group(window_, IDC_BASEH, [&](HWND item, int index) {
            if (SendMessageW(item, BM_GETCHECK, 0, 0) != BST_UNCHECKED) radio_ = index;
        });
    }
    void output() {
        detail::set_text(window_, IDC_OFFSETVAL, text_);
        radio_group(window_, IDC_BASEH, [&](HWND item, int index) {
            SendMessageW(item, BM_SETCHECK, index == radio_ ? BST_CHECKED : BST_UNCHECKED, 0);
        });
    }
    void format() { text_ = base_ == 16 ? hexadecimal(model_.value) : std::to_wstring(model_.value); }
    bool parse() {
        if (offset_number(text_, base_, model_.value)) return true;
        message(base_ == 16 ? L"Invalid hex string" : L"Invalid decimal string");
        return false;
    }
    bool initialize() override { format(); output(); return true; }
    bool accept() override { input(); return parse(); }
    bool command(WORD id, WORD notification, HWND) override {
        if (notification != BN_CLICKED || (id != IDC_BASEH && id != IDC_BASED)) return false;
        input();
        const unsigned next = id == IDC_BASEH ? 16U : 10U;
        if (base_ != next) {
            const bool valid = parse();
            base_ = next;
            if (!valid) model_.value = 0;
        }
        // Clicking the already-selected base discards an uncommitted edit,
        // as the original handler always calls OffsetNum2Str/UpdateData(FALSE).
        format();
        output();
        return true;
    }
};

class DecodeDetailSession final : public detail::Session {
public:
    DecodeDetailSession(const DialogContext& context, DecodeDetailModel& model) noexcept : Session(context), model_(model) {}
private:
    DecodeDetailModel& model_;
    void output() {
        detail::set_unsigned(window_, IDC_EDIT1, model_.mcu_x);
        detail::set_unsigned(window_, IDC_EDIT2, model_.mcu_y);
        detail::set_unsigned(window_, IDC_EDIT3, model_.mcu_length);
        detail::set_check(window_, IDC_CHECK1, model_.enabled);
    }
    bool initialize() override { output(); return true; }
    bool accept() override {
        if (!detail::get_unsigned(window_, IDC_EDIT1, model_.mcu_x, context_.application_caption) ||
            !detail::get_unsigned(window_, IDC_EDIT2, model_.mcu_y, context_.application_caption) ||
            !detail::get_unsigned(window_, IDC_EDIT3, model_.mcu_length, context_.application_caption)) return false;
        model_.enabled = detail::get_check(window_, IDC_CHECK1);
        return true;
    }
    bool command(WORD id, WORD notification, HWND) override {
        if (id != IDC_BTN_LOAD || notification != BN_CLICKED) return false;
        model_.mcu_x = model_.load_x;
        model_.mcu_y = model_.load_y;
        model_.mcu_length = model_.load_length;
        model_.enabled = true;
        output();
        return true;
    }
};

class LookupSession final : public detail::Session {
public:
    LookupSession(const DialogContext& context, LookupModel& model, const LookupAction& action) noexcept
        : Session(context), model_(model), action_(action) {}
private:
    LookupModel& model_;
    const LookupAction& action_;
    std::wstring range_x_, range_y_;
    void output() {
        detail::set_unsigned(window_, IDC_X, model_.pixel_x);
        detail::set_unsigned(window_, IDC_Y, model_.pixel_y);
        detail::set_text(window_, IDC_OFFSET, model_.offset_text);
        detail::set_text(window_, IDC_RNGX, range_x_);
        detail::set_text(window_, IDC_RNGY, range_y_);
    }
    bool input() {
        if (!detail::get_unsigned(window_, IDC_X, model_.pixel_x, context_.application_caption) ||
            !detail::get_unsigned(window_, IDC_Y, model_.pixel_y, context_.application_caption)) return false;
        model_.offset_text = detail::get_text(window_, IDC_OFFSET);
        range_x_ = detail::get_text(window_, IDC_RNGX);
        range_y_ = detail::get_text(window_, IDC_RNGY);
        return true;
    }
    bool initialize() override {
        // The actual constructor uses unsigned width-1/height-1, including
        // its wraparound spelling when a caller supplies zero dimensions.
        range_x_ = L"(0.." + std::to_wstring(model_.width - 1U) + L")";
        range_y_ = L"(0.." + std::to_wstring(model_.height - 1U) + L")";
        output();
        return true;
    }
    bool accept() override { return input(); }
    bool command(WORD id, WORD notification, HWND) override {
        if (id != IDC_BTN_CALC || notification != BN_CLICKED) return false;
        // Original Recalc ignores a FALSE return from UpdateData(TRUE).
        // Preserve its continuation with partially transferred/stale values.
        (void)input();
        if (model_.pixel_x > model_.width - 1U) {
            message(L"Pixel X coord out of range");
        } else if (model_.pixel_y > model_.height - 1U) {
            message(L"Pixel Y coord out of range");
        } else if (action_.lookup) {
            std::uint32_t byte = 0, bit = 0;
            action_.lookup(action_.context, model_.pixel_x, model_.pixel_y, byte, bit);
            model_.offset_text = hexadecimal(byte) + L" : " + std::to_wstring(bit);
            output();
        }
        return true;
    }
};

class DatabaseManageSession final : public detail::Session {
public:
    DatabaseManageSession(const DialogContext& context, DatabaseManageModel& model) noexcept : Session(context), model_(model) {}
private:
    DatabaseManageModel& model_;
    HWND list_ = nullptr;
    bool accept() override {
        model_.on_accept();
        return true;
    }
    bool initialize() override {
        list_ = detail::control(window_, IDC_LIST);
        const std::array<int, 3> tabs{150, 250, 300};
        if (!SendMessageW(list_, LB_SETTABSTOPS, tabs.size(), reinterpret_cast<LPARAM>(tabs.data())))
            throw std::runtime_error("database list tab stops");
        model_.remaining_indices.clear();
        model_.remaining_indices.reserve(model_.rows.size());
        for (std::size_t index = 0; index < model_.rows.size(); ++index) {
            const auto& row = model_.rows[index];
            const auto text = L"Make: [" + row.make + L"]\tModel: [" + row.model + L"]\tQual: [" + row.quality + L"]";
            const auto position = SendMessageW(list_, LB_ADDSTRING, 0, reinterpret_cast<LPARAM>(text.c_str()));
            if (position == LB_ERR || position == LB_ERRSPACE) throw std::bad_alloc();
            model_.remaining_indices.push_back(static_cast<std::uint32_t>(index));
            SendMessageW(list_, LB_SETITEMDATA, static_cast<WPARAM>(position), static_cast<LPARAM>(index));
        }
        return true;
    }
    bool command(WORD id, WORD notification, HWND) override {
        if (notification != BN_CLICKED) return false;
        if (id == IDC_REMOVE) {
            const auto position = SendMessageW(list_, LB_GETCURSEL, 0, 0);
            if (position != LB_ERR) {
                if (position < 0 || static_cast<std::size_t>(position) >= model_.remaining_indices.size())
                    throw std::runtime_error("database list index");
                SendMessageW(list_, LB_DELETESTRING, static_cast<WPARAM>(position), 0);
                model_.remaining_indices.erase(model_.remaining_indices.begin() + position);
            }
            return true;
        }
        if (id == IDC_REMOVEALL) {
            model_.remaining_indices.clear();
            SendMessageW(list_, LB_RESETCONTENT, 0, 0);
            return true;
        }
        return false;
    }
};

} // namespace

ModalResult show_settings(const DialogContext& context, SettingsModel& model, const SettingsActions& actions) noexcept
{
    if (!actions.browse_directory || !actions.default_directory || !actions.reset_coach)
        return {-1, ERROR_INVALID_PARAMETER};
    SettingsSession session(context, model, actions);
    return session.run(IDD_SETTINGSDLG);
}

ModalResult show_offset(const DialogContext& context, OffsetModel& model) noexcept
{
    OffsetSession session(context, model);
    return session.run(IDD_OFFSETDLG);
}

ModalResult show_decode_detail(const DialogContext& context, DecodeDetailModel& model) noexcept
{
    DecodeDetailSession session(context, model);
    return session.run(IDD_DECODEDETAILDLG);
}

ModalResult show_lookup(const DialogContext& context, LookupModel& model, const LookupAction& action) noexcept
{
    LookupSession session(context, model, action);
    return session.run(IDD_LOOKUP);
}

ModalResult show_database_manage(const DialogContext& context, DatabaseManageModel& model) noexcept
{
    if (!model.on_accept || model.rows.size() > static_cast<std::size_t>((std::numeric_limits<int>::max)()))
        return {-1, ERROR_INVALID_PARAMETER};
    DatabaseManageSession session(context, model);
    return session.run(IDD_DBMANAGEDLG);
}

} // namespace jpeg_ui
