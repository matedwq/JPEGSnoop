// JPEGsnoop native parser cache, derived from WindowBuf. GPL-2.0-or-later.
// Original WindowBuf: Copyright (C) 2017 Calvin Hass.
#pragma once

#include "RandomAccess.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <ctime>
#include <memory>
#include <stop_token>
#include <string>
#include <vector>

namespace jpegsnoop::core {

class AnalysisLog;

enum class WindowIssue {
    none, unbound, invalid_view, view_too_large, out_of_range,
    read_failed, short_read, invalid_word_size, invalid_search,
    overlay_limit, overlay_length, overlay_range, cancelled
};

struct WindowProgress {
    std::uint32_t position = 0;
    std::uint32_t total = 0;
    bool done = false;
};

// Borrowed, synchronous callbacks. Host exceptions propagate to its boundary.
// progress replaces the old optional CStatusBar and disables the scan shortcut,
// preserving the original interactive search path. No callback opens UI here.
struct WindowCallbacks {
    void* context = nullptr;
    void (*progress)(void*, WindowProgress) = nullptr;
    void (*diagnostic)(void*, WindowIssue) = nullptr;
};

struct WindowOverlay {
    bool enabled = false;
    std::uint32_t start = 0;
    std::uint32_t length = 0;
    std::array<std::uint8_t, 500> data{};
    std::uint32_t mcuX = 0;
    std::uint32_t mcuY = 0;
    std::uint32_t deletedMcus = 0;
    std::uint32_t insertedMcus = 0;
    int dcY = 0;
    int dcCb = 0;
    int dcCr = 0;
};

class NativeWindow final {
public:
    using Offset = std::uint32_t;
    static constexpr std::size_t WindowBytes = 131072;
    static constexpr Offset ReverseBytes = 16384;
    static constexpr std::size_t MaximumOverlays = 500;
    static constexpr std::uint32_t OverlayStorage = 500;
    // The original accepts length < 500, not <= 500.
    static constexpr std::uint32_t MaximumOverlayBytes = 499;
    static constexpr unsigned MaximumString = 255;

    NativeWindow();
    ~NativeWindow() = default;
    NativeWindow(const NativeWindow&) = delete;
    NativeWindow& operator=(const NativeWindow&) = delete;

    // Parser offsets stay 32-bit, relative to a checked 64-bit physical view.
    // Failure preserves the previous binding/cache. A successful rebind clears
    // the cache, but retains explicitly installed overlays like the old class.
    // The reader must outlive this window and remain open while it is bound.
    bool Bind(RandomAccessReader& reader, ByteRange view);
    bool BufFileSet(RandomAccessReader* reader);
    void BufFileUnset() noexcept;
    bool IsBound() const noexcept { return reader_ != nullptr; }
    ByteRange PhysicalRange() const noexcept { return view_; }
    Offset GetPosEof() const noexcept { return eof_; }
    bool GetBufOk() const noexcept { return good_; }
    WindowIssue LastIssue() const noexcept { return issue_; }
    void SetCallbacks(WindowCallbacks callbacks) noexcept { callbacks_ = callbacks; }
    void SetStopToken(std::stop_token token) noexcept { stop_ = token; }

    void BufLoadWindow(Offset position);
    std::uint8_t Buf(Offset offset, bool clean = false);
    std::uint32_t BufX(Offset offset, unsigned size, bool byteSwap = false);
    std::uint8_t BufRdAdv1(Offset& offset, bool byteSwap);
    std::uint16_t BufRdAdv2(Offset& offset, bool byteSwap);
    std::uint32_t BufRdAdv4(Offset& offset, bool byteSwap);
    bool BufReadCachedBE16(Offset offset, unsigned& value) const;
    Offset BufSkipNonFF(Offset offset);
    void ResetSignatureSearchStats() noexcept { skipped_ = 0; }
    std::uint64_t GetSignatureSkipBytes() const noexcept { return skipped_; }

    // Permissive parser fallback returns zero for unavailable bytes. BufX is
    // clean and ignores overlays, exactly like the original word accessor.
    void BufReadExportSpan(Offset offset, std::uint8_t* out,
                           Offset length, bool clean = false);
    // Publication boundary: no zero-filled EOF fallback. Rejects a short/error
    // refill and requires every requested byte inside the bound physical view.
    // On failure the caller must discard any already copied prefix.
    bool BufReadExportSpanChecked(Offset offset, std::uint8_t* out,
                                  Offset length, bool clean = false);

    std::wstring BufReadStr(Offset position);
    std::wstring BufReadStrn(Offset position, unsigned length);
    // Compatibility: low-byte reader includes its NUL terminator in the value.
    std::wstring BufReadUniStr(Offset position);
    // Reads all requested LE UTF-16 units (max 255), returns before first NUL.
    // Units are preserved even when wchar_t is 32 bits on a portable test host.
    std::wstring BufReadUniStr2(Offset position, unsigned length);

    bool BufSearch(Offset start, unsigned value, unsigned length,
                   bool forward, Offset& found);
    bool BufSearchX(Offset start, const std::uint8_t* pattern, unsigned length,
                    bool forward, Offset& found);

    bool OverlayAlloc(unsigned index);
    // Appends; requestedIndex was ignored by the original implementation.
    bool OverlayInstall(unsigned requestedIndex, const std::uint8_t* data,
                        unsigned length, unsigned begin, unsigned mcuX,
                        unsigned mcuY, unsigned deletedMcus, unsigned insertedMcus,
                        int dcY, int dcCb, int dcCr);
    void OverlayRemove() noexcept;
    void OverlayRemoveAll() noexcept;
    bool OverlayGet(unsigned index, std::uint8_t*& data,
                    unsigned& length, unsigned& begin) noexcept;
    const WindowOverlay* OverlayInfo(unsigned index) const noexcept;
    unsigned OverlayGetNum() const noexcept { return overlayCount_; }
    void ReportOverlays(AnalysisLog* log) const;

private:
    bool Contains(Offset offset, std::size_t length = 1) const noexcept;
    void Issue(WindowIssue issue);
    bool Cancelled();
    std::uint8_t RelativeByte(std::uint64_t offset, bool clean = false);
    void Progress(Offset position, std::clock_t& last);

    RandomAccessReader* reader_ = nullptr;
    ByteRange view_{};
    Offset eof_ = 0;
    std::vector<std::uint8_t> cache_;
    Offset windowStart_ = 0;
    std::size_t windowLength_ = 0;
    bool good_ = false;
    bool completeRead_ = false;
    WindowIssue issue_ = WindowIssue::none;
    std::array<std::unique_ptr<WindowOverlay>, MaximumOverlays> overlays_{};
    unsigned overlayCount_ = 0;
    unsigned allocated_ = 0;
    WindowCallbacks callbacks_{};
    std::stop_token stop_{};
    std::uint64_t skipped_ = 0;
};

} // namespace jpegsnoop::core
