// Observe actual frozen MFC ViewImg/ImgDecode or the native image adapter.
// The reference sources, drawing methods and CScrollView are not replaced.
#include <windows.h>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

#ifdef P42_NATIVE
#include "../source/native_forensic/AnalysisSession.h"
#include "../source/native_forensic/SignatureDatabase.h"
#include "../source/native_ui/NativeImageView.h"
#else
#include "JPEGsnoopDoc.h"
#include "JPEGsnoopViewImg.h"
#include "JPEGsnoopCore.h"
#endif

namespace p42 {
void Require(bool result, const char* description) {
    if (!result) throw std::runtime_error(description);
}

struct Bytes {
    std::vector<std::uint8_t> value;
    void U16(std::uint32_t n) { value.push_back(static_cast<std::uint8_t>(n)); value.push_back(static_cast<std::uint8_t>(n >> 8)); }
    void U32(std::uint32_t n) { U16(n); U16(n >> 16); }
    void I32(std::int32_t n) { U32(static_cast<std::uint32_t>(n)); }
    void Raw(const void* data, std::size_t size) {
        Require(size <= UINT32_MAX, "P42 record budget");
        U32(static_cast<std::uint32_t>(size));
        if (size) {
            const auto* first = static_cast<const std::uint8_t*>(data);
            value.insert(value.end(), first, first + size);
        }
    }
    void Text(std::wstring_view text) { Raw(text.data(), text.size() * sizeof(wchar_t)); }
    void Name(std::string_view name) { Raw(name.data(), name.size()); }
    void Save(const std::filesystem::path& path) const {
        FILE* raw = nullptr;
        Require(!_wfopen_s(&raw, path.c_str(), L"wbx") && raw, "exclusive P42 record create");
        const auto count = std::fwrite(value.data(), 1, value.size(), raw);
        const auto closed = std::fclose(raw);
        Require(count == value.size() && !closed, "P42 record write");
    }
};

class Surface final {
public:
    Surface(int width, int height) : width_(width), height_(height) {
        Require(width > 0 && height > 0 && width <= 2048 && height <= 2048, "P42 surface dimensions");
        dc_ = ::CreateCompatibleDC(nullptr);
        Require(dc_ != nullptr, "P42 memory DC");
        BITMAPINFO information{};
        information.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        information.bmiHeader.biWidth = width;
        information.bmiHeader.biHeight = -height;
        information.bmiHeader.biPlanes = 1;
        information.bmiHeader.biBitCount = 32;
        void* pixels = nullptr;
        bitmap_ = ::CreateDIBSection(dc_, &information, DIB_RGB_COLORS, &pixels, nullptr, 0);
        pixels_ = static_cast<std::uint8_t*>(pixels);
        if (!bitmap_ || !pixels_) { ::DeleteDC(dc_); dc_ = nullptr; throw std::runtime_error("P42 DIB section"); }
        original_ = ::SelectObject(dc_, bitmap_);
        if (!original_ || original_ == HGDI_ERROR) {
            ::DeleteObject(bitmap_); bitmap_ = nullptr;
            ::DeleteDC(dc_); dc_ = nullptr;
            throw std::runtime_error("P42 bitmap selection");
        }
        Reset();
    }
    ~Surface() {
        if (dc_ && original_ && original_ != HGDI_ERROR) ::SelectObject(dc_, original_);
        if (bitmap_) ::DeleteObject(bitmap_);
        if (dc_) ::DeleteDC(dc_);
    }
    Surface(const Surface&) = delete;
    Surface& operator=(const Surface&) = delete;
    HDC Dc() const noexcept { return dc_; }
    void Reset() {
        Require(::SetMapMode(dc_, MM_TEXT) != 0, "P42 MM_TEXT");
        Require(::SetViewportOrgEx(dc_, 0, 0, nullptr) != FALSE, "P42 viewport reset");
        Require(::SelectClipRgn(dc_, nullptr) != ERROR, "P42 clip reset");
        Require(::PatBlt(dc_, 0, 0, width_, height_, WHITENESS) != FALSE, "P42 background fill");
    }
    std::vector<std::uint8_t> Rgb() const {
        Require(::GdiFlush() != FALSE, "P42 GDI flush");
        const auto count = static_cast<std::size_t>(width_) * static_cast<std::size_t>(height_);
        std::vector<std::uint8_t> rgb(count * 3);
        for (std::size_t i = 0; i < count; ++i) {
            rgb[i * 3] = pixels_[i * 4 + 2];
            rgb[i * 3 + 1] = pixels_[i * 4 + 1];
            rgb[i * 3 + 2] = pixels_[i * 4];
        }
        return rgb;
    }
private:
    int width_, height_;
    HDC dc_ = nullptr;
    HBITMAP bitmap_ = nullptr;
    HGDIOBJ original_ = nullptr;
    std::uint8_t* pixels_ = nullptr;
};

class Font final {
public:
    Font() {
        const auto dc = ::GetDC(nullptr);
        Require(dc != nullptr, "P42 desktop font DC");
        LOGFONTW definition{};
        definition.lfHeight = ::MulDiv(120, ::GetDeviceCaps(dc, LOGPIXELSY), 720);
        definition.lfPitchAndFamily = FIXED_PITCH;
        ::ReleaseDC(nullptr, dc);
        const wchar_t name[] = L"Arial";
        for (std::size_t i = 0; i < sizeof(name) / sizeof(name[0]); ++i) definition.lfFaceName[i] = name[i];
        value_ = ::CreateFontIndirectW(&definition);
        Require(value_ != nullptr, "P42 real Arial font");
    }
    ~Font() { if (value_) ::DeleteObject(value_); }
    HFONT Get() const noexcept { return value_; }
private:
    HFONT value_ = nullptr;
};

struct Metrics { int totalX = 0, totalY = 0, pageX = 0, pageY = 0, lineX = 0, lineY = 0; };

class Model final {
public:
    explicit Model(unsigned kind) {
#ifdef P42_NATIVE
        options_.bInteractive = false;
        options_.bDecodeScanImg = kind != 7;
        options_.bDecodeScanImgAc = kind != 2;
        options_.bHistoEn = kind == 3 || kind == 4;
        options_.bDumpHistoY = false;
        options_.bSigSearch = true;
        options_.bStatClipEn = false;
        options_.bDecodeColorConvert = true;
        host_.diagnostic = [](std::wstring_view, unsigned) -> int {
            throw std::runtime_error("unexpected P42 parser diagnostic");
        };
        host_.status = [this](unsigned pane, std::wstring_view text) {
            if (!pane) general_.assign(text);
        };
        session_ = std::make_unique<jpegsnoop::forensic::AnalysisSession>(options_, database_, host_);
#else
        auto& options = *theApp.m_pAppConfig;
        options.bGuiMode = false;
        options.bInteractive = false;
        options.bDecodeScanImg = kind != 7;
        options.bDecodeScanImgAc = kind != 2;
        options.bHistoEn = kind == 3 || kind == 4;
        options.bDumpHistoY = false;
        options.bSigSearch = true;
        options.bStatClipEn = false;
        options.bDecodeColorConvert = true;
        options.nPosStart = 0;
        doc_ = static_cast<CJPEGsnoopDoc*>(RUNTIME_CLASS(CJPEGsnoopDoc)->CreateObject());
        Require(doc_ && doc_->m_pCore, "real original image document");
        // No rich-edit sink is part of this leaf test. The actual original
        // DocLog routes direct marker messages into its real local buffer.
        glb_pDocLog->SetDoc(nullptr);
#endif
    }
    void Analyze(const wchar_t* input) {
        if (std::wstring_view(input) == L"-") return;
#ifdef P42_NATIVE
        Require(session_->Analyze(input), "native P42 analysis owner");
#else
        Require(doc_->m_pCore->AnalyzeFile(input) != FALSE, "original P42 analysis owner");
#endif
    }
    void Zoom(unsigned mode) {
#ifdef P42_NATIVE
        session_->Image().SetPreviewZoom(false, false, true, mode);
#else
        doc_->m_pCore->I_SetPreviewZoom(false, false, true, mode);
#endif
    }
    void Channel(unsigned mode) {
#ifdef P42_NATIVE
        session_->Image().SetPreviewMode(mode);
#else
        doc_->m_pCore->I_SetPreviewMode(mode);
#endif
    }
    void Grid(bool enabled) {
#ifdef P42_NATIVE
        if (session_->Image().GetPreviewOverlayMcuGrid() != enabled) session_->Image().SetPreviewOverlayMcuGridToggle();
#else
        if (doc_->m_pCore->I_GetPreviewOverlayMcuGrid() != enabled) doc_->m_pCore->I_SetPreviewOverlayMcuGridToggle();
#endif
    }
    void Draw(HDC dc, HFONT font, int width, int height, POINT scroll,
              SIZE& page, POINT& origin, SIZE& imageSize) {
#ifdef P42_NATIVE
        (void)width; (void)height; (void)scroll;
        jpegsnoop::ui::PreviewLayout layout;
        const auto result = jpegsnoop::ui::RenderPreview(dc, font, session_->Image().GetPreviewSnapshot(), layout);
        Require(result.ok(), "native RenderPreview");
        page = {layout.page.cx, layout.page.cy};
        origin = {layout.image.left, layout.image.top};
        imageSize = {layout.image.Width(), layout.image.Height()};
#else
        CSize total;
        doc_->m_pCore->I_ViewOnDraw(CDC::FromHandle(dc), CRect(0, 0, width, height), CPoint(scroll), CFont::FromHandle(font), total);
        page = {total.cx, total.cy};
        unsigned x = 0, y = 0, w = 0, h = 0;
        doc_->m_pCore->I_GetPreviewPos(x, y);
        doc_->m_pCore->I_GetPreviewSize(w, h);
        origin = {static_cast<LONG>(x), static_cast<LONG>(y)};
        imageSize = {static_cast<LONG>(w), static_cast<LONG>(h)};
#endif
    }
    void BasicRecord(Bytes& record) {
#ifdef P42_NATIVE
        auto& image = session_->Image();
        record.U32(image.IsPreviewReady()); record.U32(image.GetPreviewMode());
        record.U32(image.GetPreviewZoomMode()); record.U32(image.GetPreviewOverlayMcuGrid());
#else
        auto& image = *doc_->m_pCore;
        record.U32(image.I_IsPreviewReady()); record.U32(image.I_GetPreviewMode());
        record.U32(image.I_GetPreviewZoomMode()); record.U32(image.I_GetPreviewOverlayMcuGrid());
#endif
    }
    void SetGeneral(std::wstring_view text) {
#ifdef P42_NATIVE
        general_.assign(text);
#else
        doc_->m_pCore->I_SetStatusText(CString(text.data(), static_cast<int>(text.size())));
#endif
    }
    void ClearLog() {
#ifdef P42_NATIVE
        session_->Log().Clear();
#else
        glb_pDocLog->Clear();
#endif
    }
    void StateRecord(Bytes& record) {
        BasicRecord(record);
#ifdef P42_NATIVE
        auto& image = session_->Image();
        record.Text(general_);
        record.Text(image.GetStatusMcuText()); record.Text(image.GetStatusFilePosText()); record.Text(image.GetStatusYccText());
        record.U32(image.GetMarkerCount());
        for (unsigned i = 0; i < image.GetMarkerCount(); ++i) {
            const auto point = image.GetMarkerBlk(i); record.I32(point.x); record.I32(point.y);
        }
        auto& log = session_->Log();
        record.U32(static_cast<std::uint32_t>(log.Count()));
        for (std::size_t i = 0; i < log.Count(); ++i) {
            const auto* line = log.Get(i); record.U32(line->color); record.Text(line->text);
        }
#else
        auto& image = *doc_->m_pCore;
        auto text = [](const CString& value) { return std::wstring_view(value.GetString(), static_cast<std::size_t>(value.GetLength())); };
        record.Text(text(status_->GetPaneText(0)));
        record.Text(text(image.I_GetStatusMcuText())); record.Text(text(image.I_GetStatusFilePosText())); record.Text(text(image.I_GetStatusYccText()));
        record.U32(image.I_GetMarkerCount());
        for (unsigned i = 0; i < image.I_GetMarkerCount(); ++i) {
            const auto point = image.I_GetMarkerBlk(i); record.I32(point.x); record.I32(point.y);
        }
        record.U32(glb_pDocLog->GetNumLinesLocal());
        for (unsigned i = 0; i < glb_pDocLog->GetNumLinesLocal(); ++i) {
            CString value; COLORREF color = 0;
            Require(glb_pDocLog->GetLineLogLocal(i, value, color), "original marker log line");
            record.U32(color); record.Text(text(value));
        }
#endif
    }
#ifdef P42_NATIVE
    jpegsnoop::ui::ImageViewHost ViewHost() {
        jpegsnoop::ui::ImageViewHost host;
        host.preview = [this] { return session_->Image().GetPreviewSnapshot(); };
        host.inspect = [this](jpegsnoop::forensic::Point pixel, jpegsnoop::ui::ImageReadout& out) {
            auto& image = session_->Image();
            const auto mcu = image.PixelToMcu(pixel);
            const auto block = image.PixelToBlk(pixel);
            out.mcuX = static_cast<std::uint32_t>(mcu.x); out.mcuY = static_cast<std::uint32_t>(mcu.y);
            image.LookupFilePosMcu(out.mcuX, out.mcuY, out.byte, out.bit);
            image.LookupBlkYCC(static_cast<unsigned>(block.x), static_cast<unsigned>(block.y), out.y, out.cb, out.cr);
            return true;
        };
        host.markPixel = [this](jpegsnoop::forensic::Point pixel) {
            auto& image = session_->Image();
            const auto block = image.PixelToBlk(pixel);
            image.SetMarkerBlk(static_cast<unsigned>(block.x), static_cast<unsigned>(block.y));
        };
        host.status = [this](jpegsnoop::ui::ImageStatusPart part, std::wstring_view text) {
            auto& image = session_->Image();
            switch (part) {
            case jpegsnoop::ui::ImageStatusPart::general: general_.assign(text); break;
            case jpegsnoop::ui::ImageStatusPart::mcu: image.SetStatusMcuText(std::wstring(text)); break;
            case jpegsnoop::ui::ImageStatusPart::file_position: image.SetStatusFilePosText(std::wstring(text)); break;
            case jpegsnoop::ui::ImageStatusPart::ycc: image.SetStatusYccText(std::wstring(text)); break;
            }
        };
        host.failure = [this](DWORD error) { viewError_ = error; };
        return host;
    }
    DWORD ViewError() const noexcept { return viewError_; }
#else
    CJPEGsnoopDoc* Document() const noexcept { return doc_; }
    void AttachStatus(CStatusBar* status) {
        status_ = status;
        doc_->m_pCore->I_SetStatusBar(status);
    }
#endif
private:
#ifdef P42_NATIVE
    jpegsnoop::forensic::DecodeOptions options_;
    jpegsnoop::forensic::SignatureDatabase database_;
    jpegsnoop::forensic::DecodeHost host_;
    std::unique_ptr<jpegsnoop::forensic::AnalysisSession> session_;
    std::wstring general_;
    DWORD viewError_ = ERROR_SUCCESS;
#else
    // The frozen WindowBuf has a known new[]/scalar-delete destructor. As in
    // the qualified forensic oracle, retain the reference owner until exit.
    CJPEGsnoopDoc* doc_ = nullptr;
    CStatusBar* status_ = nullptr;
#endif
};

void Pump() {
    MSG message{};
    unsigned count = 0;
    while (::PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
        Require(message.message != WM_QUIT && ++count < 10000, "P42 bounded message dispatch");
        ::TranslateMessage(&message);
        ::DispatchMessageW(&message);
    }
}

class View final {
public:
    explicit View(Model& model) : model_(model) {
        RECT work{};
        Require(::SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0) != FALSE,
                "P42 interactive work area");
        // Keep the entire 700x500 tested leaf above the taskbar even on the
        // ARM64 runner's smaller desktop. The cursor belongs outside the
        // leaf during addressed-message tests: queued hardware mouse moves
        // must not replace the exact point supplied by each test action.
        Require(work.right - work.left >= 720 && work.bottom - work.top >= 540,
                "P42 desktop contains the complete tested leaf");
        Require(::SetCursorPos(work.right - 1, work.bottom - 1) != FALSE,
                "P42 park cursor outside the observed leaf");
#ifdef P42_NATIVE
        WNDCLASSW type{};
        type.lpfnWndProc = ::DefWindowProcW;
        type.hInstance = ::GetModuleHandleW(nullptr);
        type.lpszClassName = L"P42.NativeTestOwner";
        type.hbrBackground = ::GetSysColorBrush(COLOR_WINDOW);
        Require(::RegisterClassW(&type) != 0 || ::GetLastError() == ERROR_CLASS_ALREADY_EXISTS, "P42 owner class");
        parent_ = ::CreateWindowExW(0, type.lpszClassName, L"P42 image view oracle", WS_OVERLAPPEDWINDOW,
            work.left, work.top, 840, 700, nullptr, nullptr, type.hInstance, nullptr);
        Require(parent_ != nullptr, "P42 native parent");
        Require(native_.Create(parent_, type.hInstance, 0xe900, {0, 0, 700, 500}, model.ViewHost()), "P42 native child");
        window_ = native_.Window();
#else
        frame_ = new CFrameWnd;
        Require(frame_->Create(nullptr, L"P42 image view oracle", WS_OVERLAPPEDWINDOW,
                               CRect(work.left, work.top, work.left + 840, work.top + 700)) != FALSE,
                "P42 actual MFC owner");
        parent_ = frame_->GetSafeHwnd();
        theApp.m_pMainWnd = frame_;
        CCreateContext context{};
        context.m_pCurrentDoc = model.Document();
        context.m_pCurrentFrame = frame_;
        context.m_pNewViewClass = RUNTIME_CLASS(CJPEGsnoopViewImg);
        legacy_ = static_cast<CJPEGsnoopViewImg*>(context.m_pNewViewClass->CreateObject());
        Require(legacy_ != nullptr, "P42 original dynamic view");
        Require(legacy_->Create(nullptr, nullptr, WS_CHILD | WS_VISIBLE | WS_HSCROLL | WS_VSCROLL,
            CRect(0, 0, 700, 500), frame_, AFX_IDW_PANE_FIRST, &context) != FALSE, "P42 original image child");
        window_ = legacy_->GetSafeHwnd();
        frame_->SetActiveView(legacy_);
        frame_->InitialUpdateFrame(model.Document(), FALSE);
        status_ = new CStatusBar;
        Require(status_->Create(frame_) != FALSE, "P42 actual status bar");
        const UINT indicators[] = {ID_SEPARATOR};
        Require(status_->SetIndicators(indicators, 1) != FALSE, "P42 status pane");
        model.AttachStatus(status_);
#endif
        ::ShowWindow(parent_, SW_SHOWNORMAL);
        Require(::SetWindowPos(parent_, HWND_TOPMOST, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW) != FALSE, "P42 visible owned test frame");
        Require(::SetWindowPos(window_, nullptr, 0, 0, 700, 500, SWP_NOZORDER | SWP_NOACTIVATE) != FALSE,
                "P42 common leaf rectangle");
        ::SetFocus(window_);
        Draw();
        // Process the frame's initial status/activation messages before
        // seeding the common leaf input state. The full frame is qualified
        // separately; the frozen image view and its message handlers are
        // never substituted here.
        Send(WM_MOUSEMOVE, 0, MAKELPARAM(-1, -1));
        model_.ClearLog();
        model_.SetGeneral(L"general retained");
    }
    ~View() {
#ifdef P42_NATIVE
        native_.Close();
        if (parent_) ::DestroyWindow(parent_);
#endif
    }
    HWND Window() const noexcept { return window_; }
    void Draw() {
        Require(::RedrawWindow(window_, nullptr, nullptr,
            RDW_ERASE | RDW_INVALIDATE | RDW_UPDATENOW | RDW_ALLCHILDREN) != FALSE, "P42 redraw view");
        Pump();
#ifdef P42_NATIVE
        Require(model_.ViewError() == ERROR_SUCCESS && native_.LastError() == ERROR_SUCCESS, "P42 view callback failure");
#endif
    }
    void Resize(int width, int height) {
        Require(::SetWindowPos(window_, nullptr, 0, 0, width, height, SWP_NOZORDER | SWP_NOACTIVATE) != FALSE,
                "P42 child resize");
        Draw();
    }
    void Scroll(int x, int y) {
#ifdef P42_NATIVE
        Require(native_.ScrollTo({x, y}), "P42 native scroll request");
#else
        legacy_->ScrollToPosition(CPoint(x, y));
#endif
        Draw();
    }
    LRESULT Send(UINT message, WPARAM wparam = 0, LPARAM lparam = 0) {
        const auto result = ::SendMessageW(window_, message, wparam, lparam);
        Draw();
        return result;
    }
    void DragHorizontalThumb(const std::filesystem::path& folder) {
        ActivateFrame();
        SCROLLBARINFO bar{}; bar.cbSize = sizeof(bar);
        Require(::GetScrollBarInfo(window_, OBJID_HSCROLL, &bar) != FALSE, "P42 real horizontal scrollbar");
        const int width = bar.rcScrollBar.right - bar.rcScrollBar.left;
        Require(bar.xyThumbTop >= 0 && bar.xyThumbBottom > bar.xyThumbTop &&
                bar.xyThumbBottom <= width && width > 100, "P42 native scrollbar thumb geometry");
        POINT begin{bar.rcScrollBar.left + (bar.xyThumbTop + bar.xyThumbBottom) / 2,
                    (bar.rcScrollBar.top + bar.rcScrollBar.bottom) / 2};
        POINT end{bar.rcScrollBar.right - bar.dxyLineButton - (bar.xyThumbBottom - bar.xyThumbTop) / 2 - 2, begin.y};
        const auto foreground = ::GetForegroundWindow();
        const auto beginWindow = ::WindowFromPoint(begin);
        const auto endWindow = ::WindowFromPoint(end);
        if (foreground != parent_ || beginWindow != window_ || endWindow != window_) {
            RECT child{};
            ::GetWindowRect(window_, &child);
            char diagnostic[512]{};
            std::snprintf(diagnostic, sizeof(diagnostic),
                "P42 input belongs to own visible scrollbar: foreground=%u begin=%u end=%u "
                "child=(%ld,%ld,%ld,%ld) bar=(%ld,%ld,%ld,%ld) "
                "begin=(%ld,%ld) end=(%ld,%ld) desktop=(%d,%d,%d,%d)",
                static_cast<unsigned>(foreground == parent_), static_cast<unsigned>(beginWindow == window_),
                static_cast<unsigned>(endWindow == window_),
                child.left, child.top, child.right, child.bottom,
                bar.rcScrollBar.left, bar.rcScrollBar.top, bar.rcScrollBar.right, bar.rcScrollBar.bottom,
                begin.x, begin.y, end.x, end.y, ::GetSystemMetrics(SM_XVIRTUALSCREEN),
                ::GetSystemMetrics(SM_YVIRTUALSCREEN), ::GetSystemMetrics(SM_CXVIRTUALSCREEN),
                ::GetSystemMetrics(SM_CYVIRTUALSCREEN));
            throw std::runtime_error(diagnostic);
        }
        DWORD process = 0;
        const DWORD thread = ::GetWindowThreadProcessId(window_, &process);
        Require(thread == ::GetCurrentThreadId() && process == ::GetCurrentProcessId(), "P42 scrollbar process ownership");
        std::atomic<bool> done{false}, okay{false};
        std::atomic<int> fullTrack{0};
        const auto send = [](POINT point, DWORD flags) {
            INPUT input{}; input.type = INPUT_MOUSE;
            input.mi.dx = ::MulDiv(point.x - ::GetSystemMetrics(SM_XVIRTUALSCREEN), 65535,
                                  ::GetSystemMetrics(SM_CXVIRTUALSCREEN) - 1);
            input.mi.dy = ::MulDiv(point.y - ::GetSystemMetrics(SM_YVIRTUALSCREEN), 65535,
                                  ::GetSystemMetrics(SM_CYVIRTUALSCREEN) - 1);
            input.mi.dwFlags = flags | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK;
            return ::SendInput(1, &input, sizeof(input)) == 1;
        };
        // The UI thread must enter the actual system scrollbar tracking loop.
        // A helper only supplies owned-window input and reads its track value;
        // it never invokes a view method or mutates decoder state.
        std::jthread input([&] {
            bool success = send(begin, MOUSEEVENTF_MOVE) && send(begin, MOUSEEVENTF_LEFTDOWN);
            bool captured = false;
            for (unsigned attempt = 0; success && attempt < 200; ++attempt) {
                GUITHREADINFO info{}; info.cbSize = sizeof(info);
                success = ::GetGUIThreadInfo(thread, &info) != FALSE;
                if (success && info.hwndCapture == window_) { captured = true; break; }
                ::Sleep(5);
            }
            success = success && captured && send(end, MOUSEEVENTF_MOVE);
            for (unsigned attempt = 0; success && attempt < 200; ++attempt) {
                SCROLLINFO position{sizeof(SCROLLINFO), SIF_TRACKPOS, 0, 0, 0, 0, 0};
                success = ::GetScrollInfo(window_, SB_HORZ, &position) != FALSE;
                if (success && position.nTrackPos > 65535) { fullTrack = position.nTrackPos; break; }
                ::Sleep(5);
            }
            // Always release the button, including an observed timeout.
            const bool released = send(end, MOUSEEVENTF_LEFTUP);
            okay = success && fullTrack > 65535 && released;
            done = true;
        });
        while (!done.load()) { Pump(); ::Sleep(5); }
        input.join(); Pump();
        Require(okay && ::GetCapture() != window_, "P42 real >16-bit thumb tracking and release");
        Bytes trace;
        trace.Name("P42T0001"); trace.Name("wide-thumb");
        for (const auto value : std::array<LONG, 6>{width, bar.rcScrollBar.bottom - bar.rcScrollBar.top,
                begin.x - bar.rcScrollBar.left, begin.y - bar.rcScrollBar.top,
                end.x - bar.rcScrollBar.left, end.y - bar.rcScrollBar.top}) trace.I32(value);
        trace.I32(fullTrack.load()); trace.I32(::GetScrollPos(window_, SB_HORZ));
        trace.Save(folder / "wide-thumb.track");
    }
    Metrics Sizes() const {
#ifdef P42_NATIVE
        const auto& value = native_.ScrollMetrics();
        return {value.total.cx, value.total.cy, value.page.cx, value.page.cy, value.line.cx, value.line.cy};
#else
        int mode = 0;
        CSize total, page, line;
        legacy_->GetDeviceScrollSizes(mode, total, page, line);
        Require(mode == MM_TEXT, "original view map mode");
        return {total.cx, total.cy, page.cx, page.cy, line.cx, line.cy};
#endif
    }
    void Record(const std::filesystem::path& folder, std::string_view name, LRESULT result = 0) {
        Bytes record;
        record.Name("P42V0001"); record.Name(name); record.I32(static_cast<std::int32_t>(result));
        RECT client{}, window{};
        Require(::GetClientRect(window_, &client) && ::GetWindowRect(window_, &window), "P42 actual view geometry");
        record.I32(window.right - window.left); record.I32(window.bottom - window.top);
        record.I32(client.right); record.I32(client.bottom);
        const auto sizes = Sizes();
        for (const auto size : {sizes.totalX, sizes.totalY, sizes.pageX, sizes.pageY, sizes.lineX, sizes.lineY}) record.I32(size);
        record.U32(static_cast<std::uint32_t>(::GetWindowLongPtrW(window_, GWL_STYLE)) & (WS_HSCROLL | WS_VSCROLL));
        for (const int bar : {SB_HORZ, SB_VERT}) {
            SCROLLINFO info{sizeof(SCROLLINFO), SIF_ALL, 0, 0, 0, 0, 0};
            const auto available = ::GetScrollInfo(window_, bar, &info);
            record.U32(available != FALSE);
            for (const auto value : {info.nMin, info.nMax, static_cast<int>(info.nPage), info.nPos, info.nTrackPos}) record.I32(value);
        }
        record.U32(::GetFocus() == window_);
        model_.StateRecord(record);
        Surface surface(client.right, client.bottom);
        Require(::PrintWindow(window_, surface.Dc(), PW_CLIENTONLY) != FALSE, "P42 real client paint");
        const auto pixels = surface.Rgb();
        surface.Reset();
        Require(::PrintWindow(window_, surface.Dc(), PW_CLIENTONLY) != FALSE, "P42 repeat real client paint");
        Require(pixels == surface.Rgb(), "P42 stable complete client pixels");
        record.Raw(pixels.data(), pixels.size());
        record.Save(folder / (std::string(name) + ".view"));
    }
private:
    void ActivateFrame() {
        ::SetForegroundWindow(parent_);
        ::BringWindowToTop(parent_);
        Pump();
        if (::GetForegroundWindow() == parent_) return;

        // Windows can legitimately deny a background process's foreground
        // request. Use the same owned-caption activation as the full-product
        // baseline, without modifying global foreground-lock settings. Check
        // both ownership and HTCAPTION before sending any physical input.
        RECT frame{};
        Require(::GetWindowRect(parent_, &frame) != FALSE, "P42 activation frame rectangle");
        POINT original{};
        Require(::GetCursorPos(&original) != FALSE, "P42 activation cursor position");
        bool clicked = false;
        HWND lastHit = nullptr;
        POINT lastPoint{};
        LRESULT lastPart = HTNOWHERE;
        for (const int y : {12, 18, 24, 30, 36}) {
            for (const int divisor : {3, 2, 4}) {
                const POINT point{frame.left + (frame.right - frame.left) / divisor, frame.top + y};
                const auto hit = ::WindowFromPoint(point);
                const auto part = ::SendMessageW(parent_, WM_NCHITTEST, 0, MAKELPARAM(point.x, point.y));
                lastHit = hit; lastPoint = point; lastPart = part;
                if (!hit || ::GetAncestor(hit, GA_ROOT) != parent_ || part != HTCAPTION)
                    continue;
                Require(::SetCursorPos(point.x, point.y) != FALSE, "P42 activation cursor placement");
                const auto verified = ::WindowFromPoint(point);
                Require(verified && ::GetAncestor(verified, GA_ROOT) == parent_,
                        "P42 exposed owned caption before input");
                INPUT events[2]{};
                events[0].type = events[1].type = INPUT_MOUSE;
                events[0].mi.dwFlags = MOUSEEVENTF_LEFTDOWN;
                events[1].mi.dwFlags = MOUSEEVENTF_LEFTUP;
                if (::SendInput(2, events, sizeof(INPUT)) != 2) {
                    ::SendInput(1, &events[1], sizeof(INPUT));
                    throw std::runtime_error("P42 own caption activation input");
                }
                for (unsigned attempt = 0; attempt < 200 && ::GetForegroundWindow() != parent_; ++attempt) {
                    Pump(); ::Sleep(5);
                }
                Pump();
                Require(::SetCursorPos(original.x, original.y) != FALSE, "P42 restore parked cursor");
                Pump();
                clicked = true;
                break;
            }
            if (clicked) break;
        }
        if (!clicked || ::GetForegroundWindow() != parent_) {
            const auto objectName = [](HANDLE object) {
                wchar_t wide[256]{};
                DWORD needed = 0;
                if (!object || !::GetUserObjectInformationW(object, UOI_NAME, wide, sizeof(wide), &needed))
                    return std::string("unavailable:") + std::to_string(::GetLastError());
                char text[1024]{};
                ::WideCharToMultiByte(CP_UTF8, 0, wide, -1, text, sizeof(text), nullptr, nullptr);
                return std::string(text);
            };
            const auto station = ::GetProcessWindowStation();
            USEROBJECTFLAGS flags{};
            DWORD needed = 0, session = 0, foregroundProcess = 0, hitProcess = 0;
            ::GetUserObjectInformationW(station, UOI_FLAGS, &flags, sizeof(flags), &needed);
            ::ProcessIdToSessionId(::GetCurrentProcessId(), &session);
            const auto foreground = ::GetForegroundWindow();
            ::GetWindowThreadProcessId(foreground, &foregroundProcess);
            ::GetWindowThreadProcessId(lastHit, &hitProcess);
            const auto inputDesktop = ::OpenInputDesktop(0, FALSE, DESKTOP_READOBJECTS);
            const auto inputName = objectName(inputDesktop);
            if (inputDesktop) ::CloseDesktop(inputDesktop);
            const auto desktopName = objectName(::GetThreadDesktop(::GetCurrentThreadId()));
            const auto stationName = objectName(station);
            GUITHREADINFO gui{}; gui.cbSize = sizeof(gui);
            ::GetGUIThreadInfo(::GetCurrentThreadId(), &gui);
            char diagnostic[2048]{};
            std::snprintf(diagnostic, sizeof(diagnostic),
                "P42 verified own-frame foreground activation: clicked=%u foreground=%u foreground_pid=%lu "
                "hit_parent=%u hit_pid=%lu caption_part=%lld point=(%ld,%ld) frame=(%ld,%ld,%ld,%ld) "
                "session=%lu station=%s visible_station=%u desktop=%s input_desktop=%s "
                "gui_active_parent=%u gui_focus_leaf=%u gui_flags=%lu",
                static_cast<unsigned>(clicked), static_cast<unsigned>(foreground == parent_), foregroundProcess,
                static_cast<unsigned>(lastHit && ::GetAncestor(lastHit, GA_ROOT) == parent_), hitProcess,
                static_cast<long long>(lastPart), lastPoint.x, lastPoint.y,
                frame.left, frame.top, frame.right, frame.bottom, session, stationName.c_str(),
                static_cast<unsigned>((flags.dwFlags & WSF_VISIBLE) != 0), desktopName.c_str(), inputName.c_str(),
                static_cast<unsigned>(gui.hwndActive == parent_), static_cast<unsigned>(gui.hwndFocus == window_),
                gui.flags);
            throw std::runtime_error(diagnostic);
        }
    }
    Model& model_;
    HWND parent_ = nullptr;
    HWND window_ = nullptr;
#ifdef P42_NATIVE
    jpegsnoop::ui::NativeImageView native_;
#else
    CFrameWnd* frame_ = nullptr;
    CJPEGsnoopViewImg* legacy_ = nullptr;
    CStatusBar* status_ = nullptr;
#endif
};

void Render(Model& model, const std::filesystem::path& folder, std::string_view name,
            unsigned zoom, unsigned channel, bool grid, POINT scroll = {}, bool clipped = false) {
    model.Zoom(zoom); model.Channel(channel); model.Grid(grid);
    constexpr int width = 700, height = 600;
    Surface surface(width, height);
    Font font;
    const auto dc = surface.Dc();
    Require(::SetViewportOrgEx(dc, -scroll.x, -scroll.y, nullptr) != FALSE, "P42 draw viewport");
    if (clipped) Require(::IntersectClipRect(dc, 31, 47, 611, 493) != ERROR, "P42 explicit clip");
    Require(::SetStretchBltMode(dc, HALFTONE) != 0 && ::SetBkMode(dc, OPAQUE) != 0, "P42 initial DC modes");
    Require(::SetBkColor(dc, RGB(242, 231, 217)) != CLR_INVALID, "P42 opaque dotted background");
    Require(::MoveToEx(dc, 7, 11, nullptr) != FALSE, "P42 current point");
    const auto oldFont = ::GetCurrentObject(dc, OBJ_FONT);
    const auto oldPen = ::GetCurrentObject(dc, OBJ_PEN);
    SIZE page{}, image{}; POINT origin{};
    model.Draw(dc, font.Get(), width, height, scroll, page, origin, image);
    POINT viewport{}, current{};
    Require(::GetViewportOrgEx(dc, &viewport) && ::GetCurrentPositionEx(dc, &current), "P42 final DC points");
    Bytes record;
    record.Name("P42R0001"); record.Name(name);
    record.U32(zoom); record.U32(channel); record.U32(grid); record.U32(clipped);
    record.I32(scroll.x); record.I32(scroll.y); record.I32(width); record.I32(height);
    model.BasicRecord(record);
    for (const auto value : {page.cx, page.cy, origin.x, origin.y, image.cx, image.cy,
                            viewport.x, viewport.y, current.x, current.y}) record.I32(value);
    record.I32(::GetMapMode(dc)); record.I32(::GetStretchBltMode(dc)); record.I32(::GetBkMode(dc));
    record.U32(::GetBkColor(dc)); record.U32(::GetTextColor(dc));
    record.U32(::GetCurrentObject(dc, OBJ_FONT) == oldFont); record.U32(::GetCurrentObject(dc, OBJ_PEN) == oldPen);
    const auto pixels = surface.Rgb();
    record.Raw(pixels.data(), pixels.size());
    record.Save(folder / (std::string(name) + ".render"));
}

void ViewSteps(Model& model, const std::filesystem::path& folder, unsigned kind) {
    model.Zoom(9); model.Channel(1); model.Grid(true);
    View view(model);
    view.Record(folder, "window-initial");
    auto action = [&](std::string_view name, UINT message, WPARAM wparam = 0, LPARAM lparam = 0) {
        const auto result = view.Send(message, wparam, lparam); view.Record(folder, name, result);
    };
    action("hover-image", WM_MOUSEMOVE, 0, MAKELPARAM(75, 90));
    action("click-image", WM_LBUTTONUP, 0, MAKELPARAM(75, 90));
    action("hover-outside", WM_MOUSEMOVE, 0, MAKELPARAM(-1, -1));
    action("click-outside", WM_LBUTTONUP, 0, MAKELPARAM(-1, -1));
    if (kind == 8) {
        view.Scroll(70000, 0); view.Record(folder, "wide-explicit-scroll");
        view.Scroll(0, 0); view.Record(folder, "wide-track-start");
        view.DragHorizontalThumb(folder); view.Draw(); view.Record(folder, "wide-track-end");
        return;
    }
    if (kind != 1) return;
    view.Scroll(93, 115); view.Record(folder, "explicit-scroll");
    action("hover-scrolled", WM_MOUSEMOVE, 0, MAKELPARAM(75, 90));
    action("click-scrolled", WM_LBUTTONUP, 0, MAKELPARAM(75, 90));
    action("vertical-line", WM_VSCROLL, SB_LINEDOWN);
    action("horizontal-page", WM_HSCROLL, SB_PAGERIGHT);
    action("vertical-thumb", WM_VSCROLL, MAKEWPARAM(SB_THUMBPOSITION, 171));
    action("horizontal-thumb-track", WM_HSCROLL, MAKEWPARAM(SB_THUMBTRACK, 67));
    action("vertical-bottom", WM_VSCROLL, SB_BOTTOM);
    action("vertical-top", WM_VSCROLL, SB_TOP);
    action("horizontal-left", WM_HSCROLL, SB_LEFT);
    view.Scroll(90, 210); view.Record(folder, "wheel-start");
    POINT screen{75, 90}; Require(::ClientToScreen(view.Window(), &screen) != FALSE, "P42 screen point");
    action("wheel-down", WM_MOUSEWHEEL, MAKEWPARAM(0, static_cast<WORD>(-WHEEL_DELTA)), MAKELPARAM(screen.x, screen.y));
    action("wheel-up", WM_MOUSEWHEEL, MAKEWPARAM(0, WHEEL_DELTA), MAKELPARAM(screen.x, screen.y));
    action("wheel-control", WM_MOUSEWHEEL, MAKEWPARAM(MK_CONTROL, static_cast<WORD>(-WHEEL_DELTA)), MAKELPARAM(screen.x, screen.y));
    action("wheel-shift", WM_MOUSEWHEEL, MAKEWPARAM(MK_SHIFT, WHEEL_DELTA), MAKELPARAM(screen.x, screen.y));
    action("key-page-down", WM_KEYDOWN, VK_NEXT);
    action("key-arrow-down", WM_KEYDOWN, VK_DOWN);
    action("key-home", WM_KEYDOWN, VK_HOME);
    view.Resize(920, 620); view.Record(folder, "resize-larger");
    view.Resize(500, 370); view.Record(folder, "resize-smaller");
    model.Zoom(4); view.Draw(); view.Record(folder, "zoom-down-scrollbars");
    view.Resize(700, 500); view.Record(folder, "resize-fit");
    model.Zoom(9); view.Draw(); view.Record(folder, "zoom-back");
}

int Run(const wchar_t* input, const wchar_t* output, unsigned kind) {
    Require(kind <= 8, "P42 fixture kind");
    const std::filesystem::path folder(output);
    Require(std::filesystem::is_directory(folder) && std::filesystem::is_empty(folder), "P42 owned empty output directory");
    Model model(kind);
    model.Analyze(input);
    if (kind == 1) {
        for (unsigned grid = 0; grid < 2; ++grid)
            for (unsigned zoom = 1; zoom <= 9; ++zoom)
                Render(model, folder, "zoom-" + std::to_string(zoom) + "-grid-" + std::to_string(grid), zoom, 1, grid != 0);
        for (unsigned channel = 1; channel <= 8; ++channel)
            Render(model, folder, "channel-" + std::to_string(channel), 5, channel, true);
        Render(model, folder, "scrolled", 9, 1, true, {43, 61});
        Render(model, folder, "clipped", 9, 1, true, {43, 61}, true);
    } else {
        Render(model, folder, "full", 4, 1, true);
        Render(model, folder, "small", 1, 1, true);
        if (kind == 3 || kind == 4) Render(model, folder, "histogram-y-channel", 4, 6, true);
    }
    ViewSteps(model, folder, kind);
    return 0;
}
} // namespace p42

int RunImageProbe(const wchar_t* input, const wchar_t* output, unsigned kind) {
    try { return p42::Run(input, output, kind); }
    catch (const std::exception& error) { std::fprintf(stderr, "FAIL %s\n", error.what()); return 181; }
#ifndef P42_NATIVE
    catch (CException* error) { error->Delete(); std::fprintf(stderr, "FAIL MFC exception\n"); return 182; }
#endif
    catch (...) { std::fprintf(stderr, "FAIL unknown P42 exception\n"); return 183; }
}
