// Plain decoder coordinates, independent of a window system. GPL-2.0-or-later.
#pragma once
#include <cstdint>

namespace jpegsnoop::forensic {
struct Point {
    std::int32_t x = 0, y = 0;
    Point() = default;
    Point(std::int32_t xValue, std::int32_t yValue) : x(xValue), y(yValue) {}
};
struct Size {
    std::int32_t cx = 0, cy = 0;
    Size() = default;
    Size(std::int32_t xValue, std::int32_t yValue) : cx(xValue), cy(yValue) {}
};
struct Rect {
    std::int32_t left = 0, top = 0, right = 0, bottom = 0;
    Rect() = default;
    Rect(std::int32_t l, std::int32_t t, std::int32_t r, std::int32_t b)
        : left(l), top(t), right(r), bottom(b) {}
    Rect(Point p, Size s) : left(p.x), top(p.y), right(p.x + s.cx), bottom(p.y + s.cy) {}
    std::int32_t Width() const noexcept { return right - left; }
    std::int32_t Height() const noexcept { return bottom - top; }
    void SetRect(std::int32_t l, std::int32_t t, std::int32_t r, std::int32_t b) noexcept {
        left = l; top = t; right = r; bottom = b;
    }
    void OffsetRect(std::int32_t x, std::int32_t y) noexcept {
        left += x; right += x; top += y; bottom += y;
    }
    void InflateRect(std::int32_t l, std::int32_t t, std::int32_t r, std::int32_t b) noexcept {
        left -= l; top -= t; right += r; bottom += b;
    }
};
} // namespace jpegsnoop::forensic
