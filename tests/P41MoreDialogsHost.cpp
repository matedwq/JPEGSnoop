// Second native dialog cohort. The legacy variant is linked to the complete
// frozen product App/config through the existing generated test startup.
// No CJPEGsnoopApp/CSnoopConfig facade, model stub or dialog-source rewrite.
#ifdef P41_MORE_LEGACY
#include "stdafx.h"
#include "JPEGsnoop.h"
#include "SettingsDlg.h"
#include "OffsetDlg.h"
#include "DecodeDetailDlg.h"
#include "LookupDlg.h"
#include "DbManageDlg.h"
#else
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif
#include "native_ui/MoreDialogs.h"
#include "NativeShell.h"
#include "P41DialogProbeSupport.h"
#include <shlobj.h>
#include <shlwapi.h>
#include <array>
#include <cstdio>
#include <iterator>
#include <utility>
#include <vector>

namespace {
using p41_probe::Json;
using p41_probe::require;

struct CoreObservation {
    bool coach_reprocess = false;
    bool coach_decode = false;
    bool dirty = false;
    std::vector<std::uint32_t> lookup_calls;
};

void lookup(void* opaque, std::uint32_t x, std::uint32_t y, std::uint32_t& byte, std::uint32_t& bit)
{
    auto& state = *static_cast<CoreObservation*>(opaque);
    state.lookup_calls.push_back(x);
    state.lookup_calls.push_back(y);
    byte = 0x12340000U + x * 17U + y * 31U;
    bit = (x + 3U * y) % 8U;
}

#ifndef P41_MORE_LEGACY
bool browse(void*, HWND owner, std::wstring_view prompt, std::wstring& output)
{
    require(prompt == L"Please select folder for User Database", "database browse prompt");
    wchar_t title[64]{};
    GetWindowTextW(owner, title, static_cast<int>(std::size(title)));
    require(std::wstring_view(title) == L"JPEGsnoop Configuration", "database browse owner");
    return jpeg_shell::browse_database(owner, prompt, output) == jpeg_shell::FolderStatus::selected;
}

std::wstring default_directory(void*)
{
    // Test callback follows the real current-Windows branch used by
    // CSnoopConfig::GetDefaultDbDir. The directory is exclusively owned and
    // checked by the Python runner. This host does not persist preferences.
    wchar_t path[MAX_PATH]{};
    require(SHGetSpecialFolderPathW(nullptr, path, CSIDL_APPDATA, TRUE) != FALSE, "AppData path");
    require(PathAppendW(path, L"\\JPEGsnoop") != FALSE, "default database path");
    if (!CreateDirectoryW(path, nullptr)) require(GetLastError() == ERROR_ALREADY_EXISTS, "default database directory");
    const auto attributes = GetFileAttributesW(path);
    require(attributes != INVALID_FILE_ATTRIBUTES && (attributes & FILE_ATTRIBUTE_DIRECTORY), "default path is directory");
    return path;
}

void reset_coach(void* opaque)
{
    auto& state = *static_cast<CoreObservation*>(opaque);
    state.coach_reprocess = state.coach_decode = state.dirty = true;
}
#endif

#ifdef P41_MORE_LEGACY
class LegacyOwner {
public:
    LegacyOwner(HWND window, HINSTANCE resources) : previous_(AfxGetResourceHandle()), main_(AfxGetApp()->m_pMainWnd) {
        require(owner_.Attach(window) != FALSE, "attach original app owner");
        AfxGetApp()->m_pMainWnd = &owner_;
        AfxSetResourceHandle(resources);
    }
    ~LegacyOwner() {
        AfxSetResourceHandle(previous_);
        AfxGetApp()->m_pMainWnd = main_;
        owner_.Detach();
    }
    CWnd* get() noexcept { return &owner_; }
private:
    CWnd owner_;
    HINSTANCE previous_;
    CWnd* main_;
};
#endif

#ifndef P41_MORE_LEGACY
int contracts()
{
    jpeg_ui::SettingsModel settings{L"unchanged", 37};
    jpeg_ui::OffsetModel offset{41};
    jpeg_ui::DecodeDetailModel detail{3, 5, 7, true, 11, 13, 17};
    jpeg_ui::LookupModel lookup_model{19, 23, 29, 31, L"unchanged"};
    jpeg_ui::DatabaseManageModel database{{{L"make", L"model", L"quality"}}, {43}};
    CoreObservation core;
    const jpeg_ui::SettingsActions actions{&core, browse, default_directory, reset_coach};
    const auto check_all = [&](const jpeg_ui::DialogContext& context) {
        require(jpeg_ui::show_settings(context, settings, actions).failed(), "settings context");
        require(jpeg_ui::show_offset(context, offset).failed(), "offset context");
        require(jpeg_ui::show_decode_detail(context, detail).failed(), "detail context");
        require(jpeg_ui::show_lookup(context, lookup_model, {&core, lookup}).failed(), "lookup context");
        require(jpeg_ui::show_database_manage(context, database).failed(), "database context");
        require(settings.database_directory == L"unchanged" && settings.maximum_scan_errors == 37 && offset.value == 41,
                "settings/offset no pre-dialog mutation");
        require(detail.mcu_x == 3 && detail.mcu_y == 5 && detail.mcu_length == 7 && detail.enabled &&
                detail.load_x == 11 && detail.load_y == 13 && detail.load_length == 17, "detail no pre-dialog mutation");
        require(lookup_model.width == 19 && lookup_model.height == 23 && lookup_model.pixel_x == 29 &&
                lookup_model.pixel_y == 31 && lookup_model.offset_text == L"unchanged", "lookup no pre-dialog mutation");
        require(database.remaining_indices == std::vector<std::uint32_t>{43} && database.rows.size() == 1,
                "database no pre-dialog mutation");
        require(!core.coach_reprocess && !core.coach_decode && !core.dirty && core.lookup_calls.empty(), "no callbacks");
    };
    check_all({});
    std::puts("PASS invalid_context_five_dialogs");
    const jpeg_ui::DialogContext context{GetModuleHandleW(nullptr), nullptr};
    for (unsigned missing = 0; missing != 3; ++missing) {
        auto incomplete = actions;
        if (missing == 0) incomplete.browse_directory = nullptr;
        if (missing == 1) incomplete.default_directory = nullptr;
        if (missing == 2) incomplete.reset_coach = nullptr;
        const auto result = jpeg_ui::show_settings(context, settings, incomplete);
        require(result.failed() && result.error == ERROR_INVALID_PARAMETER, "missing settings callback");
    }
    std::puts("PASS missing_settings_callbacks_without_ui");
    check_all(context); // The native host has a manifest but no RT_DIALOG.
    std::puts("PASS missing_template_five_dialogs");
    std::puts("PASS native_more_dialog_contract cases=3");
    return 0;
}
#endif

std::pair<jpeg_ui::ModalResult, Json> show(std::wstring_view name, bool seeded,
                                         const jpeg_ui::DialogContext& context, CoreObservation& core)
{
    jpeg_ui::ModalResult result;
#ifdef P41_MORE_LEGACY
    LegacyOwner legacy_owner(context.owner, context.resources);
    require(theApp.m_pAppConfig != nullptr, "actual config missing");
    theApp.m_pAppConfig->bCoachReprocessAuto = false;
    theApp.m_pAppConfig->bCoachDecodeIdct = false;
    theApp.m_pAppConfig->Dirty(false);
#endif
    Json model;
    if (name == L"settings") {
        jpeg_ui::SettingsModel value{L"C:\\P41 fixture Ж\\existing db", seeded ? 17U : 25U};
#ifdef P41_MORE_LEGACY
        CSettingsDlg dialog(legacy_owner.get());
        dialog.m_strDbDir = value.database_directory.c_str();
        dialog.m_nRptErrMaxScanDecode = value.maximum_scan_errors;
        result.value = dialog.DoModal();
        value.database_directory = dialog.m_strDbDir.GetString();
        value.maximum_scan_errors = dialog.m_nRptErrMaxScanDecode;
        core.coach_reprocess = theApp.m_pAppConfig->bCoachReprocessAuto;
        core.coach_decode = theApp.m_pAppConfig->bCoachDecodeIdct;
        core.dirty = theApp.m_pAppConfig->bDirty;
#else
        const jpeg_ui::SettingsActions actions{&core, browse, default_directory, reset_coach};
        result = jpeg_ui::show_settings(context, value, actions);
#endif
        model.string("database_directory", value.database_directory);
        model.integer("maximum_scan_errors", value.maximum_scan_errors);
    } else if (name == L"offset") {
        jpeg_ui::OffsetModel value{seeded ? 0xffffffffU : 0x00012345U};
#ifdef P41_MORE_LEGACY
        COffsetDlg dialog(legacy_owner.get());
        dialog.SetOffset(value.value);
        result.value = dialog.DoModal();
        value.value = dialog.GetOffset();
#else
        result = jpeg_ui::show_offset(context, value);
#endif
        model.integer("value", value.value);
    } else if (name == L"decode-detail") {
        jpeg_ui::DecodeDetailModel value{3, 5, 11, seeded, 7, 9, 13};
#ifdef P41_MORE_LEGACY
        CDecodeDetailDlg dialog(legacy_owner.get());
        dialog.m_nMcuX = value.mcu_x;
        dialog.m_nMcuY = value.mcu_y;
        dialog.m_nMcuLen = value.mcu_length;
        dialog.m_bEn = value.enabled;
        dialog.m_nLoadMcuX = value.load_x;
        dialog.m_nLoadMcuY = value.load_y;
        dialog.m_nLoadMcuLen = value.load_length;
        result.value = dialog.DoModal();
        value.mcu_x = dialog.m_nMcuX;
        value.mcu_y = dialog.m_nMcuY;
        value.mcu_length = dialog.m_nMcuLen;
        value.enabled = dialog.m_bEn != FALSE;
#else
        result = jpeg_ui::show_decode_detail(context, value);
#endif
        model.integer("mcu_x", value.mcu_x);
        model.integer("mcu_y", value.mcu_y);
        model.integer("mcu_length", value.mcu_length);
        model.boolean("enabled", value.enabled);
        model.integer("load_x", value.load_x);
        model.integer("load_y", value.load_y);
        model.integer("load_length", value.load_length);
    } else if (name == L"lookup") {
        jpeg_ui::LookupModel value;
        value.width = seeded ? 0U : 64U;
        value.height = seeded ? 0U : 48U;
#ifdef P41_MORE_LEGACY
        CLookupDlg dialog(legacy_owner.get(), value.width, value.height);
        dialog.SetCbLookup(&core, lookup);
        result.value = dialog.DoModal();
#else
        result = jpeg_ui::show_lookup(context, value, {&core, lookup});
#endif
        // Original public contract exposes results through the callback and
        // visible controls, not through getters for its private edit fields.
        model.integer("width", value.width);
        model.integer("height", value.height);
    } else if (name == L"database-manage") {
        jpeg_ui::DatabaseManageModel value;
        if (!seeded) value.rows = {{L"Zulu camera", L"Model Z", L"Q90"},
                                  {L"Alpha software", L"", L"Custom"},
                                  {L"Камера 图像", L"Model Ω", L"Q75"}};
#ifdef P41_MORE_LEGACY
        CDbManageDlg dialog(legacy_owner.get());
        unsigned ignored_index = 17;
        for (const auto& row : value.rows) {
            dialog.InsertEntry(ignored_index++, CString(row.make.c_str()), CString(row.model.c_str()),
                               CString(row.quality.c_str()), CString(L"ignored signature"));
        }
        result.value = dialog.DoModal();
        CUIntArray remaining;
        dialog.GetRemainIndices(remaining);
        for (INT_PTR i = 0; i < remaining.GetCount(); ++i) value.remaining_indices.push_back(remaining.GetAt(i));
#else
        result = jpeg_ui::show_database_manage(context, value);
#endif
        model.numbers("remaining_indices", value.remaining_indices);
    } else throw std::runtime_error("unknown second-cohort dialog");
    return {result, std::move(model)};
}

} // namespace

// Called by the generated *actual* application startup in the legacy host.
// ExitProcess is performed by that startup after this observer returns, so
// the original app destructor cannot write registry preferences during tests.
int RunP41MoreDialogs(int argc, wchar_t** argv)
{
    try {
        require(argc == 6 && std::wstring_view(argv[1]) == L"--ui-cohort", "dialog probe arguments");
        require(std::wstring_view(argv[5]) == L"default" || std::wstring_view(argv[5]) == L"seeded", "dialog seed option");
        INITCOMMONCONTROLSEX controls{sizeof(controls), ICC_WIN95_CLASSES};
        require(InitCommonControlsEx(&controls) != FALSE, "common controls");
#ifndef P41_MORE_LEGACY
        // The actual legacy startup already calls AfxOleInit on this thread.
        p41_probe::Apartment apartment;
#endif
        p41_probe::Resources resources(argv[3]);
        p41_probe::Owner owner(GetModuleHandleW(nullptr), std::filesystem::path(argv[4]).parent_path());
        const jpeg_ui::DialogContext context{resources.get(), owner.get(), L"JPEGsnoop", true};
        CoreObservation core;
        const auto [result, model] = show(argv[2], std::wstring_view(argv[5]) == L"seeded", context, core);
        Json output;
        output.string("schema", L"jpeg-snoop-p41-more-dialog-result-v1");
        output.string("dialog", argv[2]);
        output.integer("result", result.value);
        output.integer("error", result.error);
        output.object("model", model);
        Json state;
        state.boolean("coach_reprocess", core.coach_reprocess);
        state.boolean("coach_decode", core.coach_decode);
        state.boolean("dirty", core.dirty);
        state.numbers("lookup_calls", core.lookup_calls);
        output.object("core", state);
        p41_probe::write_result(argv[4], output);
        return result.failed() ? 2 : 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "P41 more-dialog host failure: %s\n", error.what());
        return 3;
    }
}

#ifndef P41_MORE_LEGACY
int wmain(int argc, wchar_t** argv)
{
    if (argc == 2 && std::wstring_view(argv[1]) == L"--contract") {
        try { return contracts(); }
        catch (const std::exception& error) {
            std::fprintf(stderr, "P41 more-dialog contract failure: %s\n", error.what());
            return 3;
        }
    }
    return RunP41MoreDialogs(argc, argv);
}
#endif
