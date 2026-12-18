// Standard C++ support for the migrated forensic implementation.
// GPL-2.0-or-later. No framework, GUI, file ownership or application singleton.
#pragma once
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <cwctype>
#include <iterator>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>
#include "Context.h"
#include "../native_core/AnalysisLog.h"
#include "Geometry.h"
#include "Raster32.h"
#include "Text.h"

namespace jpegsnoop::forensic {
template<class A, class B> constexpr auto NativeMin(A a, B b) {
    using R = std::common_type_t<A, B>;
    return static_cast<R>(a) < static_cast<R>(b) ? static_cast<R>(a) : static_cast<R>(b);
}
template<class A, class B> constexpr auto NativeMax(A a, B b) {
    using R = std::common_type_t<A, B>;
    return static_cast<R>(a) > static_cast<R>(b) ? static_cast<R>(a) : static_cast<R>(b);
}
template<std::size_t N> void CopyText(wchar_t (&out)[N], std::wstring_view value) {
    if (value.size() >= N) throw std::length_error("forensic text buffer overflow");
    std::copy(value.begin(), value.end(), out);
    out[value.size()] = 0;
}
template<std::size_t N, class... Args> void FormatTo(wchar_t (&out)[N], std::wstring_view pattern, const Args&... args) {
    CopyText(out, Format(pattern, args...));
}
inline constexpr int DiagnosticNo = 7;
inline constexpr unsigned DiagnosticYesNo = 0x00000004;
inline constexpr unsigned DiagnosticQuestion = 0x00000020;
} // namespace jpegsnoop::forensic
