// Native executable owner for the original JPEGsnoop document/UI commands.
// Original flows Copyright (C) 2017 Calvin Hass. GPL-2.0-or-later.
#include "Application.h"
#include "MainFrame.h"
#include "NativeImageView.h"
#include "Dialogs.h"
#include "MoreDialogs.h"
#include "RemainingDialogs.h"
#include "DialogRuntime.h"
#include "../native_app/Document.h"
#include "../native_app/FileDiagnostics.h"
#include "../native_app/Batch.h"
#include "../native_app/CommandLine.h"
#include "../native_app/SignatureStore.h"
#include "../native_app/Win32Configuration.h"
#include "../native_forensic/Text.h"
#include "../NativeShell.h"
#include "../SafeExport.h"
#include "../ExportSizeRange.h"
#include "../resource.h"
#include <commctrl.h>
#include <richedit.h>
#include <shellapi.h>
#include <shlwapi.h>
#include <shobjidl.h>
#include <propsys.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cstring>
#include <cwchar>
#include <filesystem>
#include <limits>
#include <memory>
#include <stdexcept>
#include <thread>
#include <vector>

namespace jpegsnoop::ui {
namespace {
using forensic::Format;
constexpr UINT batchProgressMessage = WM_APP + 0x5a0;
constexpr UINT batchFinishedMessage = WM_APP + 0x5a1;
constexpr UINT fileNew = 0xe100, fileOpen = 0xe101, fileSaveAs = 0xe104, appAbout = 0xe140;
constexpr wchar_t recentKey[] = L"Software\\ImpulseAdventure\\JPEGsnoop\\Recent File List";

template<class T> class ComOwner final {
public:
    ~ComOwner() { if (pointer_) pointer_->Release(); }
    T* operator->() const noexcept { return pointer_; }
    T** address() noexcept { return &pointer_; }
private:
    T* pointer_ = nullptr;
};

std::wstring FullPath(std::wstring_view input)
{
    const std::wstring terminated(input);
    const DWORD length = GetFullPathNameW(terminated.c_str(), 0, nullptr, nullptr);
    if (!length) return terminated;
    std::wstring value(static_cast<std::size_t>(length), L'\0');
    const DWORD written = GetFullPathNameW(terminated.c_str(), length, value.data(), nullptr);
    if (!written || written >= length) return terminated;
    value.resize(written);
    return value;
}

bool ResolveShortcut(HWND owner, const wchar_t* source, std::array<wchar_t, MAX_PATH>& target)
{
    target.fill(L'\0');
    if (!owner) return false;
    SHFILEINFOW attributes{};
    if (!SHGetFileInfoW(source, 0, &attributes, sizeof(attributes), SHGFI_ATTRIBUTES) ||
        !(attributes.dwAttributes & SFGAO_LINK)) return false;

    // The document manager's shortcut helper obtains the registered in-process
    // class factory directly. Keep that module loaded, as its original helper
    // does, rather than unloading code which may retain shell callbacks.
    HKEY key = nullptr;
    if (RegOpenKeyExW(HKEY_CLASSES_ROOT,
            L"CLSID\\{00021401-0000-0000-C000-000000000046}\\InProcServer32",
            0, KEY_QUERY_VALUE, &key) != ERROR_SUCCESS) return false;
    std::array<wchar_t, MAX_PATH> server{};
    DWORD bytes = static_cast<DWORD>(sizeof(server)), type = 0;
    const LSTATUS queried = RegQueryValueExW(key, L"", nullptr, &type,
        reinterpret_cast<BYTE*>(server.data()), &bytes);
    RegCloseKey(key);
    if (queried != ERROR_SUCCESS || !wmemchr(server.data(), L'\0', server.size())) return false;
    const HMODULE module = LoadLibraryExW(server.data(), nullptr, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!module) return false;
    const FARPROC entry = GetProcAddress(module, "DllGetClassObject");
    if (!entry) return false;
    using GetClassObject = HRESULT(STDAPICALLTYPE*)(REFCLSID, REFIID, void**);
    GetClassObject getClassObject = nullptr;
    static_assert(sizeof(getClassObject) == sizeof(entry));
    std::memcpy(&getClassObject, &entry, sizeof(getClassObject));
    ComOwner<IClassFactory> factory;
    if (FAILED(getClassObject(CLSID_ShellLink, IID_IClassFactory,
            reinterpret_cast<void**>(factory.address()))) || !factory.operator->()) return false;
    ComOwner<IShellLinkW> link;
    if (FAILED(factory->CreateInstance(nullptr, IID_IShellLinkW,
            reinterpret_cast<void**>(link.address()))) || !link.operator->()) return false;
    ComOwner<IPersistFile> persisted;
    if (FAILED(link->QueryInterface(IID_IPersistFile, reinterpret_cast<void**>(persisted.address()))) ||
        !persisted.operator->() || FAILED(persisted->Load(source, STGM_READ)) ||
        FAILED(link->Resolve(owner, SLR_ANY_MATCH))) return false;
    // A successful Resolve is the legacy success condition. Its GetPath result
    // is used even when empty, and Resolve may present its normal shell UI.
    link->GetPath(target.data(), static_cast<int>(target.size()), nullptr, 0);
    return true;
}

bool TemplatePath(HWND owner, std::wstring_view input, std::wstring& result)
{
    // CDocManager strips an opening quote, truncates its temporary to MAX_PATH,
    // removes the last quote, and rejects a full path which does not fit.
    if (!input.empty() && input.front() == L'"') input.remove_prefix(1);
    std::wstring temporary(input.substr(0, MAX_PATH - 1));
    const auto quote = temporary.find_last_of(L'"');
    if (quote != std::wstring::npos) temporary.resize(quote);
    std::array<wchar_t, MAX_PATH> full{};
    wchar_t* filePart = nullptr;
    const DWORD length = GetFullPathNameW(temporary.c_str(), static_cast<DWORD>(full.size()),
        full.data(), &filePart);
    if (!length || length >= full.size()) return false;

    // Preserve AfxFullPath's volume rules as well as its fixed path bound.
    auto root = full;
    PathStripToRootW(root.data());
    if (!PathIsUNCW(root.data())) {
        DWORD flags = 0, maximumComponent = 0;
        if (!GetVolumeInformationW(root.data(), nullptr, 0, nullptr, &maximumComponent, &flags, nullptr, 0))
            return false;
        if (!(flags & FILE_CASE_PRESERVED_NAMES)) CharUpperW(full.data());
        if (!(flags & FILE_UNICODE_ON_DISK)) {
            WIN32_FIND_DATAW found{};
            const HANDLE search = FindFirstFileW(temporary.c_str(), &found);
            if (search != INVALID_HANDLE_VALUE) {
                FindClose(search);
                if (!filePart || filePart <= full.data()) return false;
                const auto offset = static_cast<std::size_t>(filePart - full.data());
                const auto nameLength = wcslen(found.cFileName);
                if (offset + nameLength >= full.size()) return false;
                std::copy_n(found.cFileName, nameLength + 1, filePart);
            }
        }
    }
    std::array<wchar_t, MAX_PATH> shortcut{};
    result = ResolveShortcut(owner, full.data(), shortcut) ? shortcut.data() : full.data();
    return true;
}

bool SameInput(const std::wstring& input, const std::wstring& destination)
{
    if (input.empty()) return false;
    if (CompareStringOrdinal(FullPath(input).c_str(), -1, FullPath(destination).c_str(), -1, TRUE) == CSTR_EQUAL)
        return true;
    const auto open = [](const std::wstring& path) {
        return CreateFileW(safeexport::detail::NativePath(path).c_str(), FILE_READ_ATTRIBUTES,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    };
    const HANDLE a = open(input), b = open(destination);
    BY_HANDLE_FILE_INFORMATION left{}, right{};
    const bool equal = a != INVALID_HANDLE_VALUE && b != INVALID_HANDLE_VALUE &&
        GetFileInformationByHandle(a, &left) && GetFileInformationByHandle(b, &right) &&
        left.dwVolumeSerialNumber == right.dwVolumeSerialNumber &&
        left.nFileIndexHigh == right.nFileIndexHigh && left.nFileIndexLow == right.nFileIndexLow;
    if (a != INVALID_HANDLE_VALUE) CloseHandle(a);
    if (b != INVALID_HANDLE_VALUE) CloseHandle(b);
    return equal;
}

// Save As authorizes replacement of that destination. Publish only complete
// bytes and refuse both path aliases and hard links to the read-only input.
class SaveTransaction final {
public:
    explicit SaveTransaction(std::wstring destination) : destination_(std::move(destination)) {
        static std::atomic<unsigned> sequence{0};
        for (unsigned attempt = 0; attempt < 1000; ++attempt) {
            temporary_ = destination_ + Format(L".jpegsnoop-%lu-%u.tmp", GetCurrentProcessId(), sequence.fetch_add(1));
            file_ = CreateFileW(safeexport::detail::NativePath(temporary_).c_str(), GENERIC_WRITE, 0,
                nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (file_ != INVALID_HANDLE_VALUE) return;
            if (GetLastError() != ERROR_FILE_EXISTS && GetLastError() != ERROR_ALREADY_EXISTS) break;
        }
        throw std::runtime_error("cannot create output transaction");
    }
    ~SaveTransaction() {
        if (file_ != INVALID_HANDLE_VALUE) CloseHandle(file_);
        if (!temporary_.empty()) safeexport::detail::Delete(temporary_);
    }
    bool Write(std::span<const std::uint8_t> bytes) noexcept {
        while (!bytes.empty()) {
            const DWORD request = static_cast<DWORD>(std::min<std::size_t>(bytes.size(), 1u << 20));
            DWORD written = 0;
            if (!WriteFile(file_, bytes.data(), request, &written, nullptr) || written != request) return false;
            bytes = bytes.subspan(written);
        }
        return true;
    }
    bool Commit() {
        if (!FlushFileBuffers(file_)) return false;
        const HANDLE file = file_; file_ = INVALID_HANDLE_VALUE;
        if (!CloseHandle(file)) return false;
        if (!MoveFileExW(safeexport::detail::NativePath(temporary_).c_str(),
                         safeexport::detail::NativePath(destination_).c_str(),
                         MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return false;
        temporary_.clear(); return true;
    }
private:
    std::wstring destination_, temporary_;
    HANDLE file_ = INVALID_HANDLE_VALUE;
};

DWORD CALLBACK StreamLog(DWORD_PTR opaque, LPBYTE buffer, LONG count, LONG* processed) noexcept
{
    auto& transaction = *reinterpret_cast<SaveTransaction*>(opaque);
    *processed = 0;
    if (count < 0 || !transaction.Write({buffer, static_cast<std::size_t>(count)})) return ERROR_WRITE_FAULT;
    *processed = count; return 0;
}

struct SourceLogStream {
    HANDLE file;
    DWORD error = ERROR_SUCCESS;
};

DWORD CALLBACK ReadSourceLog(DWORD_PTR opaque, LPBYTE buffer, LONG count, LONG* processed) noexcept
{
    auto& source = *reinterpret_cast<SourceLogStream*>(opaque);
    *processed = 0;
    DWORD read = 0;
    if (count < 0) source.error = ERROR_INVALID_PARAMETER;
    else if (!ReadFile(source.file, buffer, static_cast<DWORD>(count), &read, nullptr)) source.error = GetLastError();
    else { *processed = static_cast<LONG>(read); return 0; }
    return 1;
}

class DialogOwner final {
public:
    explicit DialogOwner(HWND anchor, bool implicit = true) noexcept {
        while (anchor && (GetWindowLongPtrW(anchor, GWL_STYLE) & WS_CHILD)) anchor = GetParent(anchor);
        HWND top = anchor;
        for (HWND next = anchor; next; next = GetParent(next)) top = next;
        owner_ = implicit && anchor ? GetLastActivePopup(anchor) : anchor;
        // CWnd::GetSafeOwner_(NULL, &top) chooses the last active popup,
        // while also disabling the outer owner when it is a different HWND.
        if (top && top != owner_ && IsWindowEnabled(top)) {
            disabledTop_ = top;
            EnableWindow(top, FALSE);
        }
    }
    ~DialogOwner() { if (disabledTop_ && IsWindow(disabledTop_)) EnableWindow(disabledTop_, TRUE); }
    DialogOwner(const DialogOwner&) = delete;
    DialogOwner& operator=(const DialogOwner&) = delete;
    HWND Window() const noexcept { return owner_; }
    void PrepareMessage() const noexcept {
        // The application message-box wrapper re-enables this selected
        // popup before MessageBox disables it, preserving focus restoration.
        if (owner_ != disabledTop_) EnableWindow(owner_, TRUE);
    }
private:
    HWND owner_ = nullptr, disabledTop_ = nullptr;
};

class ModalContext final : public jpeg_ui::DialogContext {
public:
    ModalContext(HINSTANCE instance, HWND anchor, bool implicit = true) noexcept
        : ownerScope_(anchor, implicit) {
        resources = instance;
        owner = ownerScope_.Window();
        application_caption = L"JPEGsnoop";
        center_system_dialogs = true;
    }
    void PrepareMessage() const noexcept { ownerScope_.PrepareMessage(); }
private:
    DialogOwner ownerScope_;
};

class FileDialogEvents final : public IFileDialogEvents, public IFileDialogControlEvents {
public:
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id, void** object) noexcept override {
        if (!object) return E_POINTER;
        *object = nullptr;
        if (id == IID_IUnknown || id == IID_IFileDialogEvents) *object = static_cast<IFileDialogEvents*>(this);
        else if (id == IID_IFileDialogControlEvents) *object = static_cast<IFileDialogControlEvents*>(this);
        else return E_NOINTERFACE;
        AddRef(); return S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() noexcept override { return ++references_; }
    ULONG STDMETHODCALLTYPE Release() noexcept override {
        const ULONG remaining = --references_;
        if (!remaining) delete this;
        return remaining;
    }
    HRESULT STDMETHODCALLTYPE OnFileOk(IFileDialog* dialog) noexcept override {
        ComOwner<IShellItem> item;
        if (SUCCEEDED(dialog->GetResult(item.address()))) {
            ComOwner<IFileSaveDialog> save;
            if (SUCCEEDED(dialog->QueryInterface(IID_IFileSaveDialog, reinterpret_cast<void**>(save.address())))) {
                ComOwner<IPropertyStore> properties;
                if (SUCCEEDED(save->GetProperties(properties.address()))) {
                    ComOwner<IOleWindow> window;
                    HWND dialogWindow = nullptr;
                    if (SUCCEEDED(dialog->QueryInterface(IID_IOleWindow, reinterpret_cast<void**>(window.address()))))
                        window->GetWindow(&dialogWindow);
                    save->ApplyProperties(item.operator->(), properties.operator->(), dialogWindow, nullptr);
                }
            }
        }
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE OnFolderChanging(IFileDialog*, IShellItem*) noexcept override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnFolderChange(IFileDialog*) noexcept override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnSelectionChange(IFileDialog*) noexcept override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnShareViolation(IFileDialog*, IShellItem*, FDE_SHAREVIOLATION_RESPONSE* response) noexcept override {
        if (!response) return E_POINTER;
        *response = FDESVR_DEFAULT; return S_OK;
    }
    HRESULT STDMETHODCALLTYPE OnTypeChange(IFileDialog* dialog) noexcept override {
        UINT selected = 0; dialog->GetFileTypeIndex(&selected); return S_OK;
    }
    HRESULT STDMETHODCALLTYPE OnOverwrite(IFileDialog*, IShellItem*, FDE_OVERWRITE_RESPONSE* response) noexcept override {
        if (!response) return E_POINTER;
        *response = FDEOR_DEFAULT; return S_OK;
    }
    HRESULT STDMETHODCALLTYPE OnItemSelected(IFileDialogCustomize*, DWORD, DWORD) noexcept override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnButtonClicked(IFileDialogCustomize*, DWORD) noexcept override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnCheckButtonToggled(IFileDialogCustomize*, DWORD, BOOL) noexcept override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnControlActivating(IFileDialogCustomize*, DWORD) noexcept override { return S_OK; }
private:
    ~FileDialogEvents() = default;
    std::atomic<ULONG> references_{1};
};

class FileDialogSubscription final {
public:
    explicit FileDialogSubscription(IFileDialog* dialog) : dialog_(dialog), events_(new FileDialogEvents) {
        if (FAILED(dialog_->Advise(events_, &cookie_))) {
            events_->Release(); throw std::runtime_error("cannot connect file dialog events");
        }
    }
    ~FileDialogSubscription() { dialog_->Unadvise(cookie_); events_->Release(); }
private:
    IFileDialog* dialog_;
    FileDialogEvents* events_;
    DWORD cookie_ = 0;
};

class FileDialogApartment final {
public:
    FileDialogApartment() {
        if (FAILED(CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED)))
            throw std::runtime_error("file dialog requires the owner COM apartment");
    }
    ~FileDialogApartment() { CoUninitialize(); }
};

class FileDialogOwner final {
public:
    explicit FileDialogOwner(HWND anchor) : focus_(GetFocus()), ownerScope_(anchor), owner_(ownerScope_.Window()),
                                          enabled_(owner_ && IsWindowEnabled(owner_)) {
        if (enabled_) EnableWindow(owner_, FALSE);
    }
    ~FileDialogOwner() {
        if (enabled_ && IsWindow(owner_)) EnableWindow(owner_, TRUE);
        if (IsWindow(focus_)) SetFocus(focus_);
    }
    HWND Window() const noexcept { return owner_; }
private:
    HWND focus_;
    DialogOwner ownerScope_;
    HWND owner_;
    bool enabled_;
};

bool ChooseFile(HWND owner, bool save, const wchar_t* caption, const wchar_t* extension,
                std::span<const COMDLG_FILTERSPEC> filters, std::wstring& path,
                FILEOPENDIALOGOPTIONS requiredOptions = 0)
{
    const FileDialogApartment apartment;
    ComOwner<IFileDialog> dialog;
    HRESULT result = CoCreateInstance(save ? CLSID_FileSaveDialog : CLSID_FileOpenDialog, nullptr,
        CLSCTX_INPROC_SERVER, IID_IFileDialog, reinterpret_cast<void**>(dialog.address()));
    if (FAILED(result)) throw std::runtime_error("cannot create file dialog");
    ComOwner<IFileDialogCustomize> customize;
    result = dialog->QueryInterface(IID_IFileDialogCustomize, reinterpret_cast<void**>(customize.address()));
    if (FAILED(result)) throw std::runtime_error("cannot initialize file dialog controls");
    const FileDialogSubscription subscription(dialog.operator->());
    const FileDialogOwner modalOwner(owner);
    owner = modalOwner.Window();
    const jpeg_ui::detail::SystemDialogPlacement placement({GetModuleHandleW(nullptr), owner, L"JPEGsnoop", true});
    // The shell creates parts of its window during these calls. Retain the
    // original common-dialog initialization order as well as its final flags.
    if (caption) result = dialog->SetTitle(caption);
    if (SUCCEEDED(result) && extension) result = dialog->SetDefaultExtension(extension);
    if (SUCCEEDED(result)) result = dialog->SetFileTypes(static_cast<UINT>(filters.size()), filters.data());
    if (SUCCEEDED(result)) result = dialog->SetFileTypeIndex(1);
    const std::filesystem::path initial(path);
    if (SUCCEEDED(result)) result = dialog->SetFileName(initial.filename().c_str());
    if (SUCCEEDED(result) && initial.has_parent_path()) {
        ComOwner<IShellItem> directory;
        if (SUCCEEDED(SHCreateItemFromParsingName(initial.parent_path().c_str(), nullptr,
                IID_IShellItem, reinterpret_cast<void**>(directory.address()))))
            result = dialog->SetFolder(directory.operator->());
    }
    FILEOPENDIALOGOPTIONS options{};
    if (SUCCEEDED(result)) result = dialog->GetOptions(&options);
    constexpr DWORD mapped = FOS_ALLOWMULTISELECT | FOS_CREATEPROMPT | FOS_DONTADDTORECENT |
        FOS_FILEMUSTEXIST | FOS_FORCESHOWHIDDEN | FOS_NOCHANGEDIR | FOS_NODEREFERENCELINKS |
        FOS_NOREADONLYRETURN | FOS_NOTESTFILECREATE | FOS_NOVALIDATE | FOS_OVERWRITEPROMPT |
        FOS_PATHMUSTEXIST | FOS_SHAREAWARE | FOS_HIDEPINNEDPLACES | FOS_PICKFOLDERS;
    if (SUCCEEDED(result)) result = dialog->SetOptions((options & ~mapped) | FOS_FORCEFILESYSTEM |
        (save ? FOS_OVERWRITEPROMPT : FOS_FILEMUSTEXIST) | requiredOptions);
    if (FAILED(result)) throw std::runtime_error("cannot configure file dialog");
    result = dialog->Show(owner);
    if (result == HRESULT_FROM_WIN32(ERROR_CANCELLED)) return false;
    if (FAILED(result)) throw std::runtime_error("file dialog failed");
    ComOwner<IShellItem> selection;
    result = dialog->GetResult(selection.address());
    PWSTR name = nullptr;
    if (SUCCEEDED(result)) result = selection->GetDisplayName(SIGDN_FILESYSPATH, &name);
    if (FAILED(result) || !name) throw std::runtime_error("file dialog did not return a filesystem path");
    try { path = name; } catch (...) { CoTaskMemFree(name); throw; }
    CoTaskMemFree(name);
    return true;
}
} // namespace

struct Application::State {
    HINSTANCE instance;
    app::Configuration configuration{app::WindowsConfigurationServices()};
    app::SignatureStore signatureStore;
    forensic::SignatureDatabase signatures;
    std::unique_ptr<app::Document> document;
    // CDocument path and the decoder's retained input path have distinct
    // lifetimes: File New clears this path but preserves the preview/core.
    std::wstring documentPath;
    std::wstring openedDocumentPath;
    NativeImageView image;
    MainFrame frame;
    std::vector<std::wstring> recent;
    std::atomic<bool> stop{false};
    std::atomic<DWORD> deliveryError{ERROR_SUCCESS};
    std::thread worker;
    app::BatchResult batchResult;
    bool batchInteractive = true;
    bool ole = false;

    explicit State(HINSTANCE value) : instance(value) {}
    ~State() {
        stop.store(true);
        if (worker.joinable()) worker.join();
        if (frame.Window()) DestroyWindow(frame.Window());
        image.Close();
        document.reset();
        if (ole) OleUninitialize();
    }

    ModalContext Context(HWND owner = nullptr) const {
        return {instance, owner ? owner : frame.Window(), owner == nullptr};
    }
    int Message(std::wstring_view text, unsigned flags = 0) const {
        const std::wstring terminated(text);
        const auto context = Context();
        context.PrepareMessage();
        const jpeg_ui::detail::SystemDialogPlacement placement(context);
        if (!(flags & MB_ICONMASK)) {
            switch (flags & MB_TYPEMASK) {
            case MB_OK: case MB_OKCANCEL: flags |= MB_ICONEXCLAMATION; break;
            case MB_YESNO: case MB_YESNOCANCEL: flags |= MB_ICONQUESTION; break;
            default: break;
            }
        }
        return MessageBoxW(context.owner, terminated.c_str(), context.application_caption, flags);
    }
    void Error(std::wstring_view text) const { Message(text); }
    void Append(std::wstring_view text, COLORREF color = RGB(1, 1, 1)) {
        const LogFragment line{text, color};
        if (!frame.AppendLog({&line, 1})) throw std::runtime_error("cannot update log");
    }
    void FlushLog(bool replace) {
        std::vector<LogFragment> lines;
        lines.reserve(document->Log().Count());
        for (std::size_t index = 0; index < document->Log().Count(); ++index) {
            const auto* line = document->Log().Get(index);
            lines.push_back({line->text, line->color});
        }
        if (!(replace ? frame.ReplaceLog(lines) : frame.AppendLog(lines, true)))
            throw std::runtime_error("cannot transfer decoder report");
        document->Log().Clear();
        image.Refresh(); frame.UpdateCommands();
        if (const auto preview = document->CameraPreviewRange(); preview.bytes)
            frame.SetStatus(FrameStatusPart::general,
                Format(L"Embedded JPEG preview at byte %I64u (%I64u bytes)",
                       preview.offset, preview.bytes));
    }
    void LoadRecent() {
        HKEY key = nullptr;
        // LoadStdProfileSettings queries the inherited preview preference
        // before loading the application configuration. Its section exists
        // even when it has no saved values.
        if (RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\ImpulseAdventure\\JPEGsnoop\\Settings", 0,
                nullptr, 0, KEY_READ | KEY_WRITE, nullptr, &key, nullptr) == ERROR_SUCCESS) RegCloseKey(key);
        key = nullptr;
        if (RegOpenKeyExW(HKEY_CURRENT_USER, recentKey, 0, KEY_READ, &key) != ERROR_SUCCESS) return;
        for (unsigned index = 1; index <= 4; ++index) {
            const auto name = L"File" + std::to_wstring(index);
            DWORD bytes = 0, type = 0;
            if (RegQueryValueExW(key, name.c_str(), nullptr, &type, nullptr, &bytes) != ERROR_SUCCESS ||
                type != REG_SZ || !bytes || bytes > 65536 || bytes % sizeof(wchar_t)) continue;
            std::wstring value(bytes / sizeof(wchar_t), L'\0');
            if (RegQueryValueExW(key, name.c_str(), nullptr, &type, reinterpret_cast<BYTE*>(value.data()), &bytes) != ERROR_SUCCESS)
                continue;
            value.resize(wcsnlen(value.data(), value.size()));
            if (!value.empty()) recent.push_back(std::move(value));
        }
        RegCloseKey(key);
    }
    void StoreRecent() {
        // The original MRU writer replaces its section, leaving no empty
        // Recent File List key when the application has never opened a file.
        RegDeleteTreeW(HKEY_CURRENT_USER, recentKey);
        if (recent.empty()) return;
        HKEY key = nullptr;
        if (RegCreateKeyExW(HKEY_CURRENT_USER, recentKey, 0, nullptr, 0, KEY_WRITE, nullptr, &key, nullptr) != ERROR_SUCCESS)
            throw std::runtime_error("cannot store recent files");
        for (unsigned index = 0; index < 4; ++index) {
            const auto name = L"File" + std::to_wstring(index + 1);
            if (index < recent.size()) RegSetValueExW(key, name.c_str(), 0, REG_SZ,
                reinterpret_cast<const BYTE*>(recent[index].c_str()), static_cast<DWORD>((recent[index].size() + 1) * sizeof(wchar_t)));
            else RegDeleteValueW(key, name.c_str());
        }
        RegCloseKey(key);
    }
    void AddRecent(const std::wstring& path) {
        recent.erase(std::remove_if(recent.begin(), recent.end(), [&](const auto& entry) {
            return CompareStringOrdinal(entry.c_str(), -1, path.c_str(), -1, TRUE) == CSTR_EQUAL;
        }), recent.end());
        recent.insert(recent.begin(), path);
        if (recent.size() > 4) recent.resize(4);
        frame.SetRecentFiles(recent);
    }
    void Coach() {
        if (configuration.bDecodeScanImg && configuration.bCoachDecodeIdct) {
            jpeg_ui::NoteModel note{configuration.bDecodeScanImgAc ? COACH_DECODE_IDCT_AC : COACH_DECODE_IDCT_DC, true};
            const auto result = jpeg_ui::show_note(Context(), note);
            if (result.failed()) throw std::runtime_error("cannot show decode note");
            configuration.bCoachDecodeIdct = !note.coach_off;
            configuration.Dirty();
        }
    }
    bool Reprocess(bool changed = false) {
        Coach();
        frame.ClearLog();
        if (changed) document->Decoder().ImgSrcChanged();
        const HCURSOR previous = SetCursor(LoadCursorW(nullptr, IDC_WAIT));
        bool result = false;
        try { result = document->Analyze(documentPath, true); }
        catch (...) { SetCursor(previous); throw; }
        SetCursor(previous);
        FlushLog(true);
        return result;
    }
    std::wstring FileTitle(const std::wstring& path) const {
        std::wstring title(path.size() + 1, L'\0');
        if (title.size() <= std::numeric_limits<WORD>::max() &&
            GetFileTitleW(path.c_str(), title.data(), static_cast<WORD>(title.size())) == 0)
            title.resize(wcslen(title.c_str()));
        else title = std::filesystem::path(path).filename().wstring();
        return title;
    }
    void ReportOpenFailure(const std::wstring& path, DWORD error) {
        auto message = app::FileExceptionMessage(app::FileExceptionCause(error), path);
        // CDocument::ReportSaveLoadException uses a _MAX_PATH-1 buffer,
        // distinct from the core decoder's larger error buffer.
        if (message.size() > MAX_PATH - 2) message.resize(MAX_PATH - 2);
        Message(message, MB_ICONEXCLAMATION);
    }
    bool LoadSourceLog(const std::wstring& path) {
        // The inherited document first opens read/share-deny-write, before
        // deleting its old contents. A failed admission preserves the old
        // frontend, preview, core path and overwrite-protection mirror.
        const HANDLE file = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE) { ReportOpenFailure(path, GetLastError()); return false; }
        SourceLogStream source{file};
        frame.ClearLog();
        SendMessageW(frame.LogWindow(), EM_SETMODIFY, TRUE, 0);
        LARGE_INTEGER length{};
        if (!GetFileSizeEx(file, &length)) source.error = GetLastError();
        else if (length.QuadPart != 0) {
            EDITSTREAM stream{};
            stream.dwCookie = reinterpret_cast<DWORD_PTR>(&source);
            stream.pfnCallback = ReadSourceLog;
            SendMessageW(frame.LogWindow(), EM_STREAMIN, SF_RTF, reinterpret_cast<LPARAM>(&stream));
            InvalidateRect(frame.LogWindow(), nullptr, FALSE);
            // CRichEditView checks only the file callback's error. Ordinary
            // JPEG bytes are not RTF, and the parser's dwError is ignored.
        }
        if (!CloseHandle(file) && !source.error) source.error = GetLastError();
        if (source.error) {
            frame.ClearLog();
            ReportOpenFailure(path, source.error);
            return false;
        }
        SendMessageW(frame.LogWindow(), EM_SETMODIFY, FALSE, 0);
        return true;
    }
    bool SaveModified() {
        if (!SendMessageW(frame.LogWindow(), EM_GETMODIFY, 0, 0)) return true;
        const std::wstring name = documentPath.empty() ? L"Untitled" : FileTitle(documentPath);
        const wchar_t* prompt = nullptr;
        const int length = LoadStringW(instance, 0xf103, reinterpret_cast<LPWSTR>(&prompt), 0);
        if (length <= 0) throw std::runtime_error("missing original save-modified prompt");
        std::wstring question(prompt, static_cast<std::size_t>(length));
        const auto argument = question.find(L"%1");
        if (argument == std::wstring::npos) throw std::runtime_error("invalid original save-modified prompt");
        question.replace(argument, 2, name);
        const int answer = Message(question, MB_YESNOCANCEL);
        if (answer == IDCANCEL) return false;
        if (answer != IDYES) return true;

        std::wstring path = documentPath;
        // INVALID_FILE_ATTRIBUTES includes READONLY, just as the inherited
        // save command: a missing/unnamed source asks for another filename.
        if (GetFileAttributesW(path.c_str()) & FILE_ATTRIBUTE_READONLY) {
            static constexpr COMDLG_FILTERSPEC filters[]{
                {L"JPEG Image/Video (*.jpg;*.jpeg;*.avi;*.mov)", L"*.jpg;*.jpeg;*.avi;*.mov"},
                {L"All Files (*.*)", L"*.*"}};
            if (path.empty()) path = L"Untitled.jpg";
            if (!ChooseFile(frame.Window(), true, L"Save As", L"jpg", filters, path, FOS_PATHMUSTEXIST)) return false;
        }
        if (SameInput(openedDocumentPath, path)) Message(L"NOTE: Attempt to overwrite source file prevented");
        else {
            SaveTransaction transaction(path);
            EDITSTREAM stream{}; stream.dwCookie = reinterpret_cast<DWORD_PTR>(&transaction); stream.pfnCallback = StreamLog;
            // The inherited document keeps its RTF stream format. The menu's
            // explicit log Save As temporarily selects plain text separately.
            SendMessageW(frame.LogWindow(), EM_STREAMOUT, SF_RTF, reinterpret_cast<LPARAM>(&stream));
            if (stream.dwError || !transaction.Commit()) throw std::runtime_error("cannot save modified report");
            SendMessageW(frame.LogWindow(), EM_SETMODIFY, FALSE, 0);
        }
        documentPath = FullPath(path);
        frame.SetTitle(FileTitle(documentPath) + L" - JPEGsnoop");
        AddRecent(documentPath);
        return true;
    }
    void NewDocument() {
        document->ResetGuiDocument(); documentPath.clear(); openedDocumentPath.clear(); frame.ClearLog();
        frame.SetTitle(L"Untitled - JPEGsnoop"); image.Refresh();
    }
    enum class OpenOutcome { opened, cancelled, failed };
    OpenOutcome Open(std::wstring_view input, bool dropped = false) {
        // The log view's Explorer drop calls the document directly in the
        // original, including while command routing is disabled for Batch.
        // Batch owns independent configuration/decoder copies; this document
        // and its frontend state remain on the UI thread.
        if (frame.BatchRunning() && !dropped) return OpenOutcome::cancelled;
        std::wstring path;
        if (dropped) path = FullPath(input);
        else if (!TemplatePath(frame.Window(), input, path)) return OpenOutcome::failed;
        if (!dropped) {
            if (!documentPath.empty() && lstrcmpiW(documentPath.c_str(), path.c_str()) == 0) {
                ShowWindow(frame.Window(), IsIconic(frame.Window()) ? SW_RESTORE : SW_SHOW);
                SetForegroundWindow(frame.Window());
                return OpenOutcome::opened;
            }
            if (!SaveModified()) return OpenOutcome::cancelled;
        }
        const LRESULT wasModified = SendMessageW(frame.LogWindow(), EM_GETMODIFY, 0, 0);
        if (!dropped) SendMessageW(frame.LogWindow(), EM_SETMODIFY, FALSE, 0);
        if (!LoadSourceLog(path)) {
            if (!dropped && !SendMessageW(frame.LogWindow(), EM_GETMODIFY, 0, 0))
                SendMessageW(frame.LogWindow(), EM_SETMODIFY, wasModified, 0);
            frame.UpdateCommands();
            return OpenOutcome::failed;
        }
        document->ResetGuiDocument();
        openedDocumentPath.clear();
        documentPath = path;
        // SetPathName/MRU and the protected opened path precede Reprocess,
        // even if the decoder's later reopen fails.
        frame.SetTitle(FileTitle(path) + L" - JPEGsnoop");
        AddRecent(path);
        openedDocumentPath = path;
        configuration.nPosStart = 0;
        configuration.strCurFname = path;
        Coach();
        frame.ClearLog();
        const HCURSOR previous = SetCursor(LoadCursorW(nullptr, IDC_WAIT));
        bool okay = false;
        try { okay = document->Analyze(path, true); }
        catch (...) { SetCursor(previous); throw; }
        SetCursor(previous);
        FlushLog(true);
        if (!okay && !dropped) {
            if (!SendMessageW(frame.LogWindow(), EM_GETMODIFY, 0, 0))
                SendMessageW(frame.LogWindow(), EM_SETMODIFY, wasModified, 0);
            else NewDocument();
        }
        return okay ? OpenOutcome::opened : OpenOutcome::failed;
    }
    void OpenRecent(std::size_t index) {
        if (index >= recent.size()) return;
        const std::wstring path = recent[index];
        // CWinApp removes the selected MRU slot only when template Open
        // fails. A cancelled SaveModified explicitly retains that slot.
        // Keep the original index even if a late reopen has reordered MRU.
        if (Open(path) == OpenOutcome::failed && index < recent.size()) {
            recent.erase(recent.begin() + static_cast<std::ptrdiff_t>(index));
            frame.SetRecentFiles(recent);
        }
    }
    void OpenDialog() {
        static constexpr COMDLG_FILTERSPEC filters[] = {
            {L"JPEG Image (*.jpg;*.jpeg)", L"*.jpg;*.jpeg"}, {L"Thumbnail (*.thm)", L"*.thm"},
            {L"AVI Movie (*.avi)", L"*.avi"}, {L"QuickTime Movie (*.mov)", L"*.mov"},
            {L"Digital Negative (*.dng)", L"*.dng"},
            {L"RAW Image (*.crw;*.cr2;*.nef;*.orf;*.pef)", L"*.crw;*.cr2;*.nef;*.orf;*.pef"},
            {L"PDF Files (*.pdf)", L"*.pdf"}, {L"Photoshop Files (*.psd)", L"*.psd"}, {L"All Files (*.*)", L"*.*"}};
        std::wstring path;
        if (ChooseFile(frame.Window(), false, L"Open Image / Video file", L".jpg", filters, path)) Open(path);
    }
    void SaveLog() {
        static constexpr COMDLG_FILTERSPEC filters[]{{L"Log - Plain Text (*.txt)", L"*.txt"}, {L"All Files (*.*)", L"*.*"}};
        std::wstring path = documentPath + L".txt";
        if (!ChooseFile(frame.Window(), true, L"Save JPEGsnoop Log File", L".txt", filters, path)) return;
        if (SameInput(openedDocumentPath, path)) { Message(L"NOTE: Attempt to overwrite source file prevented"); return; }
        SaveTransaction transaction(path);
        EDITSTREAM stream{}; stream.dwCookie = reinterpret_cast<DWORD_PTR>(&transaction); stream.pfnCallback = StreamLog;
        SendMessageW(frame.LogWindow(), EM_STREAMOUT, SF_TEXT, reinterpret_cast<LPARAM>(&stream));
        if (stream.dwError || !transaction.Commit()) throw std::runtime_error("cannot save log");
        SendMessageW(frame.LogWindow(), EM_SETMODIFY, FALSE, 0);
    }
    void Offset() {
        if (!document->IsAnalyzed() || !document->Open(document->Path())) return;
        jpeg_ui::OffsetModel offset{configuration.nPosStart};
        if (jpeg_ui::show_offset(Context(), offset).accepted()) {
            configuration.nPosStart = offset.value;
            document->AnalyzeOpenInput(offset.value, true);
            FlushLog(true); document->Decoder().ImgSrcChanged(); image.Refresh();
        }
        document->Close();
    }
    core::WindowCallbacks WindowStatus() {
        return {this, [](void* context, core::WindowProgress progress) {
            auto& self = *static_cast<State*>(context);
            if (progress.done) self.frame.SetStatus(FrameStatusPart::general, L"Done");
            else {
                const float percent = static_cast<float>(progress.position) * 100.0f / static_cast<float>(progress.total);
                self.frame.SetStatus(FrameStatusPart::general, Format(L"Searching %3.f%% (%lu of %lu)...",
                    static_cast<double>(percent), static_cast<unsigned long>(progress.position),
                    static_cast<unsigned long>(progress.total)));
            }
        }, nullptr};
    }
    void Search(bool forward) {
        // The GUI opens first, so a missing source preserves the original
        // open-error path instead of being reported as a failed marker search.
        if (!document->Open(document->Path())) return;
        try {
            document->Decoder().ImgSrcChanged();
            if (forward || configuration.nPosStart > 0) {
                frame.SetStatus(FrameStatusPart::general, forward ? L"Searching forward..." : L"Searching reverse...");
                // This binding remains after the first actual GUI search,
                // matching the old buffer's retained status-bar pointer.
                document->Window().SetCallbacks(WindowStatus());
                std::uint32_t found = 0;
                const bool match = document->Window().BufSearch(configuration.nPosStart, 0xffd8ff, 3, forward, found);
                frame.SetStatus(FrameStatusPart::general, L"Done");
                if (match) { configuration.nPosStart = found; Reprocess(); }
                else {
                    if (!forward) configuration.nPosStart = 0;
                    if (configuration.bInteractive)
                        Message(forward ? L"No SOI Marker found in Forward search" : L"No SOI Marker found in Reverse search");
                    if (!forward) Reprocess();
                }
            }
            document->Close();
        } catch (...) { document->Close(); throw; }
    }
    void Settings() {
        jpeg_ui::SettingsModel model{configuration.strDbDir, configuration.nErrMaxDecodeScan};
        jpeg_ui::SettingsActions actions;
        actions.context = this;
        actions.browse_directory = [](void*, HWND owner, std::wstring_view caption, std::wstring& result) {
            return jpeg_shell::browse_database(owner, caption, result) == jpeg_shell::FolderStatus::selected;
        };
        actions.default_directory = [](void* pointer) { return static_cast<State*>(pointer)->configuration.GetDefaultDbDir(); };
        actions.reset_coach = [](void* pointer) { static_cast<State*>(pointer)->configuration.CoachReset(); };
        if (jpeg_ui::show_settings(Context(), model, actions).accepted()) {
            configuration.strDbDir = model.database_directory;
            configuration.nErrMaxDecodeScan = model.maximum_scan_errors;
            configuration.Dirty(); signatureStore.SetDirectory(configuration.strDbDir);
            configuration.RegistryStore();
        }
    }
    void ManageDatabase() {
        document->Decoder().ImgSrcChanged();
        jpeg_ui::DatabaseManageModel model;
        for (unsigned index = 0; index < signatures.DatabaseExtraGetNum(); ++index) {
            const auto entry = signatures.DatabaseExtraGet(index);
            const bool software = entry.eEditor == forensic::ENUM_EDITOR_SW;
            model.rows.push_back({software ? entry.strMSwDisp : entry.strXMake,
                                  software ? L"" : entry.strXModel, entry.strUmQual});
        }
        if (jpeg_ui::show_database_manage(Context(), model).accepted()) {
            for (unsigned index = 0; index < signatures.DatabaseExtraGetNum(); ++index) signatures.SetEntryValid(index, false);
            for (const auto index : model.remaining_indices) signatures.SetEntryValid(index, true);
            if (!signatures.Store(signatureStore.Services()).ok() || !signatures.Load(signatureStore.Services()).ok())
                Error(L"Unable to store the local signature database.");
        }
    }
    bool Submit(const forensic::SignatureSubmission& entry) {
        const auto result = signatures.Submit(entry, signatureStore.Services());
        if (!result.ok()) Error(L"Unable to store the local signature database.");
        return result.ok();
    }
    void AddSignature() {
        jpeg_ui::DatabaseSubmitModel model;
        std::wstring rotated;
        forensic::teDbAdd suggestion;
        document->Decoder().GetDecodeSummary(model.signature, rotated, model.make, model.model,
            model.quality, model.software, suggestion);
        if (model.signature == L"NONE") {
            const wchar_t* text = L"No valid signature could be created, so DB submit is temporarily disabled";
            document->Log().Append(core::AnalysisStyle::error, text); FlushLog(false); Message(text); return;
        }
        model.user_software = model.software;
        model.source = suggestion == forensic::DB_ADD_SUGGEST_CAM ? 0 : suggestion == forensic::DB_ADD_SUGGEST_SW ? 1 : 2;
        if (jpeg_ui::show_database_submit(Context(), model).accepted()) {
            const auto source = model.source == 0 ? forensic::ENUM_SOURCE_CAM : model.source == 1 ?
                forensic::ENUM_SOURCE_SW : forensic::ENUM_SOURCE_UNSURE;
            document->Decoder().PrepareSendSubmit(model.quality, source, model.user_software, model.notes);
            FlushLog(false);
        }
    }
    void Lookup() {
        jpeg_ui::LookupModel model;
        document->Image().GetImageSize(model.width, model.height);
        const jpeg_ui::LookupAction action{this, [](void* pointer, std::uint32_t x, std::uint32_t y,
                                                  std::uint32_t& byte, std::uint32_t& bit) {
            static_cast<State*>(pointer)->document->Image().LookupFilePosPix(x, y, byte, bit);
        }};
        jpeg_ui::show_lookup(Context(), model, action);
    }
    void Detail() {
        jpeg_ui::DecodeDetailModel model;
        auto& scan = document->Image();
        scan.GetDetailVlc(model.enabled, model.mcu_x, model.mcu_y, model.mcu_length);
        const auto count = scan.GetMarkerCount();
        if (count) {
            auto first = scan.GetMarkerBlk(count >= 2 ? count - 2 : count - 1);
            first.x *= 8; first.y *= 8;
            const auto begin = scan.PixelToMcu(first);
            model.load_x = static_cast<unsigned>(begin.x); model.load_y = static_cast<unsigned>(begin.y);
            if (count >= 2) {
                auto last = scan.GetMarkerBlk(count - 1); last.x *= 8; last.y *= 8;
                const auto end = scan.PixelToMcu(last);
                const auto a = scan.McuXyToLinear(begin), b = scan.McuXyToLinear(end);
                model.load_length = std::max(a, b) - std::min(a, b) + 1;
            }
        }
        if (jpeg_ui::show_decode_detail(Context(), model).accepted())
            scan.SetDetailVlc(model.enabled, model.mcu_x, model.mcu_y, model.mcu_length);
    }
    void Overlay() {
        bool again;
        do {
            if (!document->Open(document->Path())) return;
            std::uint8_t* data = nullptr; unsigned length = 0, start = 0;
            const bool enabled = document->Window().OverlayGet(0, data, length, start);
            std::wstring hex, binary;
            if (enabled) for (unsigned index = 0; index < length; ++index) {
                hex += Format(L"%02X", data[index]);
                for (unsigned bit = 0; bit < 8; ++bit) binary += data[index] & (0x80u >> bit) ? L'1' : L'0';
                binary += L' ';
            }
            jpeg_ui::OverlayModel model(enabled, start, length, std::move(hex), std::move(binary));
            const jpeg_ui::OverlayAction action{this, [](void* pointer, std::uint32_t offset, bool clean) {
                return static_cast<State*>(pointer)->document->Window().Buf(offset, clean);
            }};
            if (jpeg_ui::show_overlay(Context(), model, action).accepted()) {
                std::array<std::uint8_t, 16> bytes{};
                const auto count = std::min(bytes.size(), model.replacement_hex.size() / 2);
                for (std::size_t index = 0; index < count; ++index)
                    bytes[index] = static_cast<std::uint8_t>(wcstoul(model.replacement_hex.substr(index * 2, 2).c_str(), nullptr, 16));
                if (model.enabled) {
                    if (model.length > bytes.size() || !document->Window().OverlayInstall(0, bytes.data(), model.length,
                        model.offset, 0, 0, 0, 0, 0, 0, 0)) Error(L"Unable to apply file overlay.");
                } else document->Window().OverlayRemoveAll();
                Reprocess(true);
            }
            document->Close(); again = model.apply;
        } while (again);
    }
    void ExportJpeg() {
        jpeg_ui::ExportJpegModel model;
        bool avi = false; document->Decoder().GetAviMode(avi, model.insert_dht);
        const auto selection = jpeg_ui::show_export_jpeg(Context(), model);
        if (selection.failed()) throw std::runtime_error("cannot show JPEG export options");
        app::JpegExportOptions options;
        if (selection.accepted()) {
            options.overlay = model.overlays; options.forceSoi = model.force_soi; options.forceEoi = model.force_eoi;
            options.ignoreMissingEoi = model.ignore_eoi; options.all = model.extract_all; options.insertAviDht = model.insert_dht;
        }
        // The original Cancel dismisses the settings but still requests a
        // filename, using default flags if that second dialog is accepted.
        static constexpr COMDLG_FILTERSPEC filters[]{{L"JPEG Image (*.jpg)", L"*.jpg"}, {L"All Files (*.*)", L"*.*"}};
        std::wstring path = documentPath + L".export.jpg";
        if (!ChooseFile(frame.Window(), true, L"Save Exported JPEG file as", L".jpg", filters, path)) {
            document->Log().Append(core::AnalysisStyle::error, L"  User cancelled");
            return;
        }
        if (SameInput(documentPath, path)) { Message(L"NOTE: Attempt to overwrite source file prevented"); return; }
        frame.ClearLog();
        document->ExtractJpeg(documentPath, path, options);
        FlushLog(false);
    }
    void ExportTiff() {
        static constexpr COMDLG_FILTERSPEC filters[]{{L"TIFF (*.tif)", L"*.tif"}, {L"All Files (*.*)", L"*.*"}};
        std::wstring path = documentPath + L".tif";
        if (!ChooseFile(frame.Window(), true, L"Output TIFF Filename", L".tif", filters, path)) return;
        jpeg_ui::ExportTiffModel model{jpeg_ui::TiffFormat::rgb8, path};
        if (!jpeg_ui::show_export_tiff(Context(), model).accepted()) return;
        if (SameInput(documentPath, path)) { Message(L"NOTE: Attempt to overwrite source file prevented"); return; }
        SaveTransaction transaction(path);
        if (!document->EncodeTiff(static_cast<unsigned>(model.format),
                [&](std::span<const std::uint8_t> bytes) { return transaction.Write(bytes); }) || !transaction.Commit())
            Error(L"Unable to write TIFF file.");
    }
    void SearchDqt() {
        static constexpr COMDLG_FILTERSPEC filters[]{{L"Executable (*.exe)", L"*.exe"},
            {L"DLL Library (*.dll)", L"*.dll"}, {L"All Files (*.*)", L"*.*"}};
        std::wstring path;
        const wchar_t* title = L"Open EXE / DLL file";
        wchar_t resource[256]{};
        if (LoadStringW(instance, IDS_CAL_EXE_OPEN, resource, 256)) title = resource;
        if (!ChooseFile(frame.Window(), false, title, L".exe", filters, path)) return;
        core::ReadOnlyFileReader file; core::IoError error{};
        if (!file.Open({path, {}}, error)) { Error(Format(L"ERROR: Couldn't open file [%s]", path)); return; }
        core::NativeWindow input;
        input.SetCallbacks(WindowStatus());
        if (!input.Bind(file, {0, file.Size()})) throw std::runtime_error("cannot bind DQT search file");
        input.BufLoadWindow(0);
        auto& log = document->Log();
        const auto line = [&](std::wstring_view text) { log.Append(core::AnalysisStyle::text, text); };
        log.Append(core::AnalysisStyle::header, L"*** Searching Executable for DQT ***");
        line(Format(L"  Filename: [%s]", path)); line(Format(L"  Size:     [%lu]", static_cast<unsigned long>(file.Size())));
        bool baseline = true, same = true; unsigned sets = 1;
        auto& scan = document->Image(); auto& decoder = document->Decoder();
        if (document->IsAnalyzed()) {
            const unsigned value = scan.GetDqtEntry(0, 0);
            for (unsigned index = 1; index < 64; ++index) {
                if (scan.GetDqtEntry(0, index) != value) same = false;
                if (scan.GetDqtEntry(0, index) > 255) baseline = false;
            }
            if (same) {
                log.Append(core::AnalysisStyle::warning, Format(L"  NOTE: Because the JPEG's DQT Luminance table is constant nValue (0x%02X),_T(", value));
                log.Append(core::AnalysisStyle::warning, L")        matching for this table has been disabled.");
                log.Append(core::AnalysisStyle::warning, L"        Please select a different reference image.");
            } else sets = 2;
        }
        line(L"  Searching for DQT Luminance tables:");
        constexpr std::array<unsigned, 5> widths{1, 2, 2, 4, 4};
        for (unsigned zigzag = 0; zigzag < 2; ++zigzag) {
            line(Format(L"    DQT Ordering: %s", zigzag ? L"post-zigzag" : L"pre-zigzag"));
            for (unsigned set = 0; set < sets; ++set) {
                line(set ? Format(L"      Matching [%s]", documentPath) : L"      Matching [JPEG Standard]");
                for (unsigned pattern = 0; pattern < widths.size(); ++pattern) {
                    const unsigned width = widths[pattern]; const bool swap = pattern == 2 || pattern == 4;
                    line(Format(L"        Searching patterns with %u-byte DQT entries%s", width,
                                swap ? L", endian byteswap" : L""));
                    if (width == 1 && !baseline) { line(L"          DQT Table is not baseline, skipping 1-byte search"); continue; }
                    std::array<std::uint8_t, 256> matrix{};
                    for (unsigned index = 0; index < 64; ++index) {
                        const unsigned coefficient = decoder.GetDqtZigZagIndex(index, zigzag != 0);
                        const unsigned value = set ? scan.GetDqtEntry(0, coefficient) : decoder.GetDqtQuantStd(coefficient);
                        for (unsigned byte = 0; byte < width; ++byte)
                            matrix[index * width + (swap || width == 1 ? byte : width - byte - 1)] =
                                static_cast<std::uint8_t>(value >> (8 * byte));
                    }
                    std::uint32_t start = 0, found = 0;
                    while (input.BufSearchX(start, matrix.data(), width * 64, true, found)) {
                        log.Append(core::AnalysisStyle::good, Format(L"          Found @ 0x%08X", found));
                        if (found == UINT32_MAX) break;
                        start = found + 1;
                    }
                }
            }
        }
        line(L"  Done Search"); FlushLog(false);
    }
    void Toggle(UINT id) {
        bool* value = nullptr; bool imageDirty = false;
        switch (id) {
        case ID_OPTIONS_DHTEXPAND: value = &configuration.bOutputDHTexpand; break;
        case ID_OPTIONS_MAKERNOTES: value = &configuration.bDecodeMaker; break;
        case ID_OPTIONS_SIGNATURESEARCH: value = &configuration.bSigSearch; break;
        case ID_OPTIONS_HIDEUKNOWNEXIFTAGS: value = &configuration.bExifHideUnknown; break;
        case ID_OPTIONS_RELAXEDPARSING: value = &configuration.bRelaxedParsing; break;
        case ID_SCANSEGMENT_DECODEIMAGE: value = &configuration.bDecodeScanImg; break;
        case ID_SCANSEGMENT_FULLIDCT: case ID_SCANSEGMENT_NOIDCT: value = &configuration.bDecodeScanImgAc; imageDirty = true; break;
        case ID_SCANSEGMENT_HISTOGRAM: value = &configuration.bHistoEn; imageDirty = true; break;
        case ID_SCANSEGMENT_HISTOGRAMY: value = &configuration.bDumpHistoY; imageDirty = true; break;
        case ID_SCANSEGMENT_DUMP: value = &configuration.bOutputScanDump; break;
        default: return;
        }
        *value = !*value; configuration.Dirty();
        if (imageDirty) document->Decoder().ImgSrcChanged();
        if (configuration.bReprocessAuto) Reprocess();
    }
    FrameCommandState Query(UINT id) {
        auto& scan = document->Image();
        const bool analyzed = document->IsAnalyzed();
        if (document->HasDisplayRaster()) {
            if (id >= ID_PREVIEW_RGB && id <= ID_PREVIEW_CR) return {false, id == ID_PREVIEW_RGB};
            if (id == ID_OVERLAYS_MCUGRID || id == ID_TOOLS_LOOKUPMCUOFFSET) return {false};
        }
        if (id >= ID_PREVIEW_RGB && id <= ID_PREVIEW_CR) return {true, scan.GetPreviewMode() == id - ID_PREVIEW_RGB + forensic::PREVIEW_RGB};
        if (id >= ID_IMAGEZOOM_12 && id <= ID_IMAGEZOOM_800) return {true, scan.GetPreviewZoomMode() == id - ID_IMAGEZOOM_12 + forensic::PRV_ZOOM_12};
        switch (id) {
        case fileNew: case fileOpen: case appAbout: case ID_FILE_OFFSET: case ID_FILE_BATCHPROCESS:
        case ID_TOOLS_SEARCHEXECUTABLEFORDQT: case ID_TOOLS_MANAGELOCALDB: case ID_OPTIONS_CONFIGURATION:
        case ID_IMAGEZOOM_ZOOMIN: case ID_IMAGEZOOM_ZOOMOUT: case ID_SCANSEGMENT_DETAILEDDECODE: return {true};
        case fileSaveAs: case ID_FILE_REPROCESS: case ID_TOOLS_SEARCHFORWARD: case ID_TOOLS_SEARCHREVERSE:
        case ID_TOOLS_LOOKUPMCUOFFSET: case ID_TOOLS_FILEOVERLAY: case ID_TOOLS_EXTRACTEMBEDDEDJPEG:
        case ID_TOOLS_EXPORTTIFF: case ID_TOOLS_ADDCAMERATODB: return {analyzed};
        case ID_OPTIONS_DHTEXPAND: return {true, configuration.bOutputDHTexpand};
        case ID_OPTIONS_MAKERNOTES: return {true, configuration.bDecodeMaker};
        case ID_OPTIONS_SIGNATURESEARCH: return {true, configuration.bSigSearch};
        case ID_OPTIONS_HIDEUKNOWNEXIFTAGS: return {true, configuration.bExifHideUnknown};
        case ID_OPTIONS_RELAXEDPARSING: return {true, configuration.bRelaxedParsing};
        case ID_SCANSEGMENT_DECODEIMAGE: return {true, configuration.bDecodeScanImg};
        case ID_SCANSEGMENT_FULLIDCT: return {configuration.bDecodeScanImg, configuration.bDecodeScanImgAc};
        case ID_SCANSEGMENT_NOIDCT: return {configuration.bDecodeScanImg, !configuration.bDecodeScanImgAc};
        case ID_SCANSEGMENT_HISTOGRAM: return {configuration.bDecodeScanImg, configuration.bHistoEn};
        case ID_SCANSEGMENT_HISTOGRAMY: return {configuration.bDecodeScanImg && configuration.bHistoEn, configuration.bDumpHistoY};
        case ID_SCANSEGMENT_DUMP: return {true, configuration.bOutputScanDump};
        case ID_OVERLAYS_MCUGRID: return {true, scan.GetPreviewOverlayMcuGrid()};
        default: return {};
        }
    }
    void Command(UINT id) {
        if (document->HasDisplayRaster() && ((id >= ID_PREVIEW_RGB && id <= ID_PREVIEW_CR) ||
            id == ID_OVERLAYS_MCUGRID || id == ID_TOOLS_LOOKUPMCUOFFSET)) return;
        if (id >= ID_PREVIEW_RGB && id <= ID_PREVIEW_CR) {
            document->Image().SetPreviewMode(id - ID_PREVIEW_RGB + forensic::PREVIEW_RGB); image.Refresh(); return;
        }
        if (id >= ID_IMAGEZOOM_12 && id <= ID_IMAGEZOOM_800) {
            document->Image().SetPreviewZoom(false, false, true, id - ID_IMAGEZOOM_12 + forensic::PRV_ZOOM_12); image.Refresh(); return;
        }
        switch (id) {
        case fileNew: if (SaveModified()) NewDocument(); break;
        case fileOpen: OpenDialog(); break;
        case fileSaveAs: SaveLog(); break;
        case appAbout: jpeg_ui::show_about(Context(), {VERSION_STR}); break;
        case ID_FILE_REPROCESS: Reprocess(true); break;
        case ID_FILE_OFFSET: Offset(); break;
        case ID_FILE_BATCHPROCESS: Batch(); break;
        case ID_FILE_STOPBATCHPROCESS: stop.store(true); Append(L"Stop requested: no new input files will start. Active files will finish safely.\n"); break;
        case ID_TOOLS_SEARCHFORWARD: Search(true); break;
        case ID_TOOLS_SEARCHREVERSE: Search(false); break;
        case ID_TOOLS_LOOKUPMCUOFFSET: Lookup(); break;
        case ID_TOOLS_FILEOVERLAY: Overlay(); break;
        case ID_TOOLS_EXTRACTEMBEDDEDJPEG: ExportJpeg(); break;
        case ID_TOOLS_EXPORTTIFF: ExportTiff(); break;
        case ID_TOOLS_ADDCAMERATODB: AddSignature(); break;
        case ID_TOOLS_MANAGELOCALDB: ManageDatabase(); break;
        case ID_TOOLS_SEARCHEXECUTABLEFORDQT: SearchDqt(); break;
        case ID_OPTIONS_CONFIGURATION: Settings(); break;
        case ID_SCANSEGMENT_DETAILEDDECODE: Detail(); break;
        case ID_OVERLAYS_MCUGRID: document->Image().SetPreviewOverlayMcuGridToggle(); image.Refresh(); break;
        case ID_IMAGEZOOM_ZOOMIN: case ID_IMAGEZOOM_ZOOMOUT:
            document->Image().SetPreviewZoom(id == ID_IMAGEZOOM_ZOOMIN, id == ID_IMAGEZOOM_ZOOMOUT, false, 0); image.Refresh(); break;
        default: Toggle(id); break;
        }
    }
    static void Progress(void* opaque, const app::BatchProgress& value) noexcept {
        auto* self = static_cast<State*>(opaque);
        try {
            auto notice = std::make_unique<app::BatchProgress>(value);
            if (PostMessageW(self->frame.Window(), batchProgressMessage, 0, reinterpret_cast<LPARAM>(notice.get()))) notice.release();
            else self->deliveryError.store(GetLastError());
        } catch (...) { self->deliveryError.store(ERROR_NOT_ENOUGH_MEMORY); }
    }
    void Batch() {
        if (worker.joinable() || frame.BatchRunning()) return;
        jpeg_ui::BatchModel model;
        model.source_directory = configuration.strBatchLastInput; model.log_directory = configuration.strBatchLastOutput;
        model.extraction_directory = configuration.strBatchExtractOutput; model.formats = configuration.strBatchRecoverFormats;
        model.workers = configuration.nBatchWorkers;
        model.minimum_value = configuration.nBatchMinExportValue; model.minimum_unit = static_cast<int>(configuration.nBatchMinExportUnit);
        model.maximum_value = configuration.nBatchMaxExportValue; model.maximum_unit = static_cast<int>(configuration.nBatchMaxExportUnit);
        model.video.minimum_value = configuration.nBatchVideoMinValue; model.video.minimum_unit = static_cast<int>(configuration.nBatchVideoMinUnit);
        model.video.maximum_value = configuration.nBatchVideoMaxValue; model.video.maximum_unit = static_cast<int>(configuration.nBatchVideoMaxUnit);
        model.auto_repair = configuration.bBatchAutoRepair;
        if (!jpeg_ui::show_batch(Context(), model).accepted()) return;
        configuration.strBatchLastInput = model.source_directory; configuration.strBatchLastOutput = model.log_directory;
        configuration.strBatchExtractOutput = model.extraction_directory; configuration.strBatchRecoverFormats = model.formats;
        configuration.nBatchWorkers = model.workers; configuration.nBatchMinExportValue = model.minimum_value;
        configuration.nBatchMinExportUnit = static_cast<unsigned>(model.minimum_unit); configuration.nBatchMaxExportValue = model.maximum_value;
        configuration.nBatchMaxExportUnit = static_cast<unsigned>(model.maximum_unit);
        if (model.maximum_unit == modernexport::MiB) configuration.nBatchExportLimitMb = model.maximum_value;
        configuration.nBatchVideoMinValue = model.video.minimum_value; configuration.nBatchVideoMinUnit = static_cast<unsigned>(model.video.minimum_unit);
        configuration.nBatchVideoMaxValue = model.video.maximum_value; configuration.nBatchVideoMaxUnit = static_cast<unsigned>(model.video.maximum_unit);
        configuration.bBatchAutoRepair = model.auto_repair; configuration.Dirty(); configuration.RegistryStore();
        app::BatchRequest request;
        request.inputDirectory = model.source_directory; request.logDirectory = model.log_directory;
        request.extractDirectory = model.extraction_directory; request.formats = model.formats;
        request.recurse = model.recurse; request.workers = model.workers;
        request.minExportBytes = modernexport::ToBytes(model.minimum_value, static_cast<unsigned>(model.minimum_unit));
        request.maxExportBytes = modernexport::ToBytes(model.maximum_value, static_cast<unsigned>(model.maximum_unit));
        request.videoMinBytes = modernexport::ToBytes(model.video.minimum_value, static_cast<unsigned>(model.video.minimum_unit));
        request.videoMaxBytes = modernexport::ToBytes(model.video.maximum_value, static_cast<unsigned>(model.video.maximum_unit));
        request.autoRepair = model.auto_repair; request.repairExisting = model.repair_existing;
        if (request.repairExisting) request.autoRepair = false;
        batchInteractive = configuration.bInteractive; stop.store(false); deliveryError.store(ERROR_SUCCESS);
        configuration.bInteractive = false;
        frame.ClearLog();
        Append(L"Batch processing started...\n");
        frame.SetBatchRunning(true);
        try {
            worker = std::thread([this, request = std::move(request), settings = configuration] {
                try { batchResult = app::RunBatch(request, settings, signatures, &stop, {this, Progress}); }
                catch (const std::exception& error) {
                    batchResult = {}; batchResult.completion = app::BatchCompletion::failed;
                    const std::string text(error.what()); batchResult.error.assign(text.begin(), text.end());
                } catch (...) { batchResult = {}; batchResult.completion = app::BatchCompletion::failed; batchResult.error = L"Unexpected error during batch processing"; }
                if (!PostMessageW(frame.Window(), batchFinishedMessage, 0, 0)) deliveryError.store(GetLastError());
            });
        } catch (...) {
            frame.SetBatchRunning(false);
            configuration.bInteractive = batchInteractive;
            Message(L"Unable to start the background batch worker.");
        }
    }
    void BatchProgress(const app::BatchProgress& value) {
        const bool stage = !value.activeStage.empty();
        frame.SetStatus(FrameStatusPart::general, Format(L"Batch %u/%u: %s [%s]", value.current, value.total,
            stage || !value.finishedFile ? L"processing" : L"finished", stage ? value.activeStage : value.filename));
        if (value.diagnostic) Append(value.filename + L"\n");
        frame.SetTitle(stop.load() ? L"JPEGsnoop - Stopping Batch Processing..." :
            Format(L"JPEGsnoop - Batch %u/%u (%.1f%%)", value.current, value.total,
                   value.total ? 100.0 * value.current / value.total : 100.0));
        if (value.finishedFile) Append(Format(L"Batch processed file %u of %u (%.2f %%): [%s]\n",
            value.current, value.total, value.total ? 100.0 * value.current / value.total : 100.0, value.filename));
    }
    void BatchFinished() {
        if (worker.joinable()) worker.join();
        frame.SetBatchRunning(false);
        const bool stopped = batchResult.completion == app::BatchCompletion::stopped;
        const bool okay = batchResult.Succeeded();
        frame.SetStatus(FrameStatusPart::general, stopped ? L"Batch processing stopped by user" :
                        okay ? L"Batch processing complete" : L"Batch processing failed");
        configuration.bInteractive = batchInteractive;
        if (okay) Append(L"Batch processing complete\n", RGB(1, 180, 1));
        else if (stopped) Append(L"Batch processing stopped: " + batchResult.error + L"\n", RGB(160, 95, 10));
        else Append(L"Batch processing failed: " + batchResult.error + L"\n", RGB(220, 20, 20));
        if (deliveryError.load()) Append(L"A batch progress notification could not be delivered.\n", RGB(220, 20, 20));
        if (!stopped && batchInteractive && !IsIconic(frame.Window()))
            Message(okay ? L"Batch Processing Complete!" : L"Batch processing failed. Check the log.");
    }
    static LRESULT CALLBACK Notifications(HWND window, UINT message, WPARAM first, LPARAM second,
                                          UINT_PTR subclass, DWORD_PTR opaque) noexcept {
        auto* self = reinterpret_cast<State*>(opaque);
        try {
            if (message == batchProgressMessage) {
                const std::unique_ptr<app::BatchProgress> notice(reinterpret_cast<app::BatchProgress*>(second));
                if (notice) self->BatchProgress(*notice);
                return 0;
            }
            if (message == batchFinishedMessage) { self->BatchFinished(); return 0; }
            if (message == WM_NCDESTROY) {
                MSG pending{};
                while (PeekMessageW(&pending, window, batchProgressMessage, batchProgressMessage, PM_REMOVE))
                    delete reinterpret_cast<app::BatchProgress*>(pending.lParam);
                RemoveWindowSubclass(window, Notifications, subclass);
            }
        } catch (...) { self->Error(L"JPEGsnoop could not complete the operation."); }
        return DefSubclassProc(window, message, first, second);
    }
    ImageViewHost ImageHost() {
        ImageViewHost host;
        host.preview = [this] { return document->Preview(); };
        host.inspect = [this](forensic::Point pixel, ImageReadout& output) {
            auto& scan = document->Image();
            const auto mcu = scan.PixelToMcu(pixel), block = scan.PixelToBlk(pixel);
            output.mcuX = static_cast<unsigned>(mcu.x); output.mcuY = static_cast<unsigned>(mcu.y);
            scan.LookupFilePosMcu(output.mcuX, output.mcuY, output.byte, output.bit);
            scan.LookupBlkYCC(static_cast<unsigned>(block.x), static_cast<unsigned>(block.y), output.y, output.cb, output.cr);
            return true;
        };
        host.markPixel = [this](forensic::Point pixel) {
            const auto block = document->Image().PixelToBlk(pixel);
            document->Image().SetMarkerBlk(static_cast<unsigned>(block.x), static_cast<unsigned>(block.y));
            FlushLog(false);
        };
        host.status = [this](ImageStatusPart part, std::wstring_view text) {
            frame.SetStatus(static_cast<FrameStatusPart>(part), text);
            switch (part) {
            case ImageStatusPart::mcu: document->Image().SetStatusMcuText(std::wstring(text)); break;
            case ImageStatusPart::file_position: document->Image().SetStatusFilePosText(std::wstring(text)); break;
            case ImageStatusPart::ycc: document->Image().SetStatusYccText(std::wstring(text)); break;
            default: break;
            }
        };
        host.activate = [this] { frame.ActivateImage(); };
        host.failure = [this](DWORD error) { Error(Format(L"Unable to update image preview (error %lu).", error)); };
        return host;
    }
    int Run(int show, std::span<const std::wstring_view> arguments) {
        const HRESULT initialized = OleInitialize(nullptr);
        if (FAILED(initialized)) { Error(L"OLE initialization failed. Make sure that the OLE libraries are the correct version."); return 1; }
        ole = true;
        LoadRecent();
        configuration.RegistryLoad();
        const bool firstRun = !configuration.bEulaAccepted;
        if (firstRun) {
            jpeg_ui::TermsModel terms;
            const auto result = jpeg_ui::show_terms(Context(), terms);
            configuration.bEulaAccepted = result.accepted() && terms.agreed;
            if (result.accepted()) configuration.bUpdateAuto = false;
            configuration.Dirty(); configuration.RegistryStore();
            if (!configuration.bEulaAccepted) { StoreRecent(); return IDCANCEL; }
        }
        app::NormalizeStartupConfiguration(configuration); configuration.RegistryStore();
        signatureStore.SetDirectory(configuration.strDbDir);
        signatureStore.Load(signatures, firstRun, [this](std::wstring_view notice) { Message(notice); });
        const auto parsed = app::ParseCommandLine(arguments, configuration);
        for (const auto& text : parsed.diagnostics) Message(text);
        forensic::DecodeHost decode;
        decode.status = [this](unsigned pane, std::wstring_view text) {
            if (frame.Window() && pane < 4) frame.SetStatus(static_cast<FrameStatusPart>(pane), text);
        };
        decode.diagnostic = [this](std::wstring_view text, unsigned flags) { return Message(text, flags); };
        decode.submit = [this](const forensic::SignatureSubmission& entry) { return Submit(entry); };
        if (!configuration.bGuiMode) {
            const auto result = app::RunCommandLine(configuration, signatures, decode,
                [this](std::wstring_view text) { Message(text); });
            configuration.RegistryStore();
            StoreRecent();
            return result.okay ? 0 : 1;
        }
        document = std::make_unique<app::Document>(configuration, signatures, std::move(decode));
        MainFrameHost host;
        host.createImage = [this](HWND parent, HINSTANCE module, int id, RECT bounds) {
            return image.Create(parent, module, id, bounds, ImageHost()) ? image.Window() : nullptr;
        };
        host.command = [this](UINT id) {
            try { Command(id); }
            catch (const std::bad_alloc&) { Error(L"Not enough memory to complete this operation."); }
            catch (...) { Error(L"JPEGsnoop could not complete the operation."); }
        };
        host.commandState = [this](UINT id) { return Query(id); };
        host.openPath = [this](std::wstring_view path) { Open(path); };
        host.openRecent = [this](std::size_t index) {
            try { OpenRecent(index); }
            catch (const std::bad_alloc&) { Error(L"Not enough memory to complete this operation."); }
            catch (...) { Error(L"JPEGsnoop could not complete the operation."); }
        };
        host.droppedPath = [this](std::wstring_view path) {
            try { Open(path, true); }
            catch (const std::bad_alloc&) { Error(L"Not enough memory to complete this operation."); }
            catch (...) { Error(L"JPEGsnoop could not complete the operation."); }
        };
        host.closeRequested = [this] {
            try {
                if (!SaveModified()) return false;
                configuration.RegistryStore(); StoreRecent(); return true;
            } catch (...) { Error(L"JPEGsnoop could not complete the operation."); return false; }
        };
        host.failure = [this](DWORD error) { Error(Format(L"Unable to update the JPEGsnoop window (error %lu).", error)); };
        MainFrameOptions options; options.instance = instance; options.resources = instance;
        if (!frame.Create(std::move(options), std::move(host))) return 1;
        if (!SetWindowSubclass(frame.Window(), Notifications, 1, reinterpret_cast<DWORD_PTR>(this))) return 1;
        frame.SetRecentFiles(recent); frame.Show(show);
        if (parsed.shellAction == app::CommandLineShellAction::openFile && !parsed.guiOpenPath.empty())
            Open(parsed.guiOpenPath);
        return frame.Run();
    }
};

Application::Application(HINSTANCE instance) : state_(std::make_unique<State>(instance)) {}
Application::~Application() = default;
int Application::Run(int show, std::span<const std::wstring_view> arguments) { return state_->Run(show, arguments); }
} // namespace jpegsnoop::ui
