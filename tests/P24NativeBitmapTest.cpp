// P2.4 bitmap qualification. Build twice: native, and P24_LEGACY with the
// actual frozen source/Dib.cpp plus static MFC. The reference never includes
// the candidate header. Both emit the same common pixel/state byte stream.
// SPDX-License-Identifier: GPL-2.0-or-later
#ifdef P24_LEGACY
#include "stdafx.h"
#include "Dib.h"
#ifdef min
#undef min
#endif
#ifdef max
#undef max
#endif
CWinApp theApp;
using Subject = CDIB;
#else
#include "P24NativeBitmap.h"
using Subject = jpeg_bitmap::Dib32;
#endif
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

#define CHECK(x) do { if (!(x)) throw std::runtime_error("line " + std::to_string(__LINE__) + ": " + #x); } while (false)

namespace {
static_assert(sizeof(BITMAPINFOHEADER) == 40 && sizeof(RGBQUAD) == 4);
static_assert(std::endian::native == std::endian::little);

template<class Function>
void run_case(const char* name, Function&& test) {
    test();
    std::cout << "PASS " << name << '\n';
}

bool draw(Subject& subject, HDC destination, int x, int y, float scale = 1.0f) {
#ifdef P24_LEGACY
    if (!destination) return subject.CopyDIB(nullptr, x, y, scale);
    CDC borrowed;
    CHECK(borrowed.Attach(destination));
    const bool result = subject.CopyDIB(&borrowed, x, y, scale);
    const HDC detached = borrowed.Detach();
    CHECK(detached == destination);
    return result;
#else
    return subject.CopyDIB(destination, x, y, scale);
#endif
}

BITMAPINFOHEADER header(const Subject& subject) {
    const auto* pixels = static_cast<const BYTE*>(subject.GetDIBBitArray());
    CHECK(pixels != nullptr);
    BITMAPINFOHEADER result{};
    // This is the legacy 32-bpp packed-DIB layout, checked against known fields.
    std::memcpy(&result, pixels - sizeof(result), sizeof(result));
    return result;
}

std::size_t pixel_bytes(unsigned width, unsigned height) {
    return static_cast<std::size_t>(width) * height * 4;
}

class Records final {
    std::ofstream file_;
    unsigned records_ = 0;
public:
    explicit Records(const std::filesystem::path& path) : file_(path, std::ios::binary) {
        CHECK(file_.good());
        constexpr char magic[8] = {'P', '2', '4', 'D', 'I', 'B', '\0', '\1'};
        file_.write(magic, sizeof(magic));
    }
    void u32(std::uint32_t value) {
        const std::array<char, 4> bytes{static_cast<char>(value & 255), static_cast<char>((value >> 8) & 255),
            static_cast<char>((value >> 16) & 255), static_cast<char>((value >> 24) & 255)};
        file_.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    }
    // Record format: LE u32 name length, ASCII name, width, height, byte count,
    // then unmodified bytes. A zero name length terminates the stream.
    void add(std::string_view name, unsigned width, unsigned height, const void* data, std::size_t size) {
        CHECK(!name.empty() && name.size() < 1024 && size <= (std::numeric_limits<std::uint32_t>::max)());
        u32(static_cast<std::uint32_t>(name.size()));
        file_.write(name.data(), static_cast<std::streamsize>(name.size()));
        u32(width); u32(height); u32(static_cast<std::uint32_t>(size));
        if (size) file_.write(static_cast<const char*>(data), static_cast<std::streamsize>(size));
        CHECK(file_.good());
        ++records_;
    }
    void add(std::string_view name, unsigned width, unsigned height, const std::vector<BYTE>& data) {
        add(name, width, height, data.data(), data.size());
    }
    void state(std::string_view name, std::span<const std::int32_t> values) {
        std::vector<BYTE> bytes;
        bytes.reserve(values.size() * 4);
        for (auto value : values) {
            const auto n = static_cast<std::uint32_t>(value);
            for (unsigned shift = 0; shift < 32; shift += 8) bytes.push_back(static_cast<BYTE>((n >> shift) & 255));
        }
        add(name, 0, 0, bytes);
    }
    void finish() {
        u32(0); file_.flush(); CHECK(file_.good());
        std::cout << "RECORDS " << records_ << '\n';
    }
};

struct Rgb { BYTE red, green, blue; };
constexpr Rgb background{59, 43, 27};
Rgb color(unsigned x, unsigned y) {
    return {static_cast<BYTE>((x * 37u + y * 19u + 17u) & 255u),
            static_cast<BYTE>((x * 11u + y * 53u + 29u) & 255u),
            static_cast<BYTE>((x * 71u + y * 7u + 43u) & 255u)};
}

void fill(Subject& subject, unsigned width, unsigned height, bool reserved = false) {
    auto* pixels = static_cast<BYTE*>(subject.GetDIBBitArray());
    CHECK(pixels != nullptr);
    for (unsigned y = 0; y < height; ++y) {
        for (unsigned x = 0; x < width; ++x) {
            const auto value = color(x, y);
            const std::size_t offset = (static_cast<std::size_t>(height - y - 1) * width + x) * 4;
            pixels[offset] = value.blue; pixels[offset + 1] = value.green; pixels[offset + 2] = value.red;
            pixels[offset + 3] = reserved ? static_cast<BYTE>((x * 13u + y * 5u + 91u) & 255u) : 0;
        }
    }
}

struct OwnedDc final {
    HDC value = nullptr;
    ~OwnedDc() { if (value) DeleteDC(value); }
};
struct OwnedBitmap final {
    HBITMAP value = nullptr;
    ~OwnedBitmap() { if (value) DeleteObject(value); }
};
struct SelectedBitmap final {
    HDC dc = nullptr;
    HGDIOBJ previous = nullptr;
    ~SelectedBitmap() { if (dc && previous && previous != HGDI_ERROR) SelectObject(dc, previous); }
};

class Target final {
    OwnedDc dc_;
    OwnedBitmap bitmap_;
    SelectedBitmap selected_;
    BYTE* pixels_ = nullptr;
    unsigned width_, height_;
public:
    Target(unsigned width, unsigned height) : width_(width), height_(height) {
        CHECK(width > 0 && height > 0 && width < 4096 && height < 4096);
        dc_.value = CreateCompatibleDC(nullptr);
        CHECK(dc_.value != nullptr);
        BITMAPINFO info{};
        info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        info.bmiHeader.biWidth = static_cast<LONG>(width);
        info.bmiHeader.biHeight = -static_cast<LONG>(height);
        info.bmiHeader.biPlanes = 1; info.bmiHeader.biBitCount = 32;
        info.bmiHeader.biCompression = BI_RGB;
        void* data = nullptr;
        bitmap_.value = CreateDIBSection(dc_.value, &info, DIB_RGB_COLORS, &data, nullptr, 0);
        CHECK(bitmap_.value != nullptr && data != nullptr);
        pixels_ = static_cast<BYTE*>(data);
        selected_.dc = dc_.value;
        selected_.previous = SelectObject(dc_.value, bitmap_.value);
        CHECK(selected_.previous != nullptr && selected_.previous != HGDI_ERROR);
        clear();
    }
    ~Target() = default;
    Target(const Target&) = delete;
    Target& operator=(const Target&) = delete;
    HDC dc() const noexcept { return dc_.value; }
    HBITMAP bitmap() const noexcept { return bitmap_.value; }
    unsigned width() const noexcept { return width_; }
    unsigned height() const noexcept { return height_; }
    void clear() {
        CHECK(GdiFlush());
        for (std::size_t offset = 0; offset < pixel_bytes(width_, height_); offset += 4) {
            pixels_[offset] = background.blue; pixels_[offset + 1] = background.green;
            pixels_[offset + 2] = background.red; pixels_[offset + 3] = 213;
        }
    }
    std::vector<BYTE> snapshot() const {
        CHECK(GdiFlush());
        return std::vector<BYTE>(pixels_, pixels_ + pixel_bytes(width_, height_));
    }
};

void expect_rgb(const std::vector<BYTE>& pixels, unsigned width, unsigned x, unsigned y, Rgb expected) {
    const std::size_t offset = (static_cast<std::size_t>(y) * width + x) * 4;
    CHECK(offset + 3 < pixels.size());
    CHECK(pixels[offset] == expected.blue && pixels[offset + 1] == expected.green && pixels[offset + 2] == expected.red);
}

void verify_rectangle(const Target& target, const std::vector<BYTE>& pixels,
                      int x, int y, unsigned source_width, unsigned source_height, unsigned scale) {
    CHECK(scale > 0);
    for (unsigned row = 0; row < target.height(); ++row) {
        for (unsigned column = 0; column < target.width(); ++column) {
            const int local_x = static_cast<int>(column) - x, local_y = static_cast<int>(row) - y;
            const bool inside = local_x >= 0 && local_y >= 0 &&
                static_cast<unsigned>(local_x) < source_width * scale && static_cast<unsigned>(local_y) < source_height * scale;
            const auto expected = inside ? color(static_cast<unsigned>(local_x) / scale, static_cast<unsigned>(local_y) / scale) : background;
            expect_rgb(pixels, target.width(), column, row, expected);
        }
    }
}

std::array<std::int32_t, 10> dc_state(HDC dc) {
    POINT window{}, viewport{};
    SIZE window_size{}, viewport_size{};
    CHECK(GetWindowOrgEx(dc, &window) && GetViewportOrgEx(dc, &viewport));
    CHECK(GetWindowExtEx(dc, &window_size) && GetViewportExtEx(dc, &viewport_size));
    return {GetMapMode(dc), GetStretchBltMode(dc), window.x, window.y, viewport.x, viewport.y,
        window_size.cx, window_size.cy, viewport_size.cx, viewport_size.cy};
}

void common(const std::filesystem::path& output) {
    Records records(output);
    run_case("empty_reset_and_null_dc", [&] {
        Subject subject; Target target(9, 7);
        CHECK(subject.GetDIBBitArray() == nullptr && subject.GetDIBCols() == 0);
        const auto before = target.snapshot(); const auto state = dc_state(target.dc());
        CHECK(!draw(subject, target.dc(), 0, 0));
        CHECK(target.snapshot() == before && dc_state(target.dc()) == state);
        subject.Kill(); subject.Kill(); CHECK(subject.GetDIBBitArray() == nullptr);
        CHECK(subject.CreateDIB(3, 5, 32)); CHECK(!draw(subject, nullptr, 0, 0));
        subject.Kill(); CHECK(subject.GetDIBBitArray() == nullptr);
        records.add("empty-target", target.width(), target.height(), before);
    });
    run_case("zeroed_header_and_layout", [&] {
        const std::array<std::array<unsigned, 2>, 7> dimensions{{{1, 1}, {1, 7}, {7, 1}, {3, 5}, {17, 9}, {128, 90}, {512, 30}}};
        for (auto size : dimensions) {
            Subject subject; CHECK(subject.CreateDIB(size[0], size[1], 32));
            CHECK(subject.GetDIBCols() == 0);
            const auto info = header(subject);
            BITMAPINFOHEADER expected{};
            expected.biSize = sizeof(expected); expected.biWidth = static_cast<LONG>(size[0]);
            expected.biHeight = static_cast<LONG>(size[1]); expected.biPlanes = 1; expected.biBitCount = 32;
            expected.biCompression = BI_RGB; expected.biXPelsPerMeter = 1000; expected.biYPelsPerMeter = 1000;
            CHECK(std::memcmp(&info, &expected, sizeof(info)) == 0);
            const auto* pixels = static_cast<const BYTE*>(subject.GetDIBBitArray());
            CHECK(std::all_of(pixels, pixels + pixel_bytes(size[0], size[1]) + 8, [](BYTE value) { return value == 0; }));
            records.add("zero-" + std::to_string(size[0]) + "x" + std::to_string(size[1]), size[0], size[1],
                pixels - sizeof(BITMAPINFOHEADER), sizeof(BITMAPINFOHEADER) + pixel_bytes(size[0], size[1]) + 8);
        }
    });
    run_case("existing_create_preserves_buffer", [&] {
        Subject subject; CHECK(subject.CreateDIB(17, 9, 32)); fill(subject, 17, 9, true);
        const auto* original = static_cast<const BYTE*>(subject.GetDIBBitArray());
        const std::vector<BYTE> expected(original, original + pixel_bytes(17, 9));
        CHECK(!subject.CreateDIB(2, 2, 32) && subject.GetDIBBitArray() == original);
        CHECK(std::equal(expected.begin(), expected.end(), original));
        records.add("source-bgrx-bottom-up", 17, 9, expected);
        subject.Kill(); CHECK(subject.CreateDIB(2, 2, 32));
        const auto* fresh = static_cast<const BYTE*>(subject.GetDIBBitArray());
        CHECK(std::all_of(fresh, fresh + pixel_bytes(2, 2), [](BYTE value) { return value == 0; }));
    });
    run_case("zero_and_over_budget_rejected", [] {
        for (auto size : std::array<std::array<DWORD, 2>, 5>{{{0, 1}, {1, 0}, {16384, 8192}, {134217717, 1}, {1, 134217717}}}) {
            Subject subject; CHECK(!subject.CreateDIB(size[0], size[1], 32));
            CHECK(subject.GetDIBBitArray() == nullptr);
        }
    });
    run_case("export_rgb8_and_rgb16_bytes", [&] {
        constexpr unsigned width = 17, height = 9;
        Subject subject; CHECK(subject.CreateDIB(width, height, 32)); fill(subject, width, height, true);
        const auto* pixels = static_cast<const BYTE*>(subject.GetDIBBitArray());
        std::vector<BYTE> rgb8(width * height * 3);
        std::vector<std::uint16_t> rgb16(width * height * 3);
        for (unsigned y = 0; y < height; ++y) {
            for (unsigned x = 0; x < width; ++x) {
                const std::size_t source = (static_cast<std::size_t>(height - y - 1) * width + x) * 4;
                const std::size_t destination = (static_cast<std::size_t>(y) * width + x) * 3;
                const auto expected = color(x, y);
                for (unsigned channel = 0; channel < 3; ++channel) {
                    const BYTE value = pixels[source + 2 - channel];
                    rgb8[destination + channel] = value;
                    rgb16[destination + channel] = std::byteswap(static_cast<std::uint16_t>(static_cast<unsigned>(value) << 8));
                }
                CHECK(rgb8[destination] == expected.red && rgb8[destination + 1] == expected.green && rgb8[destination + 2] == expected.blue);
                const auto* bytes = reinterpret_cast<const BYTE*>(rgb16.data()) + destination * 2;
                CHECK(bytes[0] == expected.red && bytes[1] == 0 && bytes[2] == expected.green && bytes[3] == 0 && bytes[4] == expected.blue && bytes[5] == 0);
            }
        }
        records.add("export-rgb8-top-down", width, height, rgb8);
        records.add("export-rgb16-big-endian-top-down", width, height, rgb16.data(), rgb16.size() * sizeof(std::uint16_t));
    });
    run_case("draw_orientation_and_integer_zoom", [&] {
        Subject subject; CHECK(subject.CreateDIB(5, 3, 32)); fill(subject, 5, 3);
        for (unsigned scale : {1u, 2u, 3u, 4u, 8u}) {
            Target target(5 * scale + 6, 3 * scale + 5);
            CHECK(draw(subject, target.dc(), 3, 2, static_cast<float>(scale)));
            const auto pixels = target.snapshot(); verify_rectangle(target, pixels, 3, 2, 5, 3, scale);
            records.add("integer-zoom-" + std::to_string(scale), target.width(), target.height(), pixels);
        }
    });
    run_case("draw_all_nine_ui_zoom_levels", [&] {
        constexpr unsigned width = 17, height = 9;
        Subject subject; CHECK(subject.CreateDIB(width, height, 32)); fill(subject, width, height);
        constexpr std::array<float, 9> scales{0.125f, 0.25f, 0.5f, 1.0f, 1.5f, 2.0f, 3.0f, 4.0f, 8.0f};
        for (std::size_t i = 0; i < scales.size(); ++i) {
            Target target(160, 88);
            CHECK(draw(subject, target.dc(), 5, 7, scales[i]));
            const auto pixels = target.snapshot();
            const unsigned drawn_width = static_cast<unsigned>(width * scales[i]);
            const unsigned drawn_height = static_cast<unsigned>(height * scales[i]);
            for (unsigned y = 0; y < target.height(); ++y) {
                for (unsigned x = 0; x < target.width(); ++x) {
                    if (x < 5 || y < 7 || x >= 5 + drawn_width || y >= 7 + drawn_height) expect_rgb(pixels, target.width(), x, y, background);
                }
            }
            // The complete GDI-produced BGRX frame is the legacy parity oracle;
            // no hand-written sampling formula substitutes for its downsampling.
            records.add("ui-zoom-" + std::to_string(i), target.width(), target.height(), pixels);
        }
    });
    run_case("draw_negative_offset", [&] {
        Subject subject; CHECK(subject.CreateDIB(17, 9, 32)); fill(subject, 17, 9);
        Target target(20, 12); CHECK(draw(subject, target.dc(), -4, -2));
        const auto pixels = target.snapshot(); verify_rectangle(target, pixels, -4, -2, 17, 9, 1);
        records.add("negative-offset", target.width(), target.height(), pixels);
    });
    run_case("draw_explicit_clip", [&] {
        Subject subject; CHECK(subject.CreateDIB(17, 9, 32)); fill(subject, 17, 9);
        Target target(20, 14);
        HRGN clip = CreateRectRgn(4, 2, 13, 8); CHECK(clip != nullptr);
        const int selected = SelectClipRgn(target.dc(), clip);
        const BOOL deleted = DeleteObject(clip);
        CHECK(selected != ERROR && deleted);
        CHECK(draw(subject, target.dc(), 2, 1));
        const auto pixels = target.snapshot();
        for (unsigned y = 0; y < target.height(); ++y) {
            for (unsigned x = 0; x < target.width(); ++x) {
                const bool inside = x >= 4 && x < 13 && y >= 2 && y < 8;
                expect_rgb(pixels, target.width(), x, y, inside ? color(x - 2, y - 1) : background);
            }
        }
        records.add("explicit-clip", target.width(), target.height(), pixels);
    });
    run_case("draw_mapping_and_stretch_state", [&] {
        Subject subject; CHECK(subject.CreateDIB(11, 7, 32)); fill(subject, 11, 7);
        Target target(80, 60);
        CHECK(SetMapMode(target.dc(), MM_ANISOTROPIC));
        CHECK(SetWindowExtEx(target.dc(), 7, 11, nullptr) && SetViewportExtEx(target.dc(), 14, 22, nullptr));
        CHECK(SetWindowOrgEx(target.dc(), 2, 3, nullptr) && SetViewportOrgEx(target.dc(), 5, 7, nullptr));
        CHECK(SetStretchBltMode(target.dc(), HALFTONE));
        const auto before = dc_state(target.dc());
        CHECK(draw(subject, target.dc(), 4, 6, 1.5f));
        const auto after = dc_state(target.dc());
        CHECK(after[0] == before[0] && after[1] == COLORONCOLOR);
        CHECK(GetCurrentObject(target.dc(), OBJ_BITMAP) == target.bitmap());
        records.state("dc-before", before); records.state("dc-after", after);
        records.add("mapped-destination", target.width(), target.height(), target.snapshot());
    });
    run_case("reserved_byte_is_not_alpha_blended", [&] {
        Subject zero, varied; CHECK(zero.CreateDIB(17, 9, 32) && varied.CreateDIB(17, 9, 32));
        fill(zero, 17, 9); fill(varied, 17, 9, true);
        Target first(24, 16), second(24, 16);
        CHECK(draw(zero, first.dc(), 2, 3) && draw(varied, second.dc(), 2, 3));
        const auto a = first.snapshot(), b = second.snapshot();
        CHECK(a.size() == b.size());
        for (std::size_t offset = 0; offset < a.size(); offset += 4) {
            CHECK(a[offset] == b[offset] && a[offset + 1] == b[offset + 1] && a[offset + 2] == b[offset + 2]);
        }
        verify_rectangle(first, a, 2, 3, 17, 9, 1);
        records.add("reserved-zero", first.width(), first.height(), a);
        records.add("reserved-varied", second.width(), second.height(), b);
    });
    run_case("subpixel_and_zero_destination_observation", [&] {
        Subject subject; CHECK(subject.CreateDIB(1, 1, 32)); fill(subject, 1, 1);
        unsigned index = 0;
        for (float scale : {0.125f, 0.0f}) {
            Target target(9, 7); const auto before = target.snapshot();
            CHECK(SetStretchBltMode(target.dc(), HALFTONE));
            const bool result = draw(subject, target.dc(), 2, 3, scale);
            CHECK(target.snapshot() == before);
            CHECK(GetMapMode(target.dc()) == MM_TEXT && GetStretchBltMode(target.dc()) == COLORONCOLOR);
            const std::array<std::int32_t, 1> status{result ? 1 : 0};
            // Retain the exact native return observation for the frozen legacy
            // comparison; a clipped/empty draw need not report changed pixels.
            records.state("zero-destination-result-" + std::to_string(index), status);
            records.add("zero-destination-" + std::to_string(index), target.width(), target.height(), before);
            ++index;
        }
    });
    run_case("histogram_extent_rendering", [&] {
        for (auto size : std::array<std::array<unsigned, 2>, 2>{{{128, 90}, {512, 30}}}) {
            Subject subject; CHECK(subject.CreateDIB(size[0], size[1], 32)); fill(subject, size[0], size[1]);
            Target target(size[0] + 7, size[1] + 5); CHECK(draw(subject, target.dc(), 3, 2));
            const auto pixels = target.snapshot(); verify_rectangle(target, pixels, 3, 2, size[0], size[1], 1);
            records.add("histogram-" + std::to_string(size[0]) + "x" + std::to_string(size[1]), target.width(), target.height(), pixels);
        }
    });
    run_case("borrowed_dc_and_selected_bitmap_survive", [&] {
        Target target(12, 10);
        {
            Subject subject; CHECK(subject.CreateDIB(5, 3, 32)); fill(subject, 5, 3);
            CHECK(draw(subject, target.dc(), 3, 2)); subject.Kill();
        }
        CHECK(GetObjectType(target.dc()) == OBJ_MEMDC && GetCurrentObject(target.dc(), OBJ_BITMAP) == target.bitmap());
        CHECK(SetPixel(target.dc(), 0, 0, RGB(11, 22, 33)) != CLR_INVALID);
        CHECK(GetPixel(target.dc(), 0, 0) == RGB(11, 22, 33));
        records.add("borrowed-dc-final", target.width(), target.height(), target.snapshot());
    });
    records.finish();
    std::cout << "PASS bitmap_common\n";
}

#ifndef P24_LEGACY
void native_only() {
    using Dib = jpeg_bitmap::Dib32;
    using Layout = jpeg_bitmap::Layout32;
    static_assert(!std::is_copy_constructible_v<Dib> && !std::is_copy_assignable_v<Dib>);
    static_assert(std::is_nothrow_move_constructible_v<Dib> && std::is_nothrow_move_assignable_v<Dib>);
    run_case("native_layout_exact_cap", [] {
        for (auto size : std::array<std::array<DWORD, 2>, 6>{{{1, 1}, {3, 5}, {128, 90}, {512, 30}, {134217716, 1}, {1, 134217716}}}) {
            Layout layout;
            CHECK(Dib::Describe(size[0], size[1], 32, layout));
            const std::uint64_t expected_pixels = static_cast<std::uint64_t>(size[0]) * size[1] * 4;
            CHECK(layout.stride == static_cast<std::uint64_t>(size[0]) * 4);
            CHECK(layout.pixel_bytes == expected_pixels && layout.allocation_bytes == expected_pixels + 48);
            CHECK(layout.allocation_bytes <= 536870912);
        }
        Layout exact; CHECK(Dib::Describe(134217716, 1, 32, exact) && exact.allocation_bytes == 536870912);
    });
    run_case("native_layout_rejects_overflow", [] {
        const std::array<std::array<DWORD, 2>, 9> invalid{{{0, 1}, {1, 0}, {16384, 8192},
            {134217717, 1}, {1, 134217717}, {0xffffffffu, 0xffffffffu}, {0xffffffffu, 1}, {1, 0xffffffffu}, {0x80000000u, 0x80000000u}}};
        for (auto size : invalid) {
            Layout layout{17, 19, 23};
            CHECK(!Dib::Describe(size[0], size[1], 32, layout));
            CHECK(layout.stride == 17 && layout.pixel_bytes == 19 && layout.allocation_bytes == 23);
            Dib subject; CHECK(!subject.CreateDIB(size[0], size[1], 32) && subject.GetDIBBitArray() == nullptr);
        }
    });
    run_case("native_unsupported_depths_rejected", [] {
        for (unsigned short bits : std::array<unsigned short, 9>{0, 1, 4, 8, 16, 24, 33, 64, 65535}) {
            Layout layout{17, 19, 23}; Dib subject;
            CHECK(!Dib::Describe(3, 5, bits, layout) && !subject.CreateDIB(3, 5, bits));
            CHECK(layout.stride == 17 && layout.pixel_bytes == 19 && layout.allocation_bytes == 23);
            CHECK(subject.GetDIBBitArray() == nullptr);
        }
    });
    run_case("native_move_and_reset_ownership", [] {
        Dib first; CHECK(first.CreateDIB(17, 9, 32)); fill(first, 17, 9, true);
        const auto* pointer = static_cast<const BYTE*>(first.GetDIBBitArray());
        const std::vector<BYTE> expected(pointer, pointer + pixel_bytes(17, 9));
        Dib moved(std::move(first)); CHECK(first.GetDIBBitArray() == nullptr && moved.GetDIBBitArray() == pointer);
        Dib replacement; CHECK(replacement.CreateDIB(2, 2, 32)); replacement = std::move(moved);
        CHECK(moved.GetDIBBitArray() == nullptr && replacement.GetDIBBitArray() == pointer);
        CHECK(std::equal(expected.begin(), expected.end(), pointer));
        replacement.Kill(); replacement.Kill(); CHECK(replacement.GetDIBBitArray() == nullptr);
        CHECK(first.CreateDIB(3, 5, 32) && moved.CreateDIB(1, 1, 32));
    });
    run_case("native_invalid_scale_no_mutation", [] {
        Dib subject; CHECK(subject.CreateDIB(17, 9, 32)); fill(subject, 17, 9);
        Target target(40, 32); CHECK(SetMapMode(target.dc(), MM_ANISOTROPIC));
        CHECK(SetStretchBltMode(target.dc(), BLACKONWHITE));
        const auto before = target.snapshot(); const auto state = dc_state(target.dc());
        const std::array<float, 6> invalid{(std::numeric_limits<float>::quiet_NaN)(),
            (std::numeric_limits<float>::infinity)(), -(std::numeric_limits<float>::infinity)(),
            -1.0f, (std::numeric_limits<float>::max)(), static_cast<float>((std::numeric_limits<int>::max)())};
        for (float scale : invalid) {
            CHECK(!subject.CopyDIB(target.dc(), 0, 0, scale));
            CHECK(target.snapshot() == before && dc_state(target.dc()) == state);
            CHECK(GetCurrentObject(target.dc(), OBJ_BITMAP) == target.bitmap());
        }
    });
    run_case("native_repeated_gdi_lifetime", [] {
        auto cycle = [] {
            Dib subject; CHECK(subject.CreateDIB(17, 9, 32)); fill(subject, 17, 9);
            Target target(40, 24); CHECK(subject.CopyDIB(target.dc(), 2, 3));
            const auto pixels = target.snapshot(); verify_rectangle(target, pixels, 2, 3, 17, 9, 1);
        };
        Target anchor(2, 2);
        cycle();
        const DWORD before = GetGuiResources(GetCurrentProcess(), GR_GDIOBJECTS);
        CHECK(before > 0);
        for (unsigned i = 0; i < 64; ++i) cycle();
        CHECK(GdiFlush());
        const DWORD after = GetGuiResources(GetCurrentProcess(), GR_GDIOBJECTS);
        CHECK(before == after);
    });
    std::cout << "PASS native_bitmap_service\n";
}
#endif
} // namespace

int wmain(int argc, wchar_t** argv) {
    try {
#ifdef P24_LEGACY
        CHECK(AfxWinInit(GetModuleHandleW(nullptr), nullptr, GetCommandLineW(), 0));
#endif
        if (argc == 3 && std::wstring_view(argv[1]) == L"--common") {
            common(std::filesystem::path(argv[2]));
#ifndef P24_LEGACY
        } else if (argc == 2 && std::wstring_view(argv[1]) == L"--native") {
            native_only();
#endif
        } else {
            throw std::runtime_error("usage: BitmapTest.exe --common output.bin | --native (candidate only)");
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
