// JPEGsnoop native parser cache, derived from WindowBuf. GPL-2.0-or-later.
// Original WindowBuf: Copyright (C) 2017 Calvin Hass.
#include "ByteWindow.h"
#include "AnalysisLog.h"
#include "../LegacyExportSpan.h"
#include "../LegacyScanFast.h"

#include <algorithm>
#include <cctype>
#include <cwchar>
#include <limits>
#include <stdexcept>

namespace jpegsnoop::core {

NativeWindow::NativeWindow() : cache_(WindowBytes) {}

void NativeWindow::Issue(WindowIssue issue) {
    issue_ = issue;
    if (callbacks_.diagnostic) callbacks_.diagnostic(callbacks_.context, issue);
}

bool NativeWindow::Cancelled() {
    if (!stop_.stop_requested()) return false;
    good_ = false;
    completeRead_ = false;
    Issue(WindowIssue::cancelled);
    return true;
}

bool NativeWindow::Bind(RandomAccessReader& reader, ByteRange view) {
    if (!view.Fits(reader.Size())) { Issue(WindowIssue::invalid_view); return false; }
    if (view.bytes > (std::numeric_limits<Offset>::max)()) {
        Issue(WindowIssue::view_too_large);
        return false;
    }
    reader_ = &reader;
    view_ = view;
    eof_ = static_cast<Offset>(view.bytes);
    windowStart_ = 0;
    windowLength_ = 0;
    good_ = false;
    completeRead_ = false;
    issue_ = WindowIssue::none;
    return true;
}

bool NativeWindow::BufFileSet(RandomAccessReader* reader) {
    if (!reader) { Issue(WindowIssue::unbound); return false; }
    return Bind(*reader, {0, reader->Size()});
}

void NativeWindow::BufFileUnset() noexcept {
    reader_ = nullptr;
    windowStart_ = 0;
    windowLength_ = 0;
    good_ = false;
    completeRead_ = false;
}

bool NativeWindow::Contains(Offset offset, std::size_t length) const noexcept {
    if (offset < windowStart_) return false;
    const auto relative = static_cast<std::size_t>(offset - windowStart_);
    return relative <= windowLength_ && length <= windowLength_ - relative;
}

void NativeWindow::BufLoadWindow(Offset position) {
    good_ = false;
    completeRead_ = false;
    windowStart_ = 0;
    windowLength_ = 0;
    if (!reader_) { Issue(WindowIssue::unbound); return; }
    if (Cancelled()) return;
    const Offset adjusted = position >= ReverseBytes ? position - ReverseBytes : 0;
    if (adjusted >= eof_) { issue_ = WindowIssue::out_of_range; return; }
    const auto requested = (std::min)(WindowBytes,
        static_cast<std::size_t>(eof_ - adjusted));
    const ReadResult result = reader_->ReadAt(view_.offset + adjusted,
        std::span<std::uint8_t>(cache_).first(requested));
    if (result.error != IoError::none || result.bytes > requested) {
        Issue(WindowIssue::read_failed);
        return;
    }
    if (!result.bytes) { Issue(WindowIssue::short_read); return; }
    windowStart_ = adjusted;
    windowLength_ = result.bytes;
    good_ = true;
    completeRead_ = result.bytes == requested;
    issue_ = completeRead_ ? WindowIssue::none : WindowIssue::short_read;
}

std::uint8_t NativeWindow::Buf(Offset offset, bool clean) {
    if (!reader_) { good_ = false; Issue(WindowIssue::unbound); return 0; }
    if (good_ && (clean || overlayCount_ == 0) && Contains(offset))
        return cache_[offset - windowStart_];

    bool overlaid = false;
    std::uint8_t value = 0;
    if (!clean) {
        for (unsigned i = 0; i < overlayCount_; ++i) {
            const auto* overlay = overlays_[i].get();
            if (overlay && overlay->enabled && offset >= overlay->start &&
                offset - overlay->start < overlay->length) {
                value = overlay->data[offset - overlay->start];
                overlaid = true;
            }
        }
    }
    if (overlaid) {
        if (!Contains(offset)) BufLoadWindow(offset);
        return value;
    }
    // Deliberately do not require good_: legacy EOF lookahead can leave valid
    // cached tail bytes with a sticky false status until a successful refill.
    if (Contains(offset)) return cache_[offset - windowStart_];
    BufLoadWindow(offset);
    if (Contains(offset)) return cache_[offset - windowStart_];
    good_ = false;
    if (issue_ == WindowIssue::none) issue_ = WindowIssue::out_of_range;
    return 0;
}

std::uint8_t NativeWindow::RelativeByte(std::uint64_t offset, bool clean) {
    if (offset > (std::numeric_limits<Offset>::max)()) {
        good_ = false;
        issue_ = WindowIssue::out_of_range;
        return 0;
    }
    return Buf(static_cast<Offset>(offset), clean);
}

std::uint32_t NativeWindow::BufX(Offset offset, unsigned size, bool byteSwap) {
    if (!reader_) { good_ = false; Issue(WindowIssue::unbound); return 0; }
    if (size != 1 && size != 2 && size != 4) {
        Issue(WindowIssue::invalid_word_size);
        return 0;
    }
    if (!Contains(offset, size)) BufLoadWindow(offset);
    if (!Contains(offset, size)) {
        good_ = false;
        if (issue_ == WindowIssue::none) issue_ = WindowIssue::out_of_range;
        return 0;
    }
    const auto relative = offset - windowStart_;
    std::uint32_t value = 0;
    for (unsigned i = 0; i < size; ++i) {
        const auto index = byteSwap ? size - i - 1 : i;
        value = (value << 8) | cache_[relative + index];
    }
    return value;
}

std::uint8_t NativeWindow::BufRdAdv1(Offset& offset, bool byteSwap) {
    const auto value = static_cast<std::uint8_t>(BufX(offset, 1, byteSwap));
    offset += 1;
    return value;
}

std::uint16_t NativeWindow::BufRdAdv2(Offset& offset, bool byteSwap) {
    const auto value = static_cast<std::uint16_t>(BufX(offset, 2, byteSwap));
    offset += 2;
    return value;
}

std::uint32_t NativeWindow::BufRdAdv4(Offset& offset, bool byteSwap) {
    const auto value = BufX(offset, 4, byteSwap);
    offset += 4;
    return value;
}

bool NativeWindow::BufReadCachedBE16(Offset offset, unsigned& value) const {
    if (!reader_ || !good_ || overlayCount_ != 0) return false;
    return modernjpeg::ReadCachedBE16(cache_.data(), windowStart_, windowLength_,
                                      offset, value);
}

NativeWindow::Offset NativeWindow::BufSkipNonFF(Offset offset) {
    if (overlayCount_ != 0 || !reader_ || !good_ || offset >= eof_ || !Contains(offset))
        return 0;
    const auto relative = static_cast<std::size_t>(offset - windowStart_);
    return static_cast<Offset>(modernjpeg::SkipNonFF(cache_.data() + relative,
                                                    windowLength_ - relative));
}

void NativeWindow::BufReadExportSpan(Offset offset, std::uint8_t* out,
                                    Offset length, bool clean) {
    if (!out || !length) return;
    Offset done = 0;
    while (done < length) {
        if ((done % ReverseBytes) == 0 && Cancelled()) return;
        const std::uint64_t position = static_cast<std::uint64_t>(offset) + done;
        if ((clean || overlayCount_ == 0) && reader_ && good_) {
            const auto copied = modernjpeg::CopyLegacyCacheSpan(cache_.data(),
                windowStart_, windowLength_, static_cast<std::size_t>(position),
                out + done, length - done);
            if (copied) { done += static_cast<Offset>(copied); continue; }
        }
        out[done] = RelativeByte(position, clean);
        ++done;
    }
}

bool NativeWindow::BufReadExportSpanChecked(Offset offset, std::uint8_t* out,
                                           Offset length, bool clean) {
    if (!reader_ || !out || offset > eof_ || length > eof_ - offset) return false;
    if (Cancelled()) return false;
    if (!length) return true;
    if (!good_ || !completeRead_) {
        BufLoadWindow(offset);
        if (!good_ || !completeRead_) return false;
    }
    Offset done = 0;
    while (done < length) {
        if ((done % ReverseBytes) == 0 && Cancelled()) return false;
        const Offset position = offset + done; // bounded above by eof_
        if (clean || overlayCount_ == 0) {
            const auto copied = good_ && completeRead_ ?
                modernjpeg::CopyLegacyCacheSpan(cache_.data(), windowStart_,
                    windowLength_, position, out + done, length - done) : 0;
            if (copied) { done += static_cast<Offset>(copied); continue; }
        }
        out[done] = Buf(position, clean);
        if (!good_ || !completeRead_) return false;
        ++done;
    }
    return true;
}

std::wstring NativeWindow::BufReadStr(Offset position) {
    return BufReadStrn(position, MaximumString);
}

std::wstring NativeWindow::BufReadStrn(Offset position, unsigned length) {
    std::wstring result;
    for (unsigned i = 0; i < length; ++i) {
        const auto value = RelativeByte(static_cast<std::uint64_t>(position) + i);
        if (std::isprint(value)) result += static_cast<wchar_t>(value);
        if (!value) break;
    }
    return result;
}

std::wstring NativeWindow::BufReadUniStr(Offset position) {
    std::wstring result;
    for (unsigned i = 0; i < MaximumString; ++i) {
        const auto value = RelativeByte(static_cast<std::uint64_t>(position) + i * 2);
        result += static_cast<wchar_t>(value);
        if (!value) break;
    }
    return result;
}

std::wstring NativeWindow::BufReadUniStr2(Offset position, unsigned length) {
    const auto count = (std::min)(length, MaximumString);
    std::wstring result;
    result.reserve(count);
    for (unsigned i = 0; i < count; ++i) {
        const std::uint64_t at = static_cast<std::uint64_t>(position) + i * 2;
        const unsigned low = RelativeByte(at);
        const unsigned high = RelativeByte(at + 1);
        result += static_cast<wchar_t>(low | (high << 8));
    }
    const auto end = result.find(L'\0');
    if (end != std::wstring::npos) result.resize(end);
    return result;
}

void NativeWindow::Progress(Offset position, std::clock_t& last) {
    if (!callbacks_.progress || (position % ReverseBytes) != 0) return;
    const auto now = std::clock();
    if (last >= 0 && now >= last && now - last > CLOCKS_PER_SEC / 8) {
        last = now;
        callbacks_.progress(callbacks_.context, {position, eof_, false});
    }
}

bool NativeWindow::BufSearch(Offset start, unsigned value, unsigned length,
                             bool forward, Offset& found) {
    if (!reader_ || !eof_ || length < 1 || length > 4 || start > eof_ ||
        (forward && start == (std::numeric_limits<Offset>::max)())) {
        Issue(WindowIssue::invalid_search);
        return false;
    }
    Offset current = start;
    bool done = false;
    bool matched = false;
    auto last = std::clock();
    while (!done) {
        if (Cancelled()) { found = current; return false; }
        if (forward && length == 3 && value == 0xffd8ff &&
            !callbacks_.progress && eof_ > 3 && current < eof_ - 3) {
            const Offset first = current + 1;
            const Offset limit = eof_ - 2;
            if (first < limit) {
                const auto skip = (std::min)(BufSkipNonFF(first), limit - first);
                current += skip;
                skipped_ += skip;
            }
        }
        Progress(current, last);
        if (forward) {
            ++current;
            done = static_cast<std::uint64_t>(current) + length - 1 >= eof_;
        } else if (current > 0) {
            --current;
        } else {
            done = true;
        }
        unsigned currentValue = 0;
        bool cached = false;
        if (forward && length == 3 && value == 0xffd8ff &&
            !callbacks_.progress && overlayCount_ == 0 && good_) {
            const bool matches = modernjpeg::MatchCachedJpegSoi(cache_.data(),
                windowStart_, windowLength_, current, cached);
            if (cached) currentValue = matches ? 0xffd8ff : 0;
        }
        if (!cached) {
#if defined(_WIN32) && (defined(_M_X64) || defined(__x86_64__))
            if (length == 3) {
                // The frozen x64 product evaluates its three-byte probe as
                // Buf(current+1), Buf(current+2), Buf(current). Cache misses
                // make that order observable in refill positions and skipped
                // byte diagnostics. Preserve it with defined sequencing, not
                // an unsequenced expression or an adjusted statistic. ARM64
                // uses the ascending order below. See the binary/read-trace
                // evidence in NativeApplicationWindowProvenance.json.
                const auto middle = RelativeByte(static_cast<std::uint64_t>(current) + 1);
                const auto low = RelativeByte(static_cast<std::uint64_t>(current) + 2);
                const auto high = RelativeByte(current);
                currentValue = (static_cast<unsigned>(high) << 16) |
                    (static_cast<unsigned>(middle) << 8) | low;
            } else
#endif
            for (unsigned i = 0; i < length; ++i)
                currentValue = (currentValue << 8) |
                    RelativeByte(static_cast<std::uint64_t>(current) + i);
        }
        if (currentValue == value) { matched = true; done = true; }
    }
    found = current;
    return matched;
}

bool NativeWindow::BufSearchX(Offset start, const std::uint8_t* pattern,
                              unsigned length, bool forward, Offset& found) {
    if (!reader_ || !eof_ || !pattern || !length || start > eof_ ||
        (forward && start == (std::numeric_limits<Offset>::max)())) {
        Issue(WindowIssue::invalid_search);
        return false;
    }
    Offset current = start;
    Offset matchStart = 0;
    unsigned matching = 0;
    bool matchOn = false;
    bool done = false;
    bool matched = false;
    auto last = std::clock();
    while (!done) {
        if (Cancelled()) return false;
        if (forward) {
            ++current;
            done = static_cast<std::uint64_t>(current) + length - 1 >= eof_;
        } else if (current > 0) {
            --current;
        } else {
            done = true;
        }
        Progress(current, last);
        if (pattern[matching] == Buf(current)) {
            if (!matchOn) { matchStart = current; matchOn = true; }
            ++matching;
        } else {
            if (matchOn) { current = matchStart; matchOn = false; }
            matching = 0;
        }
        if (matching >= length) { matched = true; done = true; }
    }
    if (callbacks_.progress)
        callbacks_.progress(callbacks_.context, {current, eof_, true});
    if (matched) found = matchStart;
    return matched;
}

bool NativeWindow::OverlayAlloc(unsigned index) {
    if (index >= MaximumOverlays) { Issue(WindowIssue::overlay_limit); return false; }
    if (!overlays_[index]) {
        overlays_[index] = std::make_unique<WindowOverlay>();
        allocated_ = (std::max)(allocated_, index + 1);
    }
    return true;
}

bool NativeWindow::OverlayInstall(unsigned requestedIndex, const std::uint8_t* data,
    unsigned length, unsigned begin, unsigned mcuX, unsigned mcuY,
    unsigned deletedMcus, unsigned insertedMcus, int dcY, int dcCb, int dcCr) {
    (void)requestedIndex;
    if (!OverlayAlloc(overlayCount_)) return false;
    if (length > MaximumOverlayBytes || (length && !data)) {
        Issue(WindowIssue::overlay_length);
        return false;
    }
    // The last byte may be UINT32_MAX; an exclusive end needs 64 bits.
    if (static_cast<std::uint64_t>(begin) + length >
        static_cast<std::uint64_t>((std::numeric_limits<Offset>::max)()) + 1) {
        Issue(WindowIssue::overlay_range);
        return false;
    }
    WindowOverlay value{};
    value.enabled = true;
    value.start = begin;
    value.length = length;
    if (length) std::copy_n(data, length, value.data.begin());
    value.mcuX = mcuX;
    value.mcuY = mcuY;
    value.deletedMcus = deletedMcus;
    value.insertedMcus = insertedMcus;
    value.dcY = dcY;
    value.dcCb = dcCb;
    value.dcCr = dcCr;
    *overlays_[overlayCount_] = value;
    ++overlayCount_;
    return true;
}

void NativeWindow::OverlayRemove() noexcept {
    if (!overlayCount_) return;
    --overlayCount_;
    if (overlays_[overlayCount_]) overlays_[overlayCount_]->enabled = false;
}

void NativeWindow::OverlayRemoveAll() noexcept {
    overlayCount_ = 0;
    for (unsigned i = 0; i < allocated_; ++i)
        if (overlays_[i]) overlays_[i]->enabled = false;
}

bool NativeWindow::OverlayGet(unsigned index, std::uint8_t*& data,
                              unsigned& length, unsigned& begin) noexcept {
    if (index >= MaximumOverlays || !overlays_[index] || !overlays_[index]->enabled)
        return false;
    data = overlays_[index]->data.data();
    length = overlays_[index]->length;
    begin = overlays_[index]->start;
    return true;
}

const WindowOverlay* NativeWindow::OverlayInfo(unsigned index) const noexcept {
    if (index >= MaximumOverlays || !overlays_[index] || !overlays_[index]->enabled)
        return nullptr;
    return overlays_[index].get();
}

void NativeWindow::ReportOverlays(AnalysisLog* log) const {
    if (!log || !overlayCount_) return;
    std::array<wchar_t, 512> text{};
    auto write = [&](int count) {
        if (count < 0 || static_cast<std::size_t>(count) >= text.size())
            throw std::runtime_error("overlay report formatting failed");
        log->Append(AnalysisStyle::text,
                    std::wstring_view(text.data(), static_cast<std::size_t>(count)));
    };
    write(std::swprintf(text.data(), text.size(), L"  Buffer Overlays active: %u",
                       overlayCount_));
    for (unsigned i = 0; i < overlayCount_; ++i) {
        if (!overlays_[i]) continue;
        const auto& overlay = *overlays_[i];
        write(std::swprintf(text.data(), text.size(),
            L"    %03u: MCU[%4u,%4u] MCU DelLen=[%2u] InsLen=[%2u] DC Offset YCC=[%5d,%5d,%5d] Overlay Byte Len=[%4u]",
            i, static_cast<unsigned>(overlay.mcuX), static_cast<unsigned>(overlay.mcuY),
            static_cast<unsigned>(overlay.deletedMcus), static_cast<unsigned>(overlay.insertedMcus),
            overlay.dcY, overlay.dcCb, overlay.dcCr, static_cast<unsigned>(overlay.length)));
    }
    log->Append(AnalysisStyle::text, L"");
}

} // namespace jpegsnoop::core
