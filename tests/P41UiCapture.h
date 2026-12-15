// Shared test observer: complete window capture on its actual GUI thread.
// No product code, focus/style changes, cropping, masking or retry policy.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <filesystem>
#include <stdexcept>
#include <vector>

namespace jpeg_ui_capture {

inline constexpr UINT request_message = WM_APP + 0x542;
inline constexpr std::uint32_t completion_flags = 7; // Own PID/thread, all child threads, GDI completion.
inline constexpr std::uint32_t maximum_extent = 4096;

struct CaptureResult {
    std::uint32_t width;
    std::uint32_t height;
    std::filesystem::path file;
};

namespace detail {

inline void require(bool condition, const char* message)
{
    if (!condition) throw std::runtime_error(message);
}

struct ThreadCheck {
    DWORD thread;
    DWORD process;
    bool valid = true;
};

inline BOOL CALLBACK check_child(HWND window, LPARAM opaque) noexcept
{
    auto& check = *reinterpret_cast<ThreadCheck*>(opaque);
    DWORD process = 0;
    check.valid = GetWindowThreadProcessId(window, &process) == check.thread && process == check.process;
    return check.valid ? TRUE : FALSE;
}

class Surface final {
public:
    Surface(std::uint32_t width, std::uint32_t height) : width_(width), height_(height) {
        try {
            dc_ = CreateCompatibleDC(nullptr);
            require(dc_ != nullptr, "capture CreateCompatibleDC");
            BITMAPINFO information{};
            information.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
            information.bmiHeader.biWidth = static_cast<LONG>(width);
            information.bmiHeader.biHeight = -static_cast<LONG>(height);
            information.bmiHeader.biPlanes = 1;
            information.bmiHeader.biBitCount = 32;
            information.bmiHeader.biCompression = BI_RGB;
            void* memory = nullptr;
            bitmap_ = CreateDIBSection(dc_, &information, DIB_RGB_COLORS, &memory, nullptr, 0);
            require(bitmap_ != nullptr && memory != nullptr, "capture CreateDIBSection");
            pixels_ = static_cast<std::uint8_t*>(memory);
            original_ = SelectObject(dc_, bitmap_);
            require(original_ != nullptr && original_ != HGDI_ERROR, "capture SelectObject");
            std::memset(pixels_, 0, static_cast<std::size_t>(width_) * height_ * 4);
        } catch (...) {
            release();
            throw;
        }
    }
    ~Surface() { release(); }
    Surface(const Surface&) = delete;
    Surface& operator=(const Surface&) = delete;
    HDC dc() const noexcept { return dc_; }
    std::vector<std::uint8_t> rgb() const {
        // This function and PrintWindow both execute on the target GUI
        // thread; no process/thread boundary separates GDI from this read.
        require(GdiFlush() != FALSE, "capture GUI-thread GdiFlush");
        const auto count = static_cast<std::size_t>(width_) * height_;
        std::vector<std::uint8_t> result(count * 3);
        for (std::size_t index = 0; index < count; ++index) {
            result[index * 3] = pixels_[index * 4 + 2];
            result[index * 3 + 1] = pixels_[index * 4 + 1];
            result[index * 3 + 2] = pixels_[index * 4];
        }
        return result;
    }
    void close() {
        const auto selected = SelectObject(dc_, original_);
        require(selected != nullptr && selected != HGDI_ERROR, "capture restore original bitmap");
        original_ = nullptr;
        require(DeleteObject(bitmap_) != FALSE, "capture DeleteObject");
        bitmap_ = nullptr;
        require(DeleteDC(dc_) != FALSE, "capture DeleteDC");
        dc_ = nullptr;
    }
private:
    void release() noexcept {
        if (dc_ && original_ && original_ != HGDI_ERROR) SelectObject(dc_, original_);
        if (bitmap_) DeleteObject(bitmap_);
        if (dc_) DeleteDC(dc_);
        dc_ = nullptr;
        bitmap_ = nullptr;
        original_ = nullptr;
    }
    std::uint32_t width_, height_;
    HDC dc_ = nullptr;
    HBITMAP bitmap_ = nullptr;
    HGDIOBJ original_ = nullptr;
    std::uint8_t* pixels_ = nullptr;
};

class Output final {
public:
    explicit Output(const std::filesystem::path& file)
        : handle_(CreateFileW(file.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr)) {
        require(handle_ != INVALID_HANDLE_VALUE, "capture exclusive output file");
    }
    ~Output() { if (handle_ != INVALID_HANDLE_VALUE) CloseHandle(handle_); }
    Output(const Output&) = delete;
    Output& operator=(const Output&) = delete;
    void write(const void* data, std::size_t size) {
        require(size <= 64U * 1024U * 1024U, "capture bounded output write");
        DWORD written = 0;
        require(WriteFile(handle_, data, static_cast<DWORD>(size), &written, nullptr) != FALSE && written == size,
                "capture complete output write");
    }
    void close() {
        const auto handle = handle_;
        handle_ = INVALID_HANDLE_VALUE;
        require(CloseHandle(handle) != FALSE, "capture CloseHandle");
    }
private:
    HANDLE handle_;
};

} // namespace detail

// The caller creates and owns directory. This observer never creates it,
// replaces a file, selects a different window or mutates window state.
inline CaptureResult Capture(HWND target, const std::filesystem::path& directory, std::uint32_t sequence)
{
    using detail::require;
    require(sequence < 1000000, "capture sequence bound");
    require(directory.is_absolute(), "capture absolute owned directory");
    const auto attributes = GetFileAttributesW(directory.c_str());
    require(attributes != INVALID_FILE_ATTRIBUTES && (attributes & FILE_ATTRIBUTE_DIRECTORY) &&
            !(attributes & FILE_ATTRIBUTE_REPARSE_POINT), "capture existing regular owned directory");
    DWORD process = 0;
    const auto thread = GetWindowThreadProcessId(target, &process);
    require(thread != 0 && thread == GetCurrentThreadId() && process == GetCurrentProcessId(), "capture target GUI thread/PID");
    require(IsWindowVisible(target) != FALSE, "capture visible target");
    detail::ThreadCheck check{thread, process};
    EnumChildWindows(target, &detail::check_child, reinterpret_cast<LPARAM>(&check));
    require(check.valid, "capture all child GUI threads");
    RECT rect{};
    require(GetWindowRect(target, &rect) != FALSE, "capture actual window dimensions");
    const auto width = static_cast<std::int64_t>(rect.right) - rect.left;
    const auto height = static_cast<std::int64_t>(rect.bottom) - rect.top;
    require(width > 0 && height > 0 && width <= maximum_extent && height <= maximum_extent, "capture extent bound");
    const auto w = static_cast<std::uint32_t>(width), h = static_cast<std::uint32_t>(height);
    std::vector<std::uint8_t> rgb;
    {
        detail::Surface surface(w, h);
        require(PrintWindow(target, surface.dc(), 0) != FALSE, "capture full-window PrintWindow");
        rgb = surface.rgb();
        surface.close();
    }
    std::array<wchar_t, 32> filename{};
    const auto length = std::swprintf(filename.data(), filename.size(), L"p41-ui-%06u.bin", static_cast<unsigned>(sequence));
    require(length > 0 && static_cast<std::size_t>(length) < filename.size(), "capture filename");
    const auto file = directory / filename.data();
    std::array<std::uint8_t, 20> header{'P', '4', '1', 'R', 'G', 'B', '0', '1'};
    const std::array<std::uint32_t, 3> fields{w, h, completion_flags};
    for (std::size_t index = 0; index < fields.size(); ++index)
        for (unsigned byte = 0; byte != 4; ++byte)
            header[8 + index * 4 + byte] = static_cast<std::uint8_t>(fields[index] >> (byte * 8));
    detail::Output output(file);
    output.write(header.data(), header.size());
    output.write(rgb.data(), rgb.size());
    output.close();
    return {w, h, file};
}

// The owner procedure uses this only for the private capture message. The
// noexcept boundary prevents test observer errors escaping a window proc.
inline LRESULT Request(HWND target, const std::filesystem::path& directory, LPARAM sequence) noexcept
{
    try {
        detail::require(sequence >= 0 && sequence < 1000000, "capture request sequence");
        (void)Capture(target, directory, static_cast<std::uint32_t>(sequence));
        return 1;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "P41 GUI-thread capture failed: %s\n", error.what());
        return 0;
    } catch (...) {
        std::fputs("P41 GUI-thread capture failed: unknown exception\n", stderr);
        return 0;
    }
}

} // namespace jpeg_ui_capture
