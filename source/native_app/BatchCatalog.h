// Native batch catalogue, retaining JPEGsnoopCore traversal. GPL-2.0-or-later.
// Original implementation: Copyright (C) 2017 Calvin Hass.
#pragma once
#include <cstdint>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace jpegsnoop::app {
class BatchCatalog final {
public:
    void Enumerate(const std::wstring& source, const std::wstring& destination,
                   bool recursive, bool extractAll);
    unsigned Count() const noexcept { return static_cast<unsigned>(files_.size()); }
    std::wstring File(unsigned index) const { return index < files_.size() ? files_[index] : L"???"; }
    const std::vector<std::wstring>& Errors() const noexcept { return errors_; }

private:
    void Recurse(const std::wstring& source, const std::wstring& destination,
                 const std::wstring& relative, bool recursive, bool extractAll);
    void Admit(const std::wstring& source, const std::wstring& destination,
               const std::wstring& relative, bool extractAll);
    std::set<std::pair<std::uint64_t, std::uint64_t>> visited_;
    std::vector<std::wstring> files_;
    std::vector<std::wstring> errors_;
};
} // namespace jpegsnoop::app
