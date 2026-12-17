// DIAGNOSTIC ONLY. Included and attached only in explicitly sealed build copies.
// Borrowed color DIBSECTION storage is observed only through bounded self RPM.
// Borrowed bitmaps are never selected, changed, passed to GetDIBits or destroyed.
// Endpoint checks are descriptive; they do not prove atomicity or cache origin.
#pragma once
#include <windows.h>
#include <commctrl.h>
#include <float.h>
#include <xmmintrin.h>
#include <array>
#include <cstddef>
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


struct PassiveIdentity {
    HWND window = nullptr;
    bool first = false, last = false;
    DWORD thread = 0, pid = 0, error = 0;
    static PassiveIdentity read(HWND target) {
        PassiveIdentity value; value.window = target; value.first = IsWindow(target) != FALSE;
        SetLastError(ERROR_SUCCESS);
        value.thread = GetWindowThreadProcessId(target, &value.pid); value.error = GetLastError();
        value.last = IsWindow(target) != FALSE; return value;
    }
    bool owned(const State& state) const {
        return first && last && pid == GetCurrentProcessId() && thread == state.thread;
    }
    std::string json() const {
        return "{\"hwnd\":" + std::to_string(number(window)) +
            ",\"is_window_before\":" + (first ? "true" : "false") +
            ",\"is_window_after\":" + (last ? "true" : "false") +
            ",\"thread\":" + std::to_string(thread) + ",\"pid\":" + std::to_string(pid) +
            ",\"pid_error\":" + std::to_string(error) + '}';
    }
};
struct PassiveQuery {
    const char* name = nullptr;
    HWND window = nullptr;
    PassiveIdentity before{}, after{};
    std::wstring klass;
    int identifier = 0;
    ULONGLONG started = 0, call_started = 0, call_finished = 0, finished = 0;
    UINT timeout = 0;
    LRESULT transport = 0;
    DWORD_PTR result = 0;
    DWORD error = 0;
    bool complete = false;
    std::string failure;
    void read(const State& state, ULONGLONG request_started) {
        started = GetTickCount64();
        try {
            deadline(request_started);
            before = PassiveIdentity::read(window);
            require(before.owned(state), "passive_window_identity_before");
            klass = text(window, true); require(!klass.empty(), "passive_class_read");
            identifier = GetDlgCtrlID(window);
            deadline(request_started);
            call_started = GetTickCount64();
            require(call_started < request_started + request_limit_ms, "passive_query_deadline");
            timeout = static_cast<UINT>(request_started + request_limit_ms - call_started);
            SetLastError(ERROR_SUCCESS);
            transport = SendMessageTimeoutW(window, WM_QUERYUISTATE, 0, 0, SMTO_ABORTIFHUNG, timeout, &result);
            error = GetLastError(); call_finished = GetTickCount64();
            after = PassiveIdentity::read(window);
            require(transport != 0, "passive_ui_state_transport");
            require(after.owned(state), "passive_window_identity_after");
            deadline(request_started); complete = true;
        } catch (const std::exception& problem) { failure = problem.what(); }
        catch (...) { failure = "unknown_passive_query_error"; }
        finished = GetTickCount64();
    }
    std::string json() const {
        std::ostringstream out;
        out << "{\"name\":\"" << name << "\",\"hwnd\":" << number(window)
            << ",\"class\":" << shell_icon_boundary::quoted(klass) << ",\"id\":" << identifier
            << ",\"before\":" << before.json() << ",\"after\":" << after.json()
            << ",\"started\":" << started << ",\"call_started\":" << call_started
            << ",\"call_finished\":" << call_finished << ",\"finished\":" << finished
            << ",\"timeout_ms\":" << timeout << ",\"message\":297,\"wparam\":0,\"lparam\":0,\"send_flags\":2"
            << ",\"transport_result\":" << transport << ",\"transport_succeeded\":" << (transport != 0 ? "true" : "false")
            << ",\"last_error\":" << error << ",\"result\":" << result
            << ",\"hide_focus\":" << ((result & 1) ? "true" : "false")
            << ",\"hide_accelerators\":" << ((result & 2) ? "true" : "false")
            << ",\"active\":" << ((result & 4) ? "true" : "false")
            << ",\"unknown_bits\":" << (result & ~static_cast<DWORD_PTR>(7));
        if (!complete) out << ",\"error\":" << shell_icon_boundary::quoted(std::wstring(failure.begin(), failure.end()));
        out << '}'; return out.str();
    }
};
struct PassivePacket { bool complete = false; std::string json = "null"; };
inline PassivePacket passive_ui_state(const State& state, HWND dialog,
    const std::vector<HWND>& children, ULONGLONG request_started) {
    PassivePacket packet;
    const auto started = GetTickCount64();
    std::vector<PassiveQuery> queries;
    std::ostringstream spi;
    std::string error;
    try {
        deadline(request_started);
        std::array<HWND, 2> controls{};
        for (std::size_t index = 0; index < controls.size(); ++index) {
            const int identifier = index == 0 ? 1090 : 1;
            const wchar_t* klass = index == 0 ? L"Static" : L"Button";
            std::vector<HWND> matches;
            for (const auto window : children)
                if (GetDlgCtrlID(window) == identifier && IsWindowVisible(window) && text(window, true) == klass)
                    matches.push_back(window);
            require(matches.size() == 1, "passive_control_metadata_ambiguous");
            controls[index] = matches.front();
        }
        const std::array<HWND, 4> handles{state.frame, dialog, controls[0], controls[1]};
        const std::array<const char*, 4> names{"frame", "dialog", "filename-label", "open-button"};
        for (std::size_t index = 0; index < handles.size(); ++index) {
            PassiveQuery query; query.name = names[index]; query.window = handles[index];
            query.read(state, request_started); queries.push_back(query);
            require(query.complete, "passive_query_failed_retained");
        }
        deadline(request_started);
        const auto spi_started = GetTickCount64();
        BOOL value = FALSE; SetLastError(ERROR_SUCCESS);
        const BOOL returned = SystemParametersInfoW(SPI_GETKEYBOARDCUES, 0, &value, 0);
        const DWORD spi_error = GetLastError();
        spi << "{\"action\":4106,\"ui_param\":0,\"flags\":0,\"started\":" << spi_started
            << ",\"finished\":" << GetTickCount64() << ",\"api_result\":" << returned
            << ",\"success\":" << (returned != FALSE ? "true" : "false")
            << ",\"last_error\":" << spi_error << ",\"value\":" << value
            << ",\"value_valid\":" << (returned != FALSE ? "true" : "false")
            << ",\"value_is_true\":" << (returned != FALSE ? (value != FALSE ? "true" : "false") : "null") << '}';
        require(returned != FALSE, "passive_keyboard_cues_api_failed");
        deadline(request_started); packet.complete = true;
    } catch (const std::exception& problem) { error = problem.what(); }
    catch (...) { error = "unknown_passive_packet_error"; }
    std::ostringstream out;
    out << "{\"schema\":\"shell-icon-passive-ui-state-v1\",\"clock\":\"GetTickCount64_ms\""
        << ",\"status\":\"" << (packet.complete ? "COMPLETE_PASSIVE_READ" : "FAIL_PASSIVE_READ")
        << "\",\"process\":{\"pid\":" << GetCurrentProcessId() << ",\"creation_filetime\":" << creation()
        << "},\"no_setters\":true,\"zero_ui_state_is_valid\":true,\"started\":" << started
        << ",\"finished\":" << GetTickCount64() << ",\"deadline\":" << request_started + request_limit_ms
        << ",\"queries\":[";
    for (std::size_t index = 0; index < queries.size(); ++index) {
        if (index) out << ',';
        out << queries[index].json();
    }
    out << "],\"keyboard_cues\":" << (spi.str().empty() ? "null" : spi.str());
    if (!packet.complete) out << ",\"error\":" << shell_icon_boundary::quoted(std::wstring(error.begin(), error.end()));
    out << '}'; packet.json = out.str(); return packet;
}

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


struct BorrowedColorMetadata {
    ULONGLONG started = 0, finished = 0;
    DWORD owner_pid = 0, owner_thread = 0, object_error = 0;
    HIMAGELIST list = nullptr;
    int count = 0, width = 0, height = 0, object_bytes = 0;
    BOOL size_result = FALSE, image_result = FALSE;
    bool object_called = false;
    IMAGEINFO image{};
    DIBSECTION object{};
    std::string failure;
    std::string facts() const {
        std::ostringstream out;
        out << "{\"owner_pid\":" << owner_pid << ",\"owner_thread\":" << owner_thread
            << ",\"list\":" << number(list) << ",\"image_count\":" << count
            << ",\"size_result\":" << size_result << ",\"width\":" << width << ",\"height\":" << height
            << ",\"image_result\":" << image_result << ",\"color_bitmap\":" << number(image.hbmImage)
            << ",\"mask_bitmap_metadata_only\":" << number(image.hbmMask)
            << ",\"rect\":" << rectangle(image.rcImage)
            << ",\"getobject_called\":" << (object_called ? "true" : "false")
            << ",\"getobject_return\":" << object_bytes << ",\"getobject_last_error\":" << object_error
            << ",\"sizeof_BITMAP\":" << sizeof(BITMAP) << ",\"sizeof_DIBSECTION\":" << sizeof(DIBSECTION)
            << ",\"bitmap\":";
        if (object_bytes >= static_cast<int>(sizeof(BITMAP))) {
            const auto& b = object.dsBm;
            out << "{\"type\":" << b.bmType << ",\"width\":" << b.bmWidth << ",\"height\":" << b.bmHeight
                << ",\"stride\":" << b.bmWidthBytes << ",\"planes\":" << b.bmPlanes
                << ",\"bits_per_pixel\":" << b.bmBitsPixel << ",\"bits_pointer\":" << number(b.bmBits) << '}';
        } else out << "null";
        out << ",\"dib\":";
        if (object_bytes == static_cast<int>(sizeof(DIBSECTION))) {
            const auto& h = object.dsBmih;
            out << "{\"header_size\":" << h.biSize << ",\"width\":" << h.biWidth << ",\"height\":" << h.biHeight
                << ",\"planes\":" << h.biPlanes << ",\"bits_per_pixel\":" << h.biBitCount
                << ",\"compression\":" << h.biCompression << ",\"size_image\":" << h.biSizeImage
                << ",\"x_pels_per_meter\":" << h.biXPelsPerMeter << ",\"y_pels_per_meter\":" << h.biYPelsPerMeter
                << ",\"clr_used\":" << h.biClrUsed << ",\"clr_important\":" << h.biClrImportant
                << ",\"masks\":[" << object.dsBitfields[0] << ',' << object.dsBitfields[1] << ',' << object.dsBitfields[2]
                << "],\"section_metadata_only\":" << number(object.dshSection) << ",\"section_offset_metadata_only\":" << object.dsOffset << '}';
        } else out << "null";
        out << ",\"failure\":" << shell_icon_boundary::quoted(std::wstring(failure.begin(), failure.end())) << '}';
        return out.str();
    }
    std::string json() const {
        return "{\"started_tick_ms\":" + std::to_string(started) + ",\"finished_tick_ms\":" +
            std::to_string(finished) + ",\"facts\":" + facts() + '}';
    }
};
inline BorrowedColorMetadata borrowed_color_metadata(const State& state, HWND toolbar,
                                                     HIMAGELIST expected, int index, ULONGLONG request_started) {
    BorrowedColorMetadata value; value.started = GetTickCount64();
    try {
        deadline(request_started);
        value.owner_thread = GetWindowThreadProcessId(toolbar, &value.owner_pid);
        require(value.owner_pid == GetCurrentProcessId() && value.owner_thread == state.thread &&
            GetCurrentThreadId() == state.thread, "borrowed_toolbar_owner_changed");
        value.list = reinterpret_cast<HIMAGELIST>(SendMessageW(toolbar, TB_GETIMAGELIST, 0, 0));
        require(value.list && value.list == expected, "borrowed_list_changed");
        value.count = ImageList_GetImageCount(value.list);
        value.size_result = ImageList_GetIconSize(value.list, &value.width, &value.height);
        require(value.count > 0 && value.count <= max_images && index >= 0 && index < value.count &&
            value.size_result != FALSE, "borrowed_list_metadata_unavailable");
        value.image_result = ImageList_GetImageInfo(value.list, index, &value.image);
        require(value.image_result != FALSE && value.image.hbmImage, "borrowed_image_metadata_unavailable");
        deadline(request_started);
        value.object_called = true; SetLastError(ERROR_SUCCESS);
        value.object_bytes = GetObjectW(value.image.hbmImage, static_cast<int>(sizeof(DIBSECTION)), &value.object);
        value.object_error = GetLastError();
    } catch (const std::exception& error) { value.failure = error.what(); }
      catch (...) { value.failure = "borrowed_metadata_exception"; }
    value.finished = GetTickCount64(); return value;
}
inline std::uint64_t borrowed_color_layout(const BorrowedColorMetadata& meta, const IMAGEINFO& selected,
                                           int width, int height) {
    require(meta.failure.empty(), meta.failure.c_str());
    require(meta.image.hbmImage == selected.hbmImage &&
        meta.image.rcImage.left == selected.rcImage.left && meta.image.rcImage.top == selected.rcImage.top &&
        meta.image.rcImage.right == selected.rcImage.right && meta.image.rcImage.bottom == selected.rcImage.bottom,
        "borrowed_selected_image_changed");
    require(meta.width == width && meta.height == height && width > 0 && width <= max_icon_edge &&
        height > 0 && height <= max_icon_edge, "borrowed_icon_dimensions");
    require(meta.object_called && meta.object_bytes == static_cast<int>(sizeof(DIBSECTION)),
        "borrowed_color_not_DIBSECTION");
    const auto& b = meta.object.dsBm; const auto& h = meta.object.dsBmih; const auto& r = meta.image.rcImage;
    const auto abs_height = h.biHeight < 0 ? -static_cast<std::int64_t>(h.biHeight) : h.biHeight;
    require(b.bmType == 0 && b.bmWidth > 0 && b.bmHeight > 0 && b.bmBits &&
        h.biSize == sizeof(BITMAPINFOHEADER) && h.biWidth == b.bmWidth && abs_height == b.bmHeight &&
        b.bmPlanes == 1 && h.biPlanes == 1 && b.bmBitsPixel == 32 && h.biBitCount == 32,
        "borrowed_color_unsupported_dimensions_or_depth");
    require(h.biCompression == BI_RGB || (h.biCompression == BI_BITFIELDS &&
        meta.object.dsBitfields[0] == 0x00ff0000UL && meta.object.dsBitfields[1] == 0x0000ff00UL &&
        meta.object.dsBitfields[2] == 0x000000ffUL), "borrowed_color_unsupported_masks_or_compression");
    const auto stride = static_cast<std::int64_t>(b.bmWidthBytes);
    require(stride > 0 && stride % 4 == 0 && stride >= static_cast<std::int64_t>(b.bmWidth) * 4,
        "borrowed_color_stride");
    const auto storage = static_cast<std::uint64_t>(stride) * static_cast<std::uint64_t>(b.bmHeight);
    require(storage <= 67108864ULL && (h.biSizeImage == 0 || h.biSizeImage == storage),
        "borrowed_color_storage_bound");
    require(r.left >= 0 && r.top >= 0 && r.right <= b.bmWidth && r.bottom <= b.bmHeight &&
        static_cast<std::int64_t>(r.right) - r.left == width &&
        static_cast<std::int64_t>(r.bottom) - r.top == height, "borrowed_color_rect_bound");
    const auto base = reinterpret_cast<std::uintptr_t>(b.bmBits);
    require(base <= UINTPTR_MAX - storage, "borrowed_color_address_overflow");
    return storage;
}
struct BorrowedColorRead {
    int logical_y = 0, storage_y = 0;
    std::uint64_t address = 0;
    SIZE_T requested = 0, returned = 0;
    BOOL success = FALSE;
    DWORD error = 0;
    ULONGLONG started = 0, finished = 0;
    std::string json() const {
        std::ostringstream out;
        out << "{\"logical_y\":" << logical_y << ",\"storage_y\":" << storage_y << ",\"address\":" << address
            << ",\"requested_bytes\":" << requested << ",\"bytes_read\":" << returned
            << ",\"api_success\":" << (success != FALSE ? "true" : "false") << ",\"last_error\":" << error
            << ",\"started_tick_ms\":" << started << ",\"finished_tick_ms\":" << finished << '}';
        return out.str();
    }
};
struct BorrowedColorSnapshot {
    const char* stage = "not_reached";
    const char* status = "NOT_REACHED";
    std::string reason = "existing_API_chain_did_not_reach_snapshot";
    ULONGLONG started = 0, finished = 0, flush_started = 0, flush_finished = 0;
    bool flush_called = false, before_read = false, after_read = false, metadata_equal = false;
    BOOL flush_result = FALSE;
    DWORD flush_error = 0;
    BorrowedColorMetadata before{}, after{};
    std::vector<BorrowedColorRead> reads;
    std::vector<unsigned char> bytes;
    std::uint64_t storage_bytes = 0;
    int width = 0, height = 0;
    bool file_attempted = false, file_written = false;
    std::string file, file_error;
    std::string json() const {
        std::ostringstream out;
        out << "{\"schema\":\"borrowed-color-dib-snapshot-v1\",\"stage\":\"" << stage
            << "\",\"status\":\"" << status << "\",\"reason\":" << shell_icon_boundary::quoted(std::wstring(reason.begin(), reason.end()))
            << ",\"started_tick_ms\":" << started << ",\"finished_tick_ms\":" << finished
            << ",\"self_process_only\":true,\"process_id\":" << GetCurrentProcessId()
            << ",\"thread_id\":" << GetCurrentThreadId()
            << ",\"flush\":{\"called\":" << (flush_called ? "true" : "false")
            << ",\"api_success\":" << (flush_result != FALSE ? "true" : "false")
            << ",\"last_error\":" << flush_error << ",\"started_tick_ms\":" << flush_started
            << ",\"finished_tick_ms\":" << flush_finished << ",\"scope\":\"calling_UI_thread_only\"}"
            << ",\"metadata_before\":" << (before_read ? before.json() : "null")
            << ",\"metadata_after\":" << (after_read ? after.json() : "null")
            << ",\"metadata_endpoints_equal\":" << (metadata_equal ? "true" : "false")
            << ",\"storage_extent_bytes\":" << storage_bytes << ",\"icon_width\":" << width << ",\"icon_height\":" << height
            << ",\"row_order\":\"rcImage_logical_top_down_exact_unconverted_bytes\",\"rows\":[";
        for (std::size_t i = 0; i < reads.size(); ++i) { if (i) out << ','; out << reads[i].json(); }
        out << "],\"bytes_retained\":" << bytes.size()
            << ",\"file\":" << (file_attempted ? shell_icon_boundary::quoted(std::wstring(file.begin(), file.end())) : "null")
            << ",\"file_write_attempted\":" << (file_attempted ? "true" : "false")
            << ",\"file_write_succeeded\":" << (file_written ? "true" : "false")
            << ",\"file_write_error\":" << shell_icon_boundary::quoted(std::wstring(file_error.begin(), file_error.end()))
            << ",\"fourth_byte_is_not_interpreted_as_alpha\":true,\"atomic_snapshot_proved\":false"
            << ",\"cache_origin_or_writer_proved\":false}";
        return out.str();
    }
};
inline BorrowedColorSnapshot borrowed_color_snapshot(const State& state, HWND toolbar, HIMAGELIST list,
        int index, int width, int height, const IMAGEINFO& selected, ULONGLONG request_started, bool post_chain) {
    BorrowedColorSnapshot value;
    value.stage = post_chain ? "after_API_chain" : "before_API_chain";
    value.status = "UNAVAILABLE"; value.reason = "not_started";
    value.started = GetTickCount64(); value.width = width; value.height = height;
    try {
        deadline(request_started);
        require(GetCurrentThreadId() == state.thread, "borrowed_not_owner_thread");
        value.flush_called = true; SetLastError(ERROR_SUCCESS); value.flush_started = GetTickCount64();
        value.flush_result = GdiFlush(); value.flush_error = GetLastError(); value.flush_finished = GetTickCount64();
        require(value.flush_result != FALSE, "borrowed_UI_thread_flush_failed");
        deadline(request_started);
        value.before_read = true;
        value.before = borrowed_color_metadata(state, toolbar, list, index, request_started);
        value.storage_bytes = borrowed_color_layout(value.before, selected, width, height);
        const auto& b = value.before.object.dsBm; const auto& h = value.before.object.dsBmih;
        const auto& r = value.before.image.rcImage;
        const auto row_bytes = static_cast<std::size_t>(width) * 4;
        require(row_bytes * static_cast<std::size_t>(height) <= 16384, "borrowed_icon_byte_cap");
        value.bytes.reserve(row_bytes * static_cast<std::size_t>(height));
        for (int y = 0; y < height; ++y) {
            deadline(request_started);
            BorrowedColorRead row; row.logical_y = y;
            row.storage_y = h.biHeight < 0 ? r.top + y : b.bmHeight - 1 - (r.top + y);
            const auto offset = static_cast<std::uint64_t>(row.storage_y) * static_cast<std::uint64_t>(b.bmWidthBytes) +
                static_cast<std::uint64_t>(r.left) * 4;
            require(offset <= value.storage_bytes && row_bytes <= value.storage_bytes - offset, "borrowed_row_storage_bound");
            row.address = reinterpret_cast<std::uintptr_t>(b.bmBits) + offset; row.requested = row_bytes;
            std::array<unsigned char, 256> buffer{};
            SetLastError(ERROR_SUCCESS); row.started = GetTickCount64();
            require(row.started - request_started < request_limit_ms, "observer_deadline");
            row.success = ReadProcessMemory(GetCurrentProcess(), reinterpret_cast<const void*>(static_cast<std::uintptr_t>(row.address)),
                buffer.data(), row.requested, &row.returned);
            row.error = GetLastError(); row.finished = GetTickCount64();
            value.reads.push_back(row);
            require(row.returned <= row.requested, "borrowed_RPM_invalid_byte_count");
            // Only bytes reported as read are retained. Unread zero-initialized
            // capacity is never exported or accepted as observed bitmap data.
            value.bytes.insert(value.bytes.end(), buffer.begin(), buffer.begin() + static_cast<std::ptrdiff_t>(row.returned));
            require(row.success != FALSE && row.returned == row.requested, "borrowed_RPM_failed_or_partial");
        }
        deadline(request_started);
        value.after_read = true;
        value.after = borrowed_color_metadata(state, toolbar, list, index, request_started);
        borrowed_color_layout(value.after, selected, width, height);
        value.metadata_equal = value.before.facts() == value.after.facts();
        require(value.metadata_equal, "borrowed_metadata_changed_during_snapshot");
        deadline(request_started);
        value.status = "AVAILABLE"; value.reason = "complete_observed_endpoints_only";
    } catch (const std::exception& error) { value.reason = error.what(); }
      catch (...) { value.reason = "borrowed_snapshot_exception"; }
    if (!value.reads.empty()) {
        value.file = post_chain ? "borrowed-color-after.bits" : "borrowed-color-before.bits";
        value.file_attempted = true;
        try { write(state.directory / std::filesystem::path(value.file), value.bytes.data(), value.bytes.size()); value.file_written = true; }
        catch (const std::exception& error) { value.file_error = error.what(); if (value.status[0] == 'A') { value.status = "UNAVAILABLE"; value.reason = "borrowed_file_write_failed"; } }
        catch (...) { value.file_error = "unknown_write_exception"; if (value.status[0] == 'A') { value.status = "UNAVAILABLE"; value.reason = "borrowed_file_write_failed"; } }
    }
    value.finished = GetTickCount64();
    if (value.finished - request_started >= request_limit_ms && value.status[0] == 'A') {
        value.status = "UNAVAILABLE"; value.reason = "observer_deadline";
    }
    return value;
}

inline LRESULT observe(State& state) {
    const auto started = GetTickCount64();
    std::ostringstream details;
    const char* status = "UNAVAILABLE";
    std::string reason = "not_started";
    bool fpu_read = false;
    Fpu before{}, after{};
    BorrowedColorSnapshot dib_before{}, dib_after{};
    ULONGLONG api_chain_started = 0, api_chain_finished = 0;
    PassivePacket passive_before{}, passive_after{};
    HWND passive_dialog = nullptr;
    std::vector<HWND> passive_children;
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
        passive_dialog = dialog; passive_children = children.windows;
        passive_before = passive_ui_state(state, dialog, children.windows, started);
        require(passive_before.complete, "passive_before_failed_retained");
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
            << ",\"geticon_flags\":1";
        dib_before = borrowed_color_snapshot(state, toolbar, list, chosen.iBitmap, width, height, borrowed, started, false);
        deadline(started);
        api_chain_started = GetTickCount64();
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
        api_chain_finished = GetTickCount64();
        dib_after = borrowed_color_snapshot(state, toolbar, list, chosen.iBitmap, width, height, borrowed, started, true);
        after = Fpu::read();
        deadline(started);
        status = "OBSERVED_API_DERIVED_ICON"; reason = "complete";
    } catch (const std::exception& error) {
        reason = error.what(); if (fpu_read) after = Fpu::read();
    } catch (...) { reason = "unknown_observer_exception"; if (fpu_read) after = Fpu::read(); }
    // Passive queries do not set cues or floating-point state. Same-thread
    // SendMessageTimeout dispatch is not interruptible; the existing outer RPC
    // and phase bounds remain, and every added call checks the shared budget.
    if (passive_dialog) {
        passive_after = passive_ui_state(state, passive_dialog, passive_children, started);
        if (!passive_after.complete && status[0] == 'O') { status = "UNAVAILABLE"; reason = "passive_after_failed_retained"; }
    }
    // Read after all owned GDI/ICON RAII objects have been released as well.
    if (fpu_read) after = Fpu::read();
    try {
        std::ostringstream row;
        row << "{\"schema\":\"shell-icon-boundary-source-borrowed-color-v3\",\"status\":\"" << status
            << "\",\"reason\":" << shell_icon_boundary::quoted(std::wstring(reason.begin(), reason.end()))
            << ",\"diagnostic_only\":true,\"never_release_product\":true,\"request_sequence\":1,\"request_message\":" << request_message
            << ",\"pid\":" << GetCurrentProcessId() << ",\"creation_filetime\":" << creation()
            << ",\"thread\":" << GetCurrentThreadId() << ",\"frame_hwnd\":" << number(state.frame)
            << ",\"started_tick_ms\":" << started << ",\"finished_tick_ms\":" << GetTickCount64()
            << ",\"fpu_observed\":" << (fpu_read ? "true" : "false")
            << ",\"fpu_before\":" << before.json() << ",\"fpu_after\":" << after.json()
            << ",\"passive_before\":" << passive_before.json << ",\"passive_after\":" << passive_after.json
            << ",\"borrowed_bitmap_pixels_read\":" << (!dib_before.bytes.empty() || !dib_after.bytes.empty() ? "true" : "false")
            << ",\"borrowed_color_dib\":{\"before\":" << dib_before.json() << ",\"after\":" << dib_after.json()
            << ",\"new_UI_thread_flush_calls\":" << (static_cast<int>(dib_before.flush_called) + static_cast<int>(dib_after.flush_called))
            << ",\"API_chain_started_tick_ms\":" << api_chain_started << ",\"API_chain_finished_tick_ms\":" << api_chain_finished
            << ",\"atomic_snapshot_proved\":false,\"cache_origin_or_writer_proved\":false}"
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
