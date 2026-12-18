// JPEGsnoop native forensic text operations. GPL-2.0-or-later.
// Standard string storage; explicit functions preserve the report contracts.
#pragma once

#include <algorithm>
#include <array>
#include <cerrno>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <cwchar>
#include <cwctype>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>
#include <vector>

namespace jpegsnoop::forensic {

namespace text_detail {
template<class T> auto PrintArgument(const T& value) {
    if constexpr (std::is_same_v<T, std::wstring> || std::is_same_v<T, std::string>)
        return value.c_str();
    else if constexpr (std::is_enum_v<T>)
        return static_cast<std::underlying_type_t<T>>(value);
    else return value;
}

// The Windows report grammar uses wide %s/%c and narrow %S/%C. libc uses
// different defaults. Convert only complete conversions, preserving literals,
// escaped percent signs, field widths, precision and argument order.
inline std::wstring PortableFormat(std::wstring_view format) {
    std::wstring result;
    for (std::size_t i = 0; i < format.size();) {
        if (format[i] != L'%') { result.push_back(format[i++]); continue; }
        result.push_back(format[i++]);
        if (i == format.size()) throw std::invalid_argument("incomplete report format");
        if (format[i] == L'%') { result.push_back(format[i++]); continue; }
        while (i < format.size() && std::wstring_view(L"-+ #0*.0123456789").find(format[i]) != std::wstring_view::npos)
            result.push_back(format[i++]);
        std::wstring length;
        while (i < format.size() && std::wstring_view(L"hljztLI123456").find(format[i]) != std::wstring_view::npos)
            length.push_back(format[i++]);
        if (i == format.size()) throw std::invalid_argument("incomplete report conversion");
        wchar_t conversion = format[i++];
        if (conversion == L'n') throw std::invalid_argument("report format cannot write memory");
#ifndef _WIN32
        if (length == L"I64") length = L"ll";
        else if (length == L"I32") length.clear();
        // All forensic parser 'long' values have Windows' 32-bit width.
        if (length == L"l" && std::wstring_view(L"diouxX").find(conversion) != std::wstring_view::npos)
            length.clear();
        if (conversion == L'S') { conversion = L's'; length.clear(); }
        else if (conversion == L'C') { conversion = L'c'; length.clear(); }
        else if ((conversion == L's' || conversion == L'c') && length.empty()) length = L"l";
#endif
        result += length;
        result.push_back(conversion);
    }
    return result;
}
} // namespace text_detail

template<class... Args> std::wstring Format(std::wstring_view pattern, const Args&... args) {
    const std::wstring format = text_detail::PortableFormat(pattern);
    for (std::size_t count = 256; count <= 1024 * 1024; count *= 2) {
        std::vector<wchar_t> buffer(count);
        const int written = std::swprintf(buffer.data(), buffer.size(), format.c_str(), text_detail::PrintArgument(args)...);
        if (written >= 0 && static_cast<std::size_t>(written) < buffer.size())
            return std::wstring(buffer.data(), static_cast<std::size_t>(written));
    }
    throw std::length_error("forensic report line exceeds one million code units");
}

// Signature material is deliberately ASCII, separate from display text.
template<class... Args> std::string Format(std::string_view pattern, const Args&... args) {
    const std::string format(pattern);
    for (std::size_t count = 256; count <= 1024 * 1024; count *= 2) {
        std::vector<char> buffer(count);
        const int written = std::snprintf(buffer.data(), buffer.size(), format.c_str(), text_detail::PrintArgument(args)...);
        if (written >= 0 && static_cast<std::size_t>(written) < buffer.size())
            return std::string(buffer.data(), static_cast<std::size_t>(written));
    }
    throw std::length_error("signature text exceeds one million bytes");
}

inline std::string Ascii(std::wstring_view value) {
    std::string result;
    result.reserve(value.size());
    for (wchar_t ch : value) {
        if (static_cast<std::uint32_t>(ch) > 0x7f)
            throw std::invalid_argument("non-ASCII signature material");
        result.push_back(static_cast<char>(ch));
    }
    return result;
}

inline std::string Slice(std::string_view value, int start, int count = INT_MAX) {
    if (start < 0) start = 0;
    if (count < 0) count = 0;
    const auto offset = (std::min)(value.size(), static_cast<std::size_t>(start));
    return std::string(value.substr(offset, static_cast<std::size_t>(count)));
}

inline const wchar_t* TextPointer(const std::wstring& value) noexcept { return value.c_str(); }
inline const wchar_t* TextPointer(const wchar_t* value) noexcept { return value; }
inline std::wstring Slice(std::wstring_view value, int start, int count = INT_MAX) {
    if (start < 0) start = 0;
    if (count < 0) count = 0;
    const auto offset = (std::min)(value.size(), static_cast<std::size_t>(start));
    return std::wstring(value.substr(offset, static_cast<std::size_t>(count)));
}
inline std::wstring Left(std::wstring_view value, int count) { return Slice(value, 0, count); }
inline std::wstring Right(std::wstring_view value, int count) {
    const auto length = (std::min)(value.size(), static_cast<std::size_t>((std::max)(count, 0)));
    return std::wstring(value.substr(value.size() - length));
}
inline int Find(std::wstring_view value, std::wstring_view needle, int start = 0) noexcept {
    if (start < 0) return -1;
    const auto at = value.find(needle, static_cast<std::size_t>(start));
    return at == std::wstring_view::npos || at > INT_MAX ? -1 : static_cast<int>(at);
}
inline int Find(std::wstring_view value, wchar_t needle, int start = 0) noexcept {
    if (start < 0) return -1;
    const auto at = value.find(needle, static_cast<std::size_t>(start));
    return at == std::wstring_view::npos || at > INT_MAX ? -1 : static_cast<int>(at);
}
inline int Compare(std::wstring_view a, std::wstring_view b) noexcept { return a.compare(b); }
inline int CompareFirst(std::wstring_view a, std::wstring_view b, std::size_t count) noexcept {
    return a.substr(0, count).compare(b.substr(0, count));
}
inline int CompareNoCase(std::wstring_view a, std::wstring_view b) noexcept {
    const std::size_t count = (std::min)(a.size(), b.size());
    for (std::size_t i = 0; i < count; ++i) {
        const auto x = std::towlower(a[i]), y = std::towlower(b[i]);
        if (x != y) return x < y ? -1 : 1;
    }
    return a.size() == b.size() ? 0 : a.size() < b.size() ? -1 : 1;
}
inline void MakeUpper(std::wstring& value) {
    for (auto& ch : value) ch = static_cast<wchar_t>(std::towupper(ch));
}
inline void TrimRight(std::wstring& value) {
    while (!value.empty() && std::iswspace(value.back())) value.pop_back();
}
inline void Trim(std::wstring& value) {
    TrimRight(value);
    const auto first = std::find_if_not(value.begin(), value.end(), [](wchar_t c) { return std::iswspace(c); });
    value.erase(value.begin(), first);
}
inline std::wstring SpanIncluding(std::wstring_view value, std::wstring_view accepted) {
    return std::wstring(value.substr(0, value.find_first_not_of(accepted)));
}
inline void Insert(std::wstring& value, int position, wchar_t ch) {
    const auto at = (std::min)(value.size(), static_cast<std::size_t>((std::max)(position, 0)));
    value.insert(at, 1, ch);
}
inline void Insert(std::wstring& value, int position, std::wstring_view text) {
    const auto at = (std::min)(value.size(), static_cast<std::size_t>((std::max)(position, 0)));
    value.insert(at, text);
}
inline std::uint32_t ParseUnsigned(std::wstring_view value, int base) {
    const std::wstring text(value);
    errno = 0;
    const auto result = std::wcstoull(text.c_str(), nullptr, base);
    if (errno == ERANGE || result > UINT32_MAX) return UINT32_MAX;
    return static_cast<std::uint32_t>(result);
}

} // namespace jpegsnoop::forensic
