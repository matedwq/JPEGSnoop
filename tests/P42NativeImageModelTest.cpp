// Independent native preview geometry, title and input-boundary checks.
// Windows image/view parity is a separate real-MFC runtime gate.
#include "../source/native_ui/NativeImageModel.h"

#include <array>
#include <cmath>
#include <cstdio>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {
namespace f = jpegsnoop::forensic;
namespace ui = jpegsnoop::ui;

void Check(bool value, const char* message) {
    if (!value) throw std::runtime_error(message);
}
bool Same(f::Rect value, f::Rect expected) {
    return value.left == expected.left && value.top == expected.top &&
           value.right == expected.right && value.bottom == expected.bottom;
}
bool Same(f::Size value, f::Size expected) { return value.cx == expected.cx && value.cy == expected.cy; }
bool Same(f::Point value, f::Point expected) { return value.x == expected.x && value.y == expected.y; }
bool Same(const ui::PreviewLayout& value, const ui::PreviewLayout& expected) {
    return Same(value.image, expected.image) && Same(value.histogramRgb, expected.histogramRgb) &&
        Same(value.histogramY, expected.histogramY) && Same(value.page, expected.page) &&
        value.imageTitleTop == expected.imageTitleTop && value.rgbTitleTop == expected.rgbTitleTop &&
        value.yTitleTop == expected.yTitleTop && value.imageShown == expected.imageShown &&
        value.rgbShown == expected.rgbShown && value.yShown == expected.yShown;
}
void Pass(const char* name) { std::printf("PASS %s\n", name); }

struct Fixture {
    f::Raster32 image, rgb, y;
    f::PreviewSnapshot snapshot;
    Fixture() {
        Check(image.CreateDIB(24, 16, 32) && rgb.CreateDIB(512, 160, 32) &&
              y.CreateDIB(256, 100, 32), "fixture raster allocation");
        snapshot.image = f::PreviewRaster::Borrow(image);
        snapshot.histogramRgb = f::PreviewRaster::Borrow(rgb);
        snapshot.histogramY = f::PreviewRaster::Borrow(y);
        snapshot.imageBase = {0, 0, 24, 16};
        snapshot.histogramRgbBase = {0, 0, 512, 160};
        snapshot.histogramYBase = {0, 0, 256, 100};
        snapshot.imageReady = true;
        snapshot.imageIsJpeg = true;
        snapshot.histogramRgbReady = snapshot.histogramYReady = true;
        snapshot.validWidth = 17;
        snapshot.validHeight = 13;
        snapshot.mcuWidth = snapshot.mcuHeight = 8;
        snapshot.mcuColumns = 3;
        snapshot.mcuRows = 2;
    }
};

void RasterContracts() {
    f::Raster32 raster;
    const auto absent = f::PreviewRaster::Borrow(raster);
    Check(!absent.Valid() && absent.pixels.empty(), "empty raster must not be borrowed");
    Check(raster.CreateDIB(3, 2, 32), "small raster");
    const auto borrowed = f::PreviewRaster::Borrow(raster);
    Check(borrowed.Valid() && borrowed.pixels.size() == 24 && borrowed.header.width == 3 &&
          borrowed.header.height == 2 && borrowed.pixels.data() == raster.GetDIBBitArray(), "real borrowed raster");
    auto bad = borrowed;
    bad.pixels = bad.pixels.first(23);
    Check(!bad.Valid(), "short backing span");
    bad = borrowed; bad.header.width = -3;
    Check(!bad.Valid(), "negative width");
    bad = borrowed; bad.header.height = -2;
    Check(!bad.Valid(), "top-down raster not admitted");
    bad = borrowed; bad.header.bits = 24;
    Check(!bad.Valid(), "foreign pixel format");
    bad = borrowed; bad.header.width = INT32_MAX; bad.header.height = INT32_MAX;
    Check(!bad.Valid(), "wide multiplication and allocation budget");
    bad = borrowed; bad.header.compression = 1;
    Check(!bad.Valid(), "compressed preview not admitted");
    bad = borrowed; bad.header.colorsUsed = 2;
    Check(!bad.Valid(), "32-bit color table has no fixed BITMAPINFO storage");
    Pass("raster_borrow_and_bounds");
}

void Layouts() {
    ui::PreviewLayout layout;
    Check(ui::MeasurePreview({}, layout) && Same(layout.page, {610, 10}) &&
          !layout.imageShown && !layout.rgbShown && !layout.yShown, "empty page");
    Fixture fixture;
    auto& state = fixture.snapshot;
    const std::array<float, 9> zooms{.125f, .25f, .5f, 1.f, 1.5f, 2.f, 3.f, 4.f, 8.f};
    const std::array<f::Size, 9> sizes{{{3, 2}, {6, 4}, {12, 8}, {24, 16}, {36, 24},
                                      {48, 32}, {72, 48}, {96, 64}, {192, 128}}};
    for (std::size_t i = 0; i < zooms.size(); ++i) {
        state.zoom = zooms[i];
        Check(ui::MeasurePreview(state, layout), "valid zoom layout");
        Check(Same(layout.image, {10, 30, 10 + sizes[i].cx, 30 + sizes[i].cy}) &&
              Same(layout.page, {610, 40 + sizes[i].cy}) && layout.imageTitleTop == 10 &&
              layout.imageShown && !layout.rgbShown && !layout.yShown, "known zoom geometry");
    }
    // A width below eight pixels really becomes zero at 12.5%. The original
    // code still reserves its title and frame; it does not round up to one.
    state.imageBase = {0, 0, 7, 7}; state.zoom = .125f;
    Check(ui::MeasurePreview(state, layout) && Same(layout.image, {10, 30, 10, 30}) &&
          Same(layout.page, {610, 40}), "zero-size scaled geometry");
    state.imageBase = {0, 0, 24, 16}; state.zoom = 1.5f;
    state.histogramsEnabled = true;
    Check(ui::MeasurePreview(state, layout) && Same(layout.image, {10, 30, 46, 54}) &&
          Same(layout.histogramRgb, {10, 84, 522, 244}) && Same(layout.histogramY, {10, 274, 266, 374}) &&
          Same(layout.page, {610, 384}) && layout.rgbTitleTop == 64 && layout.yTitleTop == 254,
          "image and both histogram layout");
    state.imageReady = false;
    Check(ui::MeasurePreview(state, layout) && Same(layout.histogramRgb, {10, 30, 522, 190}) &&
          Same(layout.histogramY, {10, 220, 266, 320}) && Same(layout.page, {610, 330}) &&
          !layout.imageShown && layout.rgbShown && layout.yShown, "histograms without image");
    state.histogramRgbReady = false;
    Check(ui::MeasurePreview(state, layout) && Same(layout.histogramY, {10, 30, 266, 130}) &&
          Same(layout.page, {610, 140}), "single histogram layout");
    state.histogramYBase = {0, 0, 1200, 100};
    Check(ui::MeasurePreview(state, layout) && layout.page.cx == 610, "histograms never widen original page");
    Pass("known_layouts_and_zoom_truncation");
}

void Titles() {
    f::PreviewSnapshot state;
    state.imageIsJpeg = true;
    const std::array<const wchar_t*, 8> modes{L"RGB", L"YCC", L"R", L"G", L"B", L"Y", L"Cb", L"Cr"};
    for (std::size_t i = 0; i < modes.size(); ++i) {
        state.mode = static_cast<std::uint32_t>(i + 1);
        Check(ui::PreviewTitle(state) == std::wstring(L"Image (") + modes[i] + L", DC+AC) @ 12.5% (1/8)",
              "known channel title");
    }
    state.decodeAc = false; state.mode = 99;
    Check(ui::PreviewTitle(state) == L"Image (???, DC) @ 12.5% (1/8)", "unknown channel title");
    state.imageIsJpeg = false;
    const std::array<const wchar_t*, 9> titles{
        L"Image @ 12.5% (1/8)", L"Image @ 25% (1/4)", L"Image @ 50% (1/2)", L"Image @ 100% (1:1)",
        L"Image @ 150% (3:2)", L"Image @ 200% (2:1)", L"Image @ 300% (3:1)",
        L"Image @ 400% (4:1)", L"Image @ 800% (8:1)"};
    for (std::size_t i = 0; i < titles.size(); ++i) {
        state.zoomMode = static_cast<std::uint32_t>(i + 1);
        Check(ui::PreviewTitle(state) == titles[i], "known non-JPEG zoom title");
    }
    state.zoomMode = 0;
    Check(ui::PreviewTitle(state) == L"Image", "unknown zoom suffix");
    Pass("complete_channel_and_zoom_titles");
}

void Rejections() {
    Fixture fixture;
    ui::PreviewLayout good;
    Check(ui::MeasurePreview(fixture.snapshot, good), "initial valid layout");
    auto reject = [&](f::PreviewSnapshot bad) {
        auto unchanged = good;
        Check(!ui::MeasurePreview(bad, unchanged) && Same(unchanged, good), "transactional invalid geometry");
    };
    for (const auto zoom : {0.f, -1.f, (std::numeric_limits<float>::infinity)(),
                           (std::numeric_limits<float>::quiet_NaN)(), 1.e30f}) {
        auto bad = fixture.snapshot; bad.zoom = zoom; reject(bad);
    }
    auto bad = fixture.snapshot; bad.imageBase.right = -1; reject(bad);
    bad = fixture.snapshot; bad.imageBase.right = INT32_MAX; bad.zoom = 1.f; reject(bad);
    bad = fixture.snapshot; bad.image.pixels = {}; reject(bad);
    bad = fixture.snapshot; bad.histogramsEnabled = true; bad.histogramRgbBase = {0, 0, 512, INT32_MAX}; reject(bad);
    bad = fixture.snapshot; bad.histogramsEnabled = true; bad.histogramYBase = {100, 0, 99, 100}; reject(bad);
    // Unavailable/disabled sections need no otherwise uninitialized bitmap.
    bad = {}; bad.zoom = (std::numeric_limits<float>::quiet_NaN)();
    ui::PreviewLayout empty;
    Check(ui::MeasurePreview(bad, empty) && Same(empty.page, {610, 10}), "disabled invalid data never inspected");
    Pass("invalid_layout_is_atomic");
}

void HitTests() {
    Fixture fixture;
    auto& state = fixture.snapshot;
    state.zoom = 1.5f;
    ui::PreviewLayout layout;
    Check(ui::MeasurePreview(state, layout), "hit-test layout");
    f::Point pixel{999, 999};
    Check(ui::HitPreview(state, layout, {10, 30}, {}, pixel) && Same(pixel, {0, 0}), "top-left pixel");
    Check(ui::HitPreview(state, layout, {45, 53}, {}, pixel) && Same(pixel, {23, 15}), "last scaled pixel");
    Check(ui::HitPreview(state, layout, {12, 35}, {7, 4}, pixel) && Same(pixel, {6, 6}), "scrolled pixel");
    for (const auto point : {f::Point{9, 30}, f::Point{10, 29}, f::Point{46, 30}, f::Point{10, 54}}) {
        pixel = {999, 999};
        Check(!ui::HitPreview(state, layout, point, {}, pixel) && Same(pixel, {}), "outside resets output");
    }
    state.imageIsJpeg = false;
    Check(!ui::HitPreview(state, layout, {10, 30}, {}, pixel), "PSD has no JPEG MCU map");
    state.imageIsJpeg = true; state.imageReady = false;
    Check(!ui::HitPreview(state, layout, {10, 30}, {}, pixel), "old layout cannot make unavailable image ready");
    state.imageReady = true;
    Check(!ui::HitPreview(state, layout, {INT32_MAX, INT32_MIN}, {INT32_MAX, INT32_MIN}, pixel), "wide point addition");
    layout.image = {INT32_MIN, INT32_MIN, INT32_MAX, INT32_MAX};
    Check(!ui::HitPreview(state, layout, {INT32_MAX, INT32_MAX}, {}, pixel), "wide malformed rectangle subtraction");
    layout.image = {0, 0, 1000, 1000};
    Check(!ui::HitPreview(state, layout, {900, 900}, {}, pixel), "stale enlarged layout cannot escape raster");
    Pass("hit_testing_scrolling_and_stale_bounds");
}

void Scrolls() {
    ui::ImageScrollMetrics scroll;
    Check(Same(scroll.total, {500, 200}) && Same(scroll.page, {50, 20}) && Same(scroll.line, {5, 2}),
          "original initial scroll sizes");
    scroll.SetTotal({1039, 789});
    Check(Same(scroll.page, {103, 78}) && Same(scroll.line, {10, 7}), "MFC default page and line truncation");
    Check(Same(scroll.Clamp({INT32_MAX, INT32_MAX}, {700, 500}), {339, 289}), "maximum scroll extent");
    Check(Same(scroll.Clamp({-50, -50}, {700, 500}), {}), "minimum scroll extent");
    Check(Same(scroll.Clamp({50, 50}, {2000, 2000}), {}), "larger client removes scroll offset");
    scroll.SetTotal({INT32_MAX, INT32_MAX});
    Check(Same(scroll.Clamp({INT32_MAX, INT32_MAX}, {0, 0}), {INT32_MAX, INT32_MAX}), "maximum bounded total");
    scroll.SetTotal({-1, -1});
    Check(Same(scroll.total, {}) && Same(scroll.page, {}) && Same(scroll.line, {}) &&
          Same(scroll.Clamp({INT32_MAX, INT32_MAX}, {INT32_MIN, INT32_MIN}), {}), "invalid negative extents");
    Pass("scroll_sizes_and_bounds");
}
} // namespace

int main() {
    try {
        RasterContracts(); Layouts(); Titles(); Rejections(); HitTests(); Scrolls();
        Pass("native_image_model");
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL %s\n", error.what());
        return 1;
    }
}
