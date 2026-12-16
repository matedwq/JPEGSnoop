// Read-only observer around actual original or native modal implementations.
// No replacement of original bodies, application configuration or DDX.
#ifdef P41_REMAINING_LEGACY
#include "stdafx.h"
#include "JPEGsnoop.h"
#include "DbSubmitDlg.h"
#include "TermsDlg.h"
#include "NoteDlg.h"
#include "OverlayBufDlg.h"
#include "BatchDlg.h"
#include "FormatSelectDlg.h"
#else
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif
#include "native_ui/RemainingDialogs.h"
#include "native_ui/FormatSelectDialog.h"
#include "P41DialogProbeSupport.h"
#include "resource.h"
#include <oleacc.h>
#include <cstdio>
#include <memory>
#include <vector>

namespace {
using p41_probe::Json;
using p41_probe::require;
constexpr UINT checklist_query = WM_APP + 0x55a;
constexpr UINT checklist_accessibility_query = WM_APP + 0x55b;
constexpr UINT checklist_accessibility_action = WM_APP + 0x55c;

struct ChecklistObserver {
    std::filesystem::path directory;
};

struct AccessibleRelease {
    void operator()(IAccessible* value) const noexcept { if (value) value->Release(); }
};
struct AccessibleVariant {
    VARIANT value{};
    ~AccessibleVariant() { VariantClear(&value); }
};
struct AccessibleString {
    BSTR value = nullptr;
    ~AccessibleString() { SysFreeString(value); }
};

Json accessible_string(HRESULT result, BSTR value)
{
    Json out;
    out.integer("hresult", result);
    out.boolean("is_null", value == nullptr);
    out.string("value", value ? std::wstring_view(value, SysStringLen(value)) : std::wstring_view());
    return out;
}

Json accessible_variant(HRESULT result, const VARIANT& value)
{
    Json out;
    out.integer("hresult", result);
    out.integer("vartype", value.vt);
    // Roles and state flags are scalar values. An unexpected representation is
    // an observer error, never silently omitted or reduced to a pointer value.
    if (value.vt == VT_I4) out.integer("value", value.lVal);
    else if (value.vt == VT_BSTR) {
        out.boolean("is_null", value.bstrVal == nullptr);
        out.string("value", value.bstrVal ? std::wstring_view(value.bstrVal, SysStringLen(value.bstrVal)) : std::wstring_view());
    } else require(value.vt == VT_EMPTY, "scalar accessibility property");
    return out;
}

Json accessible_child(IAccessible& accessible, LONG id)
{
    VARIANT child{};
    child.vt = VT_I4;
    child.lVal = id;
    Json out;
    out.integer("child", id);
    AccessibleString name, action;
    AccessibleVariant role, state;
    const auto name_result = accessible.get_accName(child, &name.value);
    const auto role_result = accessible.get_accRole(child, &role.value);
    const auto state_result = accessible.get_accState(child, &state.value);
    const auto action_result = accessible.get_accDefaultAction(child, &action.value);
    out.object("name", accessible_string(name_result, name.value));
    out.object("role", accessible_variant(role_result, role.value));
    out.object("state", accessible_variant(state_result, state.value));
    out.object("default_action", accessible_string(action_result, action.value));
    return out;
}

void capture_accessibility(HWND list, LPARAM sequence, const ChecklistObserver& observer)
{
    require(sequence > 0 && sequence <= 1000000, "positive accessibility capture sequence");
    IAccessible* raw = nullptr;
    const auto result = AccessibleObjectFromWindow(list, static_cast<DWORD>(OBJID_CLIENT), __uuidof(IAccessible), reinterpret_cast<void**>(&raw));
    std::unique_ptr<IAccessible, AccessibleRelease> accessible(raw);
    require(SUCCEEDED(result) && accessible != nullptr, "actual checklist accessibility object");
    LONG count = -1;
    const auto count_result = accessible->get_accChildCount(&count);
    require(SUCCEEDED(count_result) && count >= 0 && count <= 1024, "checklist accessibility child count");
    Json out;
    out.string("schema", L"jpeg-snoop-p41-checklist-accessibility-v1");
    out.integer("control_id", GetDlgCtrlID(list));
    out.integer("object_hresult", result);
    out.integer("count_hresult", count_result);
    out.integer("child_count", count);
    out.object("self", accessible_child(*accessible, CHILDID_SELF));
    out.key("rows");
    out.data += '[';
    for (LONG child = 1; child <= count; ++child) {
        if (child != 1) out.data += ',';
        out.data += accessible_child(*accessible, child).data + '}';
    }
    out.data += ']';
    const auto filename = observer.directory / (L"checklist-accessibility-" + std::to_wstring(sequence) + L".json");
    p41_probe::write_result(filename.c_str(), out);
}

LRESULT CALLBACK read_checklist(HWND owner, UINT message, WPARAM wparam, LPARAM lparam,
                                 UINT_PTR, DWORD_PTR reference)
{
    if (message == checklist_query || message == checklist_accessibility_query || message == checklist_accessibility_action) {
        const auto list = reinterpret_cast<HWND>(wparam);
        DWORD pid = 0;
        require(GetWindowThreadProcessId(list, &pid) == GetCurrentThreadId() && pid == GetCurrentProcessId(), "owned checklist query");
        const int id = GetDlgCtrlID(list);
        require(id == IDC_LIST_FORMATS || id == IDC_LIST_RAW_FORMATS || id == IDC_LIST_VIDEO_FORMATS, "checklist resource ID");
        if (message == checklist_accessibility_action) {
            // Explicit input action, separate from the read-only observer.
            IAccessible* raw = nullptr;
            const auto status = AccessibleObjectFromWindow(list, static_cast<DWORD>(OBJID_CLIENT), __uuidof(IAccessible), reinterpret_cast<void**>(&raw));
            std::unique_ptr<IAccessible, AccessibleRelease> accessible(raw);
            if (FAILED(status) || !accessible) return status;
            LONG count = 0;
            if (FAILED(accessible->get_accChildCount(&count)) || lparam < 1 || lparam > count) return E_INVALIDARG;
            VARIANT child{};
            child.vt = VT_I4;
            child.lVal = static_cast<LONG>(lparam);
            return accessible->accDoDefaultAction(child);
        }
        if (message == checklist_accessibility_query) {
            try {
                require(reference != 0, "accessibility observer output directory");
                capture_accessibility(list, lparam, *reinterpret_cast<const ChecklistObserver*>(reference));
                return 1;
            } catch (const std::exception& error) {
                std::fprintf(stderr, "P41 checklist accessibility observer failure: %s\n", error.what());
                return 0;
            }
        }
        const int row = static_cast<int>(lparam >> 2);
        const int field = static_cast<int>(lparam & 3);
#ifdef P41_REMAINING_LEGACY
        auto* object = static_cast<CCheckListBox*>(CWnd::FromHandlePermanent(list));
        require(object != nullptr && row >= 0 && row < object->GetCount(), "original owned checklist row");
        if (field == 0) return object->GetCheck(row);
        if (field == 1) return static_cast<LRESULT>(object->GetItemData(row));
        if (field == 2) return object->GetCheckStyle();
#else
        int checked = 0;
        std::uintptr_t data = 0;
        require(jpeg_ui::get_format_row(list, row, checked, data), "native owned checklist row");
        if (field == 0) return checked;
        if (field == 1) return static_cast<LRESULT>(data);
        if (field == 2) return jpeg_ui::format_check_style(list);
#endif
        return -1;
    }
    return DefSubclassProc(owner, message, wparam, lparam);
}

struct Effects {
    std::vector<std::uint32_t> offsets, clean;
};
std::uint8_t read_byte(void* opaque, std::uint32_t offset, bool clean)
{
    auto& effects = *static_cast<Effects*>(opaque);
    effects.offsets.push_back(offset); effects.clean.push_back(clean ? 1U : 0U);
    return static_cast<std::uint8_t>(offset * 17U + 3U);
}
#ifdef P41_REMAINING_LEGACY
BYTE original_read_byte(void* opaque, unsigned long offset, bool clean)
{ return read_byte(opaque, offset, clean); }
class LegacyOwner {
public:
    LegacyOwner(HWND window, HINSTANCE resources) : previous_(AfxGetResourceHandle()), main_(AfxGetApp()->m_pMainWnd) {
        require(owner_.Attach(window) != FALSE, "attach original app owner");
        AfxGetApp()->m_pMainWnd = &owner_; AfxSetResourceHandle(resources);
    }
    ~LegacyOwner() { AfxSetResourceHandle(previous_); AfxGetApp()->m_pMainWnd = main_; owner_.Detach(); }
    CWnd* get() noexcept { return &owner_; }
private:
    CWnd owner_;
    HINSTANCE previous_;
    CWnd* main_;
};
#endif

std::pair<jpeg_ui::ModalResult, Json> show(std::wstring_view name, bool seeded,
    const jpeg_ui::DialogContext& context, Effects& effects, const std::filesystem::path& fixture)
{
    jpeg_ui::ModalResult result;
#ifdef P41_REMAINING_LEGACY
    LegacyOwner owner(context.owner, context.resources);
#endif
    Json out;
    if (name == L"database-submit") {
        jpeg_ui::DatabaseSubmitModel value{L"0123456789ABCDEF", L"Camera Ж", L"Model 图像", L"Editor Ω", L"Q90", L"", L"fixture", seeded ? 1 : 0};
#ifdef P41_REMAINING_LEGACY
        CDbSubmitDlg dialog(owner.get());
        dialog.m_strSig=value.signature.c_str(); dialog.m_strExifMake=value.make.c_str(); dialog.m_strExifModel=value.model.c_str();
        dialog.m_strExifSoftware=value.software.c_str(); dialog.m_strQual=value.quality.c_str();
        dialog.m_strUserSoftware=value.user_software.c_str(); dialog.m_strNotes=value.notes.c_str(); dialog.m_nSource=value.source;
        result.value=dialog.DoModal();
        value.signature=dialog.m_strSig.GetString(); value.make=dialog.m_strExifMake.GetString(); value.model=dialog.m_strExifModel.GetString();
        value.software=dialog.m_strExifSoftware.GetString(); value.quality=dialog.m_strQual.GetString();
        value.user_software=dialog.m_strUserSoftware.GetString(); value.notes=dialog.m_strNotes.GetString(); value.source=dialog.m_nSource;
#else
        result=jpeg_ui::show_database_submit(context,value);
#endif
        out.string("signature",value.signature); out.string("make",value.make); out.string("model",value.model);
        out.string("software",value.software); out.string("quality",value.quality); out.string("user_software",value.user_software);
        out.string("notes",value.notes); out.integer("source",value.source);
    } else if (name == L"terms") {
        jpeg_ui::TermsModel value{seeded};
#ifdef P41_REMAINING_LEGACY
        CTermsDlg dialog(owner.get()); dialog.bEulaOk=value.agreed; result.value=dialog.DoModal(); value.agreed=dialog.bEulaOk!=FALSE;
#else
        result=jpeg_ui::show_terms(context,value);
#endif
        out.boolean("agreed",value.agreed);
    } else if (name == L"note") {
        jpeg_ui::NoteModel value{L"Original coach text\r\nUnicode Ж / 图像 / Ω",!seeded};
#ifdef P41_REMAINING_LEGACY
        CNoteDlg dialog(owner.get()); dialog.strMsg=value.message.c_str(); dialog.bCoachOff=value.coach_off;
        result.value=dialog.DoModal(); value.message=dialog.strMsg.GetString(); value.coach_off=dialog.bCoachOff!=FALSE;
#else
        result=jpeg_ui::show_note(context,value);
#endif
        out.string("message",value.message); out.boolean("coach_off",value.coach_off);
    } else if (name == L"overlay") {
        jpeg_ui::OverlayModel value;
        if (seeded) value=jpeg_ui::OverlayModel(true,0xfffffff8U,4,L"DE AD BE EF",L"unchanged hidden binary");
#ifdef P41_REMAINING_LEGACY
        std::unique_ptr<COverlayBufDlg> dialog;
        if (seeded) dialog=std::make_unique<COverlayBufDlg>(owner.get(),value.enabled,value.offset,value.length,
            CString(value.replacement_hex.c_str()),CString(value.replacement_binary.c_str()));
        else dialog=std::make_unique<COverlayBufDlg>(owner.get());
        dialog->SetCbBuf(&effects,original_read_byte); result.value=dialog->DoModal();
        value.enabled=dialog->m_bEn!=FALSE; value.offset=dialog->m_nOffset; value.length=dialog->m_nLen;
        value.apply=dialog->m_bApply; value.replacement_hex=dialog->m_sValueNewHex.GetString();
#else
        result=jpeg_ui::show_overlay(context,value,{&effects,read_byte});
#endif
        out.boolean("enabled",value.enabled); out.integer("offset",value.offset); out.integer("length",value.length);
        out.boolean("apply",value.apply); out.string("replacement_hex",value.replacement_hex);
    } else if (name == L"batch") {
        jpeg_ui::BatchModel value;
        if (seeded) {
            value.source_directory=(fixture/L"input").wstring(); value.log_directory=(fixture/L"logs").wstring();
            value.extraction_directory=(fixture/L"extracted").wstring(); value.formats=L"JPG,PNG";
            value.workers=128; value.minimum_value=1; value.minimum_unit=1;
        }
#ifdef P41_REMAINING_LEGACY
        CBatchDlg dialog(owner.get());
#define TO_OLD(member,field) dialog.field=value.member
        TO_OLD(recurse,m_bProcessSubdir); TO_OLD(extract_all,m_bExtractAll); TO_OLD(workers,m_nWorkers);
        TO_OLD(minimum_value,m_nMinExportValue); TO_OLD(maximum_value,m_nMaxExportValue);
        TO_OLD(minimum_unit,m_nMinExportUnit); TO_OLD(maximum_unit,m_nMaxExportUnit);
        TO_OLD(auto_repair,m_bAutoRepair); TO_OLD(repair_existing,m_bRepairExisting);
        TO_OLD(video.minimum_value,m_nVideoMinValue); TO_OLD(video.maximum_value,m_nVideoMaxValue);
        TO_OLD(video.minimum_unit,m_nVideoMinUnit); TO_OLD(video.maximum_unit,m_nVideoMaxUnit);
#undef TO_OLD
        dialog.m_strDirSrc=value.source_directory.c_str(); dialog.m_strDirDst=value.log_directory.c_str();
        dialog.m_strDirExtract=value.extraction_directory.c_str(); dialog.m_strFormats=value.formats.c_str();
        result.value=dialog.DoModal();
#define FROM_OLD(member,field) value.member=dialog.field
        value.recurse=dialog.m_bProcessSubdir!=FALSE; value.extract_all=dialog.m_bExtractAll!=FALSE;
        FROM_OLD(workers,m_nWorkers); FROM_OLD(minimum_value,m_nMinExportValue); FROM_OLD(maximum_value,m_nMaxExportValue);
        FROM_OLD(minimum_unit,m_nMinExportUnit); FROM_OLD(maximum_unit,m_nMaxExportUnit);
        value.auto_repair=dialog.m_bAutoRepair!=FALSE; value.repair_existing=dialog.m_bRepairExisting!=FALSE;
        FROM_OLD(video.minimum_value,m_nVideoMinValue); FROM_OLD(video.maximum_value,m_nVideoMaxValue);
        FROM_OLD(video.minimum_unit,m_nVideoMinUnit); FROM_OLD(video.maximum_unit,m_nVideoMaxUnit);
#undef FROM_OLD
        value.source_directory=dialog.m_strDirSrc.GetString(); value.log_directory=dialog.m_strDirDst.GetString();
        value.extraction_directory=dialog.m_strDirExtract.GetString(); value.formats=dialog.m_strFormats.GetString();
#else
        result=jpeg_ui::show_batch(context,value);
#endif
        out.boolean("recurse",value.recurse); out.boolean("extract_all",value.extract_all);
        out.string("source_directory",value.source_directory); out.string("log_directory",value.log_directory);
        out.string("extraction_directory",value.extraction_directory); out.string("formats",value.formats);
        out.integer("workers",value.workers); out.integer("minimum_value",value.minimum_value); out.integer("maximum_value",value.maximum_value);
        out.integer("minimum_unit",value.minimum_unit); out.integer("maximum_unit",value.maximum_unit);
        out.boolean("auto_repair",value.auto_repair); out.boolean("repair_existing",value.repair_existing);
        out.integer("video_minimum_value",value.video.minimum_value); out.integer("video_maximum_value",value.video.maximum_value);
        out.integer("video_minimum_unit",value.video.minimum_unit); out.integer("video_maximum_unit",value.video.maximum_unit);
    } else if (name == L"formats") {
        jpeg_ui::FormatSelectModel value{seeded ? L"jpeg,TIF,x264,X265,av01,VP90,NEF,PSD" : L"*"};
#ifdef P41_REMAINING_LEGACY
        CFormatSelectDlg dialog(owner.get()); dialog.m_selection=value.selection.c_str();
        result.value=dialog.DoModal(); value.selection=dialog.m_selection.GetString();
#else
        result=jpeg_ui::show_format_select(context,value);
#endif
        out.string("selection",value.selection);
    } else throw std::runtime_error("unknown remaining dialog");
    return {result,out};
}

#ifndef P41_REMAINING_LEGACY
int contracts()
{
    for (const auto resources : {HINSTANCE{},GetModuleHandleW(nullptr)}) {
        jpeg_ui::DialogContext context{resources};
        jpeg_ui::DatabaseSubmitModel submit; jpeg_ui::TermsModel terms; jpeg_ui::NoteModel note;
        jpeg_ui::OverlayModel overlay; jpeg_ui::BatchModel batch; jpeg_ui::FormatSelectModel formats;
        require(jpeg_ui::show_database_submit(context,submit).failed(),"submit absent context/template");
        require(jpeg_ui::show_terms(context,terms).failed(),"terms absent context/template");
        require(jpeg_ui::show_note(context,note).failed(),"note absent context/template");
        require(jpeg_ui::show_overlay(context,overlay,{}).failed(),"overlay absent context/template");
        require(jpeg_ui::show_batch(context,batch).failed(),"batch absent context/template");
        require(jpeg_ui::show_format_select(context,formats).failed(),"formats absent context/template");
        require(!terms.agreed && note.coach_off && !overlay.enabled && overlay.offset==0 && !overlay.apply &&
            batch.workers==1 && batch.minimum_value==2048 && batch.formats==L"*" && formats.selection==L"*", "no pre-dialog mutation");
    }
    std::puts("PASS remaining_dialog_invalid_context_and_missing_templates cases=12");
    return 0;
}
#endif
} // namespace

int RunP41RemainingDialogs(int argc, wchar_t** argv)
{
    try {
        require(argc==7 && std::wstring_view(argv[1])==L"--ui-cohort","remaining dialog arguments");
        require(std::wstring_view(argv[5])==L"default" || std::wstring_view(argv[5])==L"seeded","remaining dialog seed");
        INITCOMMONCONTROLSEX controls{sizeof(controls),ICC_WIN95_CLASSES};
        require(InitCommonControlsEx(&controls)!=FALSE,"common controls");
#ifndef P41_REMAINING_LEGACY
        p41_probe::Apartment apartment;
#endif
        p41_probe::Resources resources(argv[3]);
        const ChecklistObserver observer{std::filesystem::path(argv[4]).parent_path()};
        p41_probe::Owner owner(GetModuleHandleW(nullptr),std::filesystem::path(argv[4]).parent_path());
        require(SetWindowSubclass(owner.get(),read_checklist,0x41c,reinterpret_cast<DWORD_PTR>(&observer))!=FALSE,"read-only checklist observer");
        const jpeg_ui::DialogContext context{resources.get(),owner.get(),L"JPEGsnoop",true};
        Effects effects;
        const auto [result,model]=show(argv[2],std::wstring_view(argv[5])==L"seeded",context,effects,argv[6]);
        Json output; output.string("schema",L"jpeg-snoop-p41-remaining-dialog-result-v1"); output.string("dialog",argv[2]);
        output.integer("result",result.value); output.integer("error",result.error); output.object("model",model);
        Json callbacks; callbacks.numbers("read_offsets",effects.offsets); callbacks.numbers("clean",effects.clean);
        output.object("core",callbacks); p41_probe::write_result(argv[4],output);
        return result.failed()?2:0;
    } catch (const std::exception& error) { std::fprintf(stderr,"P41 remaining-dialog host failure: %s\n",error.what()); return 3; }
}
#ifndef P41_REMAINING_LEGACY
int wmain(int argc, wchar_t** argv)
{
    if (argc==2 && std::wstring_view(argv[1])==L"--contract") {
        try { return contracts(); }
        catch (const std::exception& error) { std::fprintf(stderr,"P41 remaining contract failure: %s\n",error.what()); return 3; }
    }
    return RunP41RemainingDialogs(argc,argv);
}
#endif
