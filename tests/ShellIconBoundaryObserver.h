// DIAGNOSTIC ONLY. Included and attached only in explicitly sealed build copies.
// Borrowed image-list bitmaps are never selected, changed, passed to GetDIBits
// or destroyed. Exported pixels are API-derived owned representations.
#pragma once
#include <windows.h>
#include <commctrl.h>
#include <float.h>
#include <xmmintrin.h>
#include <array>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#if !defined(_M_X64)
#error This bounded diagnostic is defined only for the fixed x64 cohort.
#endif

namespace shell_icon_boundary {
inline constexpr UINT request_message = WM_APP + 0x6d3;
inline constexpr UINT_PTR subclass_id = 0x53494244;
inline constexpr int max_children = 128;
inline constexpr int max_buttons = 64;
inline constexpr int max_images = 4096;
inline constexpr int max_icon_edge = 64;
inline constexpr ULONGLONG request_limit_ms = 1800;

struct Unavailable : std::runtime_error { using std::runtime_error::runtime_error; };
inline void require(bool value, const char* reason) { if (!value) throw Unavailable(reason); }
inline std::uint64_t number(HANDLE value) noexcept { return reinterpret_cast<std::uintptr_t>(value); }
inline std::uint64_t creation() {
    FILETIME c{}, e{}, k{}, u{};
    require(GetProcessTimes(GetCurrentProcess(), &c, &e, &k, &u) != FALSE, "process_creation_unavailable");
    return (static_cast<std::uint64_t>(c.dwHighDateTime) << 32) | c.dwLowDateTime;
}
inline std::string quoted(std::wstring_view text) {
    std::ostringstream out; out << '"';
    for (const auto ch : text) {
        if (ch >= 32 && ch <= 126 && ch != L'\\' && ch != L'"') out << static_cast<char>(ch);
        else {
            char encoded[7]{};
            std::snprintf(encoded, sizeof(encoded), "\\u%04x", static_cast<unsigned>(ch));
            out << encoded;
        }
    }
    out << '"'; return out.str();
}
inline std::wstring text(HWND window, bool klass = false) {
    std::array<wchar_t, 1024> buffer{};
    const int length = klass ? GetClassNameW(window, buffer.data(), static_cast<int>(buffer.size()))
                             : GetWindowTextW(window, buffer.data(), static_cast<int>(buffer.size()));
    require(length >= 0 && length < static_cast<int>(buffer.size()) - 1, "window_text_limit");
    return {buffer.data(), static_cast<std::size_t>(length)};
}
inline std::string rectangle(const RECT& r) {
    return '[' + std::to_string(r.left) + ',' + std::to_string(r.top) + ',' +
        std::to_string(r.right) + ',' + std::to_string(r.bottom) + ']';
}
inline void write(const std::filesystem::path& path, const void* data, std::size_t bytes) {
    require(bytes <= 65536, "observer_file_limit");
    const HANDLE file = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW,
                                    FILE_ATTRIBUTE_NORMAL, nullptr);
    require(file != INVALID_HANDLE_VALUE, "exclusive_observer_file");
    DWORD done = 0;
    const bool okay = WriteFile(file, data, static_cast<DWORD>(bytes), &done, nullptr) != FALSE && done == bytes;
    const bool closed = CloseHandle(file) != FALSE;
    require(okay && closed, "observer_file_write");
}
inline void write_text(const std::filesystem::path& path, const std::string& value) {
    write(path, value.data(), value.size());
}
struct Fpu {
    unsigned control = 0;
    int result = 0;
    unsigned mxcsr = 0;
    static Fpu read() noexcept {
        Fpu value; value.result = _controlfp_s(&value.control, 0, 0);
        value.mxcsr = _mm_getcsr(); return value;
    }
    std::string json() const {
        return "{\"controlfp_s_return\":" + std::to_string(result) + ",\"control_word\":" +
            std::to_string(control) + ",\"mxcsr\":" + std::to_string(mxcsr) + '}';
    }
};
struct OwnedIcon {
    HICON value = nullptr;
    ~OwnedIcon() { if (value) DestroyIcon(value); }
};
struct OwnedInfo {
    ICONINFO value{};
    ~OwnedInfo() { if (value.hbmColor) DeleteObject(value.hbmColor); if (value.hbmMask) DeleteObject(value.hbmMask); }
};
struct Screen {
    HDC value = GetDC(nullptr);
    ~Screen() { if (value) ReleaseDC(nullptr, value); }
};
struct RenderTarget {
    HDC dc = nullptr;
    HBITMAP bitmap = nullptr;
    HGDIOBJ previous = nullptr;
    void* bits = nullptr;
    ~RenderTarget() {
        if (previous && previous != HGDI_ERROR) SelectObject(dc, previous);
        if (bitmap) DeleteObject(bitmap);
        if (dc) DeleteDC(dc);
    }
};
struct State {
    HWND frame = nullptr;
    DWORD thread = 0;
    std::filesystem::path directory;
    bool used = false;
};
struct Discovery {
    DWORD thread = 0;
    HWND frame = nullptr;
    std::vector<HWND> windows;
    bool overflow = false;
};
inline BOOL CALLBACK top_window(HWND window, LPARAM opaque) noexcept {
    auto& d = *reinterpret_cast<Discovery*>(opaque);
    DWORD pid = 0; const auto thread = GetWindowThreadProcessId(window, &pid);
    if (pid == GetCurrentProcessId() && thread == d.thread && IsWindowVisible(window) &&
        GetWindow(window, GW_OWNER) == d.frame) {
        if (d.windows.size() >= static_cast<std::size_t>(max_children)) { d.overflow = true; return FALSE; }
        try { d.windows.push_back(window); } catch (...) { d.overflow = true; return FALSE; }
    }
    return TRUE;
}
inline BOOL CALLBACK child_window(HWND window, LPARAM opaque) noexcept {
    auto& d = *reinterpret_cast<Discovery*>(opaque);
    if (d.windows.size() >= static_cast<std::size_t>(max_children)) { d.overflow = true; return FALSE; }
    try { d.windows.push_back(window); } catch (...) { d.overflow = true; return FALSE; }
    return TRUE;
}
inline void deadline(ULONGLONG start) { require(GetTickCount64() - start < request_limit_ms, "observer_deadline"); }

inline std::string bitmap_copy(HDC dc, HBITMAP owned, unsigned depth,
                               const std::filesystem::path& output, int max_height) {
    require(owned != nullptr, "owned_bitmap_missing");
    // These newly allocated GetIconInfo bitmaps are never selected in a DC.
    // The borrowed GetImageInfo handles are not passed to GetDIBits at all.
    struct Info { BITMAPINFOHEADER header{}; std::array<RGBQUAD, 256> colors{}; } query{}, request{};
    query.header.biSize = sizeof(BITMAPINFOHEADER);
    require(GetDIBits(dc, owned, 0, 0, nullptr, reinterpret_cast<BITMAPINFO*>(&query), DIB_RGB_COLORS) != 0,
            "owned_bitmap_query_failed");
    const auto width = query.header.biWidth;
    const auto height = query.header.biHeight < 0 ? -static_cast<std::int64_t>(query.header.biHeight) : query.header.biHeight;
    require(width > 0 && width <= max_icon_edge && height > 0 && height <= max_height, "owned_bitmap_dimensions");
    require(query.header.biPlanes == 1 && (depth == 1 || depth == 32), "owned_bitmap_format");
    request.header.biSize = sizeof(BITMAPINFOHEADER);
    request.header.biWidth = width; request.header.biHeight = -static_cast<LONG>(height);
    request.header.biPlanes = 1; request.header.biBitCount = static_cast<WORD>(depth);
    request.header.biCompression = BI_RGB;
    request.colors[1] = {255, 255, 255, 0};
    const auto stride = ((static_cast<unsigned>(width) * depth + 31U) / 32U) * 4U;
    std::vector<unsigned char> bytes(static_cast<std::size_t>(stride) * static_cast<std::size_t>(height));
    require(GetDIBits(dc, owned, 0, static_cast<UINT>(height), bytes.data(),
                     reinterpret_cast<BITMAPINFO*>(&request), DIB_RGB_COLORS) == height, "owned_bitmap_read_failed");
    write(output, bytes.data(), bytes.size());
    std::ostringstream result;
    result << "{\"representation\":\"API_DERIVED_OWNED_GETICONINFO_BITMAP\",\"never_selected_in_dc\":true,"
        << "\"query_width\":" << query.header.biWidth << ",\"query_height\":" << query.header.biHeight
        << ",\"query_planes\":" << query.header.biPlanes << ",\"query_bits_per_pixel\":" << query.header.biBitCount
        << ",\"query_compression\":" << query.header.biCompression << ",\"requested_bits_per_pixel\":" << depth
        << ",\"requested_compression\":0,\"requested_top_down\":true,\"stride\":" << stride
        << ",\"rows\":" << height << ",\"bytes\":" << bytes.size()
        << ",\"pixel_format_conversion_declared\":" << (query.header.biBitCount != depth || query.header.biCompression != BI_RGB ? "true" : "false")
        << '}';
    return result.str();
}

inline std::string render(HDC screen, HICON owned, int width, int height, unsigned char background,
                          const std::filesystem::path& output) {
    RenderTarget target;
    target.dc = CreateCompatibleDC(screen); require(target.dc != nullptr, "render_dc_failed");
    BITMAPINFO bmi{}; bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = width; bmi.bmiHeader.biHeight = -height;
    bmi.bmiHeader.biPlanes = 1; bmi.bmiHeader.biBitCount = 32; bmi.bmiHeader.biCompression = BI_RGB;
    target.bitmap = CreateDIBSection(target.dc, &bmi, DIB_RGB_COLORS, &target.bits, nullptr, 0);
    require(target.bitmap && target.bits, "render_dib_failed");
    target.previous = SelectObject(target.dc, target.bitmap);
    require(target.previous && target.previous != HGDI_ERROR, "render_select_failed");
    const auto count = static_cast<std::size_t>(width) * static_cast<std::size_t>(height);
    auto* pixels = static_cast<unsigned char*>(target.bits);
    for (std::size_t i = 0; i < count; ++i) {
        pixels[i * 4] = pixels[i * 4 + 1] = pixels[i * 4 + 2] = background;
        pixels[i * 4 + 3] = 255;
    }
    require(DrawIconEx(target.dc, 0, 0, owned, width, height, 0, nullptr, DI_NORMAL) != FALSE, "owned_icon_draw_failed");
    require(GdiFlush() != FALSE, "render_flush_failed");
    write(output, target.bits, count * 4);
    return "{\"method\":\"DrawIconEx_DI_NORMAL_OWNED_HICON\",\"background_bgr\":" +
        std::to_string(background) + ",\"initial_destination_fourth_byte\":255,\"width\":" + std::to_string(width) +
        ",\"height\":" + std::to_string(height) + ",\"format\":\"BGRX32_BI_RGB_TOP_DOWN\",\"bytes\":" + std::to_string(count * 4) + '}';
}

inline LRESULT observe(State& state) {
    const auto started = GetTickCount64();
    std::ostringstream details;
    const char* status = "UNAVAILABLE";
    std::string reason = "not_started";
    bool fpu_read = false;
    Fpu before{}, after{};
    try {
        require(GetCurrentThreadId() == state.thread, "not_attached_ui_thread");
        before = Fpu::read(); fpu_read = true;
        Discovery top{state.thread, state.frame, {}, false};
        EnumThreadWindows(state.thread, top_window, reinterpret_cast<LPARAM>(&top));
        require(!top.overflow, "top_window_limit");
        std::vector<HWND> dialogs;
        for (const auto window : top.windows)
            if (text(window, true) == L"#32770" && text(window) == L"Open Image / Video file") dialogs.push_back(window);
        require(dialogs.size() == 1, "owned_open_dialog_ambiguous");
        const auto dialog = dialogs.front();
        require(GetForegroundWindow() == dialog && !IsWindowEnabled(state.frame), "modal_foreground_contract");
        Discovery children{state.thread, state.frame, {}, false};
        EnumChildWindows(dialog, child_window, reinterpret_cast<LPARAM>(&children));
        require(!children.overflow, "child_window_limit");
        std::vector<HWND> toolbars;
        for (const auto window : children.windows) {
            DWORD pid = 0; const auto thread = GetWindowThreadProcessId(window, &pid);
            require(pid == GetCurrentProcessId() && thread == state.thread, "foreign_child");
            if (GetDlgCtrlID(window) == 1001 && text(window, true) == L"ToolbarWindow32" &&
                IsWindowVisible(window) && IsWindowEnabled(window) && text(GetParent(window), true) == L"Breadcrumb Parent")
                toolbars.push_back(window);
        }
        require(toolbars.size() == 1, "breadcrumb_toolbar_ambiguous");
        const auto toolbar = toolbars.front();
        RECT toolbar_rect{}; require(GetWindowRect(toolbar, &toolbar_rect) != FALSE, "toolbar_rect");
        details << ",\"dialog_hwnd\":" << number(dialog) << ",\"toolbar_hwnd\":" << number(toolbar)
            << ",\"toolbar_parent_hwnd\":" << number(GetParent(toolbar))
            << ",\"toolbar_rect\":" << rectangle(toolbar_rect) << ",\"toolbar_text\":" << shell_icon_boundary::quoted(text(toolbar));
        const auto count = SendMessageW(toolbar, TB_BUTTONCOUNT, 0, 0);
        const auto hot = SendMessageW(toolbar, TB_GETHOTITEM, 0, 0);
        require(count > 0 && count <= max_buttons, "button_count_limit");
        details << ",\"button_count\":" << count << ",\"hot_button\":" << hot;
        std::ostringstream button_rows;
        int selected = -1; TBBUTTON chosen{}; RECT chosen_rect{};
        bool callback = false, ambiguous = false;
        const char* button_failure = nullptr;
        for (int i = 0; i < count; ++i) {
            TBBUTTON button{}; RECT rect{};
            const auto button_result = SendMessageW(toolbar, TB_GETBUTTON, static_cast<WPARAM>(i), reinterpret_cast<LPARAM>(&button));
            if (i) button_rows << ',';
            button_rows << "{\"index\":" << i << ",\"button_read_result\":" << button_result
                << ",\"button_available\":" << (button_result != 0 ? "true" : "false");
            if (button_result == 0) {
                button_rows << '}'; button_failure = "button_read_failed"; break;
            }
            const bool hidden = (button.fsState & TBSTATE_HIDDEN) != 0;
            // TB_GETITEMRECT explicitly does not supply a rectangle for a
            // TBSTATE_HIDDEN button. Preserve that button's metadata, without
            // requesting or inventing its geometry or treating it as visible.
            const auto rect_result = hidden ? LRESULT{0} : SendMessageW(toolbar, TB_GETITEMRECT,
                static_cast<WPARAM>(i), reinterpret_cast<LPARAM>(&rect));
            button_rows << ",\"image\":" << button.iBitmap << ",\"command\":" << button.idCommand
                << ",\"state\":" << static_cast<unsigned>(button.fsState) << ",\"style\":" << static_cast<unsigned>(button.fsStyle)
                << ",\"hidden\":" << (hidden ? "true" : "false")
                << ",\"rect_query_called\":" << (hidden ? "false" : "true")
                << ",\"rect_result\":" << (hidden ? "null" : std::to_string(rect_result))
                << ",\"rect_client\":" << (!hidden && rect_result != 0 ? rectangle(rect) : "null") << '}';
            if (hidden) continue;
            if (rect_result == 0) { button_failure = "button_rect_failed"; break; }
            if ((button.fsStyle & BTNS_SEP) == 0 && button.iBitmap >= 0) {
                if (selected != -1) ambiguous = true;
                selected = i; chosen = button; chosen_rect = rect;
            }
            if (button.iBitmap == I_IMAGECALLBACK && (button.fsStyle & BTNS_SEP) == 0) callback = true;
        }
        details << ",\"buttons\":[" << button_rows.str() << ']';
        require(button_failure == nullptr, button_failure ? button_failure : "button_collection_failed");
        require(!callback, "callback_image_unavailable");
        require(!ambiguous, "multiple_image_buttons");
        require(selected == 0, "first_breadcrumb_image_unavailable");
        require(hot != selected && (chosen.fsState & TBSTATE_ENABLED) != 0 &&
            (chosen.fsState & (TBSTATE_PRESSED | TBSTATE_HIDDEN | TBSTATE_CHECKED)) == 0, "nondefault_button_state");
        require(HIWORD(static_cast<DWORD>(chosen.iBitmap)) == 0, "nondefault_image_list_unavailable");
        const auto list = reinterpret_cast<HIMAGELIST>(SendMessageW(toolbar, TB_GETIMAGELIST, 0, 0));
        require(list != nullptr, "actual_toolbar_image_list_unavailable");
        const int images = ImageList_GetImageCount(list);
        int width = 0, height = 0;
        require(images > 0 && images <= max_images && chosen.iBitmap < images, "image_index_limit");
        require(ImageList_GetIconSize(list, &width, &height) != FALSE && width > 0 && height > 0 &&
            width <= max_icon_edge && height <= max_icon_edge, "icon_dimensions_limit");
        IMAGEINFO borrowed{};
        require(ImageList_GetImageInfo(list, chosen.iBitmap, &borrowed) != FALSE, "borrowed_image_metadata_unavailable");
        require(borrowed.rcImage.right - borrowed.rcImage.left == width &&
            borrowed.rcImage.bottom - borrowed.rcImage.top == height, "borrowed_image_rect_ambiguous");
        POINT button_first{chosen_rect.left, chosen_rect.top}, button_last{chosen_rect.right, chosen_rect.bottom};
        require(ClientToScreen(toolbar, &button_first) && ClientToScreen(toolbar, &button_last), "button_screen_rect_unavailable");
        const RECT button_screen{button_first.x, button_first.y, button_last.x, button_last.y};
        details << ",\"selected_button\":" << selected << ",\"selected_button_rect_client\":" << rectangle(chosen_rect)
            << ",\"selected_button_rect_screen\":" << rectangle(button_screen)
            << ",\"image_index\":" << chosen.iBitmap << ",\"image_count\":" << images
            << ",\"icon_width\":" << width << ",\"icon_height\":" << height
            << ",\"borrowed_list\":" << number(list) << ",\"borrowed_color_bitmap\":" << number(borrowed.hbmImage)
            << ",\"borrowed_mask_bitmap\":" << number(borrowed.hbmMask) << ",\"borrowed_rect\":" << rectangle(borrowed.rcImage)
            << ",\"borrowed_bitmap_pixels_read\":false,\"geticon_flags\":1";
        deadline(started);
        OwnedIcon icon; icon.value = ImageList_GetIcon(list, chosen.iBitmap, ILD_TRANSPARENT);
        require(icon.value != nullptr, "owned_icon_extraction_failed");
        OwnedInfo owned;
        require(GetIconInfo(icon.value, &owned.value) != FALSE && owned.value.fIcon, "owned_icon_info_failed");
        Screen screen; require(screen.value != nullptr, "screen_dc_unavailable");
        const auto color = bitmap_copy(screen.value, owned.value.hbmColor, 32, state.directory / L"owned-color.bgrx", max_icon_edge);
        details << ",\"representation\":\"API_DERIVED_NOT_CACHE_SOURCE_TRUTH\",\"owned_color\":" << color;
        const auto mask = bitmap_copy(screen.value, owned.value.hbmMask, 1, state.directory / L"owned-mask.bits", max_icon_edge * 2);
        details << ",\"owned_mask\":" << mask;
        deadline(started);
        const auto black = render(screen.value, icon.value, width, height, 0, state.directory / L"render-black.bgrx");
        details << ",\"black_render\":" << black;
        const auto white = render(screen.value, icon.value, width, height, 255, state.directory / L"render-white.bgrx");
        details << ",\"white_render\":" << white;
        after = Fpu::read();
        deadline(started);
        status = "OBSERVED_API_DERIVED_ICON"; reason = "complete";
    } catch (const std::exception& error) {
        reason = error.what(); if (fpu_read) after = Fpu::read();
    } catch (...) { reason = "unknown_observer_exception"; if (fpu_read) after = Fpu::read(); }
    // Read after all owned GDI/ICON RAII objects have been released as well.
    if (fpu_read) after = Fpu::read();
    try {
        std::ostringstream row;
        row << "{\"schema\":\"shell-icon-boundary-source-v1\",\"status\":\"" << status
            << "\",\"reason\":" << shell_icon_boundary::quoted(std::wstring(reason.begin(), reason.end()))
            << ",\"diagnostic_only\":true,\"never_release_product\":true,\"request_sequence\":1,\"request_message\":" << request_message
            << ",\"pid\":" << GetCurrentProcessId() << ",\"creation_filetime\":" << creation()
            << ",\"thread\":" << GetCurrentThreadId() << ",\"frame_hwnd\":" << number(state.frame)
            << ",\"started_tick_ms\":" << started << ",\"finished_tick_ms\":" << GetTickCount64()
            << ",\"fpu_observed\":" << (fpu_read ? "true" : "false")
            << ",\"fpu_before\":" << before.json() << ",\"fpu_after\":" << after.json()
            << details.str() << "}\n";
        write_text(state.directory / L"source.json", row.str());
        return status[0] == 'O' ? 1 : 2;
    } catch (...) { return -1; }
}

inline LRESULT CALLBACK procedure(HWND window, UINT message, WPARAM first, LPARAM second,
                                   UINT_PTR subclass, DWORD_PTR opaque) noexcept {
    auto* state = reinterpret_cast<State*>(opaque);
    if (message == request_message) {
        if (first != 1 || second != 0 || state->used || window != state->frame || GetCurrentThreadId() != state->thread) return 0;
        state->used = true;
        try { return observe(*state); } catch (...) { return -1; }
    }
    if (message == WM_NCDESTROY) {
        RemoveWindowSubclass(window, procedure, subclass);
        delete state;
    }
    return DefSubclassProc(window, message, first, second);
}

inline void Attach(HWND frame) {
    DWORD pid = 0; const auto thread = GetWindowThreadProcessId(frame, &pid);
    require(frame && pid == GetCurrentProcessId() && thread == GetCurrentThreadId(), "attach_ui_frame_identity");
    std::array<wchar_t, 32768> path{};
    const DWORD length = GetEnvironmentVariableW(L"JPEGSNOOP_SHELL_ICON_DIAGNOSTIC", path.data(), static_cast<DWORD>(path.size()));
    require(length > 0 && length < path.size(), "diagnostic_directory_missing");
    auto state = std::make_unique<State>(); state->frame = frame; state->thread = thread; state->directory = path.data();
    require(state->directory.is_absolute() && std::filesystem::is_directory(state->directory), "diagnostic_directory_invalid");
    DWORD_PTR existing = 0;
    require(!GetWindowSubclass(frame, procedure, subclass_id, &existing), "duplicate_observer_attach");
    require(SetWindowSubclass(frame, procedure, subclass_id, reinterpret_cast<DWORD_PTR>(state.get())) != FALSE, "observer_attach_failed");
    auto* attached = state.release();
    std::ostringstream ready;
    ready << "{\"schema\":\"shell-icon-boundary-attachment-v1\",\"pid\":" << pid << ",\"thread\":" << thread
          << ",\"creation_filetime\":" << creation() << ",\"frame_hwnd\":" << number(frame)
          << ",\"request_message\":" << request_message << ",\"observer_additions\":true,\"never_release_product\":true}\n";
    write_text(attached->directory / L"attachment.json", ready.str());
}
} // namespace shell_icon_boundary
