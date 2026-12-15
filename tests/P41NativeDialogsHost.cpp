// P4.1 actual legacy / native dialog host. This program executes only the four
// explicitly selected dialogs. The product EXE is loaded as resource data;
// its code is never executed and no JPEGsnoop registry profile is opened.
#ifdef P41_LEGACY
#include "stdafx.h"
#include "resource.h"
#include "AboutDlg.h"
#include "ExportDlg.h"
#include "ExportTiffDlg.h"
#include "VideoRangeDlg.h"
#else
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif
#include <commctrl.h>
#include <tchar.h>
#include "snoop.h"
#include "native_ui/Dialogs.h"
#include "P41UiCapture.h"
#include <array>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>

#ifdef P41_LEGACY
// Original source uses AfxMessageBox and the implicit main-window owner.
CWinApp p41_application(L"JPEGsnoop");
#endif

namespace {
constexpr wchar_t owner_title[] = L"P41 original resource owner";
constexpr wchar_t owner_class[] = L"P41OriginalResourceOwner";

void require(bool condition, const char* explanation)
{
    if (!condition) throw std::runtime_error(explanation);
}

std::string utf8(std::wstring_view value)
{
    if (value.empty()) return {};
    const auto count = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(),
                                           static_cast<int>(value.size()), nullptr, 0, nullptr, nullptr);
    require(count > 0, "WideCharToMultiByte length");
    std::string result(static_cast<std::size_t>(count), '\0');
    require(WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(), static_cast<int>(value.size()),
                               result.data(), count, nullptr, nullptr) == count, "WideCharToMultiByte value");
    return result;
}

std::string quoted(std::wstring_view value)
{
    std::string result = "\"";
    constexpr char hex[] = "0123456789abcdef";
    for (const auto raw : utf8(value)) {
        const auto ch = static_cast<unsigned char>(raw);
        if (ch == '"' || ch == '\\') {
            result.push_back('\\');
            result.push_back(static_cast<char>(ch));
        } else if (ch < 32) {
            result += "\\u00";
            result.push_back(hex[ch >> 4]);
            result.push_back(hex[ch & 15]);
        } else result.push_back(static_cast<char>(ch));
    }
    result.push_back('"');
    return result;
}

struct JsonObject {
    std::string text = "{";
    bool first = true;
    void key(const char* name) {
        if (!first) text += ',';
        first = false;
        text += '"'; text += name; text += "\":";
    }
    void integer(const char* name, std::int64_t value) { key(name); text += std::to_string(value); }
    void boolean(const char* name, bool value) { key(name); text += value ? "true" : "false"; }
    void string(const char* name, std::wstring_view value) { key(name); text += quoted(value); }
    void object(const char* name, const JsonObject& value) { key(name); text += value.text + '}'; }
    std::string finish() const { return text + '}'; }
};

JsonObject export_json(const jpeg_ui::ExportJpegModel& model)
{
    JsonObject value;
    value.boolean("overlays", model.overlays);
    value.boolean("insert_dht", model.insert_dht);
    value.string("offset_start", model.offset_start);
    value.boolean("force_eoi", model.force_eoi);
    value.boolean("ignore_eoi", model.ignore_eoi);
    value.boolean("force_soi", model.force_soi);
    value.boolean("extract_all", model.extract_all);
    return value;
}

JsonObject tiff_json(const jpeg_ui::ExportTiffModel& model)
{
    JsonObject value;
    value.integer("format", static_cast<int>(model.format));
    value.string("filename", model.filename);
    return value;
}

JsonObject video_json(const jpeg_ui::VideoRangeModel& model)
{
    JsonObject value;
    value.integer("minimum_value", model.minimum_value);
    value.integer("maximum_value", model.maximum_value);
    value.integer("minimum_unit", model.minimum_unit);
    value.integer("maximum_unit", model.maximum_unit);
    return value;
}

class Resources {
public:
    explicit Resources(const wchar_t* path)
        : module_(LoadLibraryExW(path, nullptr, LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE))
    {
        require(module_ != nullptr, "LoadLibraryExW resource data");
        for (const WORD id : {WORD{100}, WORD{112}, WORD{116}, WORD{147}}) {
            if (!FindResourceW(module_, MAKEINTRESOURCEW(id), RT_DIALOG)) {
                FreeLibrary(module_);
                module_ = nullptr;
                throw std::runtime_error("missing cohort dialog resource");
            }
        }
    }
    ~Resources() { if (module_) FreeLibrary(module_); }
    Resources(const Resources&) = delete;
    Resources& operator=(const Resources&) = delete;
    HINSTANCE get() const noexcept { return module_; }
private:
    HMODULE module_ = nullptr;
};

LRESULT CALLBACK owner_procedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam)
{
    if (message == WM_NCCREATE) {
        const auto* creation = reinterpret_cast<const CREATESTRUCTW*>(lparam);
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(creation->lpCreateParams));
    }
    if (message == jpeg_ui_capture::request_message) {
        const auto* directory = reinterpret_cast<const std::filesystem::path*>(GetWindowLongPtrW(window, GWLP_USERDATA));
        return directory ? jpeg_ui_capture::Request(reinterpret_cast<HWND>(wparam), *directory, lparam) : 0;
    }
    // Test-only completion barrier for PrintWindow. GdiFlush in the Python
    // reader flushes only that caller's batch; WM_PRINT draws on this UI
    // thread. Complete its queued drawing before the reader accesses the DIB.
    if (message == WM_APP + 0x541) {
        if (wparam != GetCurrentThreadId() || lparam != 0) return 0;
        return GdiFlush() ? 1 : 0;
    }
    if (message == WM_NCDESTROY) SetWindowLongPtrW(window, GWLP_USERDATA, 0);
    return DefWindowProcW(window, message, wparam, lparam);
}

class Owner {
public:
    Owner(HINSTANCE instance, const std::filesystem::path& capture_directory)
        : instance_(instance), capture_directory_(capture_directory)
    {
        WNDCLASSEXW cls{};
        cls.cbSize = sizeof(cls);
        cls.lpfnWndProc = owner_procedure;
        cls.hInstance = instance;
        cls.hCursor = LoadCursorW(nullptr, IDC_ARROW);
        cls.hbrBackground = reinterpret_cast<HBRUSH>(static_cast<INT_PTR>(COLOR_BTNFACE + 1));
        cls.lpszClassName = owner_class;
        require(RegisterClassExW(&cls) != 0, "RegisterClassExW owner");
        window_ = CreateWindowExW(WS_EX_APPWINDOW, owner_class, owner_title, WS_OVERLAPPEDWINDOW,
                                 80, 40, 900, 650, nullptr, nullptr, instance, &capture_directory_);
        if (!window_) {
            UnregisterClassW(owner_class, instance_);
            throw std::runtime_error("CreateWindowExW owner");
        }
        ShowWindow(window_, SW_SHOWNORMAL);
        UpdateWindow(window_);
        SetForegroundWindow(window_);
    }
    ~Owner() {
        if (window_) DestroyWindow(window_);
        UnregisterClassW(owner_class, instance_);
    }
    Owner(const Owner&) = delete;
    Owner& operator=(const Owner&) = delete;
    HWND get() const noexcept { return window_; }
private:
    HINSTANCE instance_;
    HWND window_ = nullptr;
    std::filesystem::path capture_directory_;
};

#ifdef P41_LEGACY
class LegacyOwner {
public:
    LegacyOwner(HWND window, HINSTANCE resources) : previous_(AfxGetResourceHandle()) {
        require(owner_.Attach(window) != FALSE, "CWnd::Attach owner");
        p41_application.m_pMainWnd = &owner_;
        AfxSetResourceHandle(resources);
    }
    ~LegacyOwner() {
        AfxSetResourceHandle(previous_);
        p41_application.m_pMainWnd = nullptr;
        owner_.Detach();
    }
    CWnd* get() noexcept { return &owner_; }
private:
    CWnd owner_;
    HINSTANCE previous_;
};
#endif

std::pair<jpeg_ui::ModalResult, JsonObject> show(std::wstring_view name, bool seeded,
                                               const jpeg_ui::DialogContext& context)
{
    jpeg_ui::ModalResult result;
#ifdef P41_LEGACY
    LegacyOwner legacy_owner(context.owner, context.resources);
#endif
    if (name == L"about") {
#ifdef P41_LEGACY
        CAboutDlg dialog;
        result.value = dialog.DoModal();
#else
        result = jpeg_ui::show_about(context, {VERSION_STR});
#endif
        JsonObject model;
        model.string("version", VERSION_STR);
        return {result, std::move(model)};
    }
    if (name == L"export-jpeg") {
        jpeg_ui::ExportJpegModel model;
        model.offset_start = L"0x00012345";
        if (seeded) {
            model.overlays = model.force_eoi = model.force_soi = true;
            model.offset_start = L"0xFEDCBA98";
        }
#ifdef P41_LEGACY
        CExportDlg dialog(legacy_owner.get());
        dialog.m_bOverlayEn = model.overlays;
        dialog.m_bDhtAviInsert = model.insert_dht;
        dialog.m_strOffsetStart = model.offset_start.c_str();
        dialog.m_bForceEoi = model.force_eoi;
        dialog.m_bIgnoreEoi = model.ignore_eoi;
        dialog.m_bForceSoi = model.force_soi;
        dialog.m_bExtractAllEn = model.extract_all;
        result.value = dialog.DoModal();
        model.overlays = dialog.m_bOverlayEn != FALSE;
        model.insert_dht = dialog.m_bDhtAviInsert != FALSE;
        model.offset_start = dialog.m_strOffsetStart.GetString();
        model.force_eoi = dialog.m_bForceEoi != FALSE;
        model.ignore_eoi = dialog.m_bIgnoreEoi != FALSE;
        model.force_soi = dialog.m_bForceSoi != FALSE;
        model.extract_all = dialog.m_bExtractAllEn != FALSE;
#else
        result = jpeg_ui::show_export_jpeg(context, model);
#endif
        return {result, export_json(model)};
    }
    if (name == L"export-tiff") {
        jpeg_ui::ExportTiffModel model;
        model.format = seeded ? jpeg_ui::TiffFormat::ycc8 : jpeg_ui::TiffFormat::rgb8;
        model.filename = L"C:\\P41 fixture Ж\\image 图像.tif";
#ifdef P41_LEGACY
        CExportTiffDlg dialog(legacy_owner.get());
        dialog.m_nCtlFmt = static_cast<int>(model.format);
        dialog.m_sFname = model.filename.c_str();
        result.value = dialog.DoModal();
        model.format = static_cast<jpeg_ui::TiffFormat>(dialog.m_nCtlFmt);
        model.filename = dialog.m_sFname.GetString();
#else
        result = jpeg_ui::show_export_tiff(context, model);
#endif
        return {result, tiff_json(model)};
    }
    if (name == L"video-range") {
        jpeg_ui::VideoRangeModel model;
        if (seeded) model = {17, 42, 1, 2};
#ifdef P41_LEGACY
        CVideoRangeDlg dialog(legacy_owner.get());
        dialog.minimumValue = model.minimum_value;
        dialog.maximumValue = model.maximum_value;
        dialog.minimumUnit = model.minimum_unit;
        dialog.maximumUnit = model.maximum_unit;
        result.value = dialog.DoModal();
        model = {dialog.minimumValue, dialog.maximumValue, dialog.minimumUnit, dialog.maximumUnit};
#else
        result = jpeg_ui::show_video_range(context, model);
#endif
        return {result, video_json(model)};
    }
    throw std::runtime_error("unknown dialog name");
}

#ifndef P41_LEGACY
int contract()
{
    jpeg_ui::DialogContext invalid;
    jpeg_ui::ExportJpegModel jpeg;
    jpeg_ui::ExportTiffModel tiff;
    jpeg_ui::VideoRangeModel video;
    const std::array results{jpeg_ui::show_about(invalid, {L"fixture"}),
                            jpeg_ui::show_export_jpeg(invalid, jpeg),
                            jpeg_ui::show_export_tiff(invalid, tiff),
                            jpeg_ui::show_video_range(invalid, video)};
    for (const auto value : results)
        require(value.failed() && value.error == ERROR_INVALID_PARAMETER, "invalid context result");
    require(!jpeg.overlays && tiff.format == jpeg_ui::TiffFormat::rgb8 && video.minimum_value == 2048,
            "invalid context mutated model");
    std::puts("PASS invalid_context_without_ui");
    const jpeg_ui::DialogContext no_resources{GetModuleHandleW(nullptr), nullptr};
    const auto missing = jpeg_ui::show_export_jpeg(no_resources, jpeg);
    require(missing.failed() && missing.error != ERROR_SUCCESS, "missing template result");
    std::puts("PASS missing_template_without_ui");
    require(jpeg_ui::ModalResult{IDOK, 0}.accepted() && jpeg_ui::ModalResult{IDCANCEL, 0}.cancelled(),
            "modal result values");
    std::puts("PASS modal_result_values");
    std::puts("PASS native_dialog_contract cases=3");
    return 0;
}
#endif

} // namespace

int wmain(int argc, wchar_t** argv)
{
    try {
#ifndef P41_LEGACY
        if (argc == 2 && std::wstring_view(argv[1]) == L"--contract") return contract();
#endif
        require(argc >= 6 && argc <= 9, "usage: --resource PRODUCT --dialog NAME --show [--capture-dir DIR] [--seeded]");
        require(std::wstring_view(argv[1]) == L"--resource" && std::wstring_view(argv[3]) == L"--dialog" &&
                std::wstring_view(argv[5]) == L"--show", "unexpected arguments");
        const bool capture = argc >= 8;
        require(!capture || std::wstring_view(argv[6]) == L"--capture-dir", "unexpected capture option");
        const int seed_index = capture ? 8 : 6;
        const bool seeded = argc == seed_index + 1;
        require(!seeded || std::wstring_view(argv[seed_index]) == L"--seeded", "unexpected seed option");
        const auto instance = GetModuleHandleW(nullptr);
#ifdef P41_LEGACY
        require(AfxWinInit(instance, nullptr, GetCommandLineW(), SW_SHOWNORMAL) != FALSE, "AfxWinInit");
#endif
        INITCOMMONCONTROLSEX controls{sizeof(controls), ICC_WIN95_CLASSES};
        require(InitCommonControlsEx(&controls) != FALSE, "InitCommonControlsEx");
        Resources resources(argv[2]);
        Owner owner(instance, capture ? std::filesystem::path(argv[7]) : std::filesystem::path{});
        const jpeg_ui::DialogContext context{resources.get(), owner.get()};
        const auto [result, model] = show(argv[4], seeded, context);
        JsonObject output;
        output.string("schema", L"jpeg-snoop-p41-dialog-result-v1");
        output.string("dialog", argv[4]);
        output.integer("result", result.value);
        output.integer("error", result.error);
        output.object("model", model);
        const auto encoded = output.finish() + '\n';
        require(std::fwrite(encoded.data(), 1, encoded.size(), stdout) == encoded.size(), "stdout write");
        return result.failed() ? 2 : 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "P41 host failure: %s\n", error.what());
        return 3;
    }
}
