// JPEGsnoop native colored analysis log. GPL-2.0-or-later.
// Text storage/routing only; file encoding and frontend rendering are adapters.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace jpegsnoop::core {

enum class AnalysisStyle { text, header, description, warning, error, good };

// Packed COLORREF-compatible numeric values, without a Windows header. The
// low byte is red. Keep the original colors, including the almost-black text.
constexpr std::uint32_t AnalysisColor(AnalysisStyle style) noexcept {
    switch (style) {
    case AnalysisStyle::text: return 0x00010101u;
    case AnalysisStyle::header: return 0x00ff0101u;
    case AnalysisStyle::description: return 0x00ff2020u;
    case AnalysisStyle::warning: return 0x00010180u;
    case AnalysisStyle::error: return 0x000101ffu;
    case AnalysisStyle::good: return 0x00108010u;
    }
    return 0x00010101u;
}

struct ColoredLine {
    std::wstring text;
    std::uint32_t color = 0;
};

// The sink is borrowed and called synchronously. A view lasts only through
// the callback. Exceptions propagate, as they did from the frontend's append
// operation; no exception is silently converted into a missing report line.
struct AnalysisSink {
    void* context = nullptr;
    void (*append)(void*, std::wstring_view, std::uint32_t) = nullptr;
};

class AnalysisLog final {
public:
    static constexpr std::size_t MaximumLines = 30000;
    static constexpr std::wstring_view Truncation =
        L"*** TOO MANY LINES IN REPORT -- TRUNCATING ***";

    explicit AnalysisLog(bool buffered = true) noexcept : buffered_(buffered) {}
    AnalysisLog(const AnalysisLog&) = delete;
    AnalysisLog& operator=(const AnalysisLog&) = delete;

    void SetEnabled(bool value) noexcept { enabled_ = value; }
    bool Enabled() const noexcept { return enabled_; }
    void SetBuffered(bool value) noexcept { buffered_ = value; }
    bool Buffered() const noexcept { return buffered_; }

    // Mirrors SetDoc(nonnull): every attachment clears the local buffer,
    // including reattaching the same sink. Detachment preserves local lines.
    void SetSink(AnalysisSink sink) noexcept {
        sink_ = sink;
        if (sink_.append) Clear();
    }
    bool HasSink() const noexcept { return sink_.append != nullptr; }

    void Clear() noexcept {
        // CStringArray/CUIntArray RemoveAll released their backing storage.
        // Release it here too instead of retaining the largest prior report.
        std::vector<ColoredLine>().swap(lines_);
    }
    std::size_t Count() const noexcept { return lines_.size(); }
    const ColoredLine* Get(std::size_t index) const noexcept {
        return index < lines_.size() ? &lines_[index] : nullptr;
    }

    void Append(AnalysisStyle style, std::wstring_view text) {
        if (!enabled_) return;
        const std::uint32_t color = AnalysisColor(style);
        if (sink_.append && !buffered_) {
            std::wstring line(text);
            line.push_back(L'\n');
            sink_.append(sink_.context, line, color);
            return;
        }
        if (lines_.size() > MaximumLines) return;
        if (lines_.size() == MaximumLines) {
            // The legacy sentinel has the rejected line's color and NO
            // trailing newline. Additional rejected lines do not replace it.
            lines_.push_back({std::wstring(Truncation), color});
            return;
        }
        std::wstring line(text);
        line.push_back(L'\n');
        lines_.push_back({std::move(line), color});
    }

private:
    bool enabled_ = true;
    bool buffered_ = true;
    AnalysisSink sink_;
    std::vector<ColoredLine> lines_;
};

} // namespace jpegsnoop::core
