// JPEGsnoop native core foundation. GPL-2.0-or-later.
#include "ReadOnlyInput.h"
#include "../SafeExport.h"

#include <utility>

namespace jpegsnoop::core {
namespace {
bool ValidPath(const std::wstring& path) noexcept {
    return !path.empty() && path.find(L'\0') == std::wstring::npos;
}
} // namespace

ReadOnlyInput::~ReadOnlyInput() noexcept { Close(); }

ReadOnlyInput::ReadOnlyInput(ReadOnlyInput&& other) noexcept
    : file_(std::exchange(other.file_, nullptr)),
      bytes_(std::exchange(other.bytes_, 0)), path_(std::move(other.path_)) {}

ReadOnlyInput& ReadOnlyInput::operator=(ReadOnlyInput&& other) noexcept {
    if (this != &other) {
        Close();
        file_ = std::exchange(other.file_, nullptr);
        bytes_ = std::exchange(other.bytes_, 0);
        path_ = std::move(other.path_);
    }
    return *this;
}

void ReadOnlyInput::Close() noexcept {
    if (file_) std::fclose(file_);
    file_ = nullptr;
    bytes_ = 0;
    path_.clear();
}

bool ReadOnlyInput::Open(const InputFile& input, IoError& error) {
    error = IoError::none;
    if (!ValidPath(input.path)) { error = IoError::invalid_path; return false; }
    const std::wstring normalized = safeexport::detail::NativePath(input.path);
    auto opened = safeexport::detail::OpenRead(normalized);
    if (!opened) { error = IoError::open_failed; return false; }
    std::uint64_t size = 0;
    if (!safeexport::detail::Size(opened.get(), size)) {
        error = IoError::size_failed;
        return false;
    }
    if (input.expectedBytes && *input.expectedBytes != size) {
        error = IoError::size_changed;
        return false;
    }
    // Commit only after all fallible preparation. A failed reopen preserves
    // the previous usable handle and its associated path/length.
    std::wstring committedPath(normalized);
    Close();
    path_.swap(committedPath);
    bytes_ = size;
    file_ = opened.release();
    return true;
}

bool ReadOnlyInput::Read(ByteRange range, std::span<std::byte> destination,
                         IoError& error) {
    error = IoError::none;
    if (!file_ || !range.Fits(bytes_) || range.bytes != destination.size()) {
        error = IoError::invalid_range;
        return false;
    }
    if (range.bytes == 0) return true;
    if (!safeexport::detail::Seek(file_, range.offset) ||
        std::fread(destination.data(), 1, destination.size(), file_) != destination.size()) {
        error = IoError::read_failed;
        return false;
    }
    return true;
}

bool ReadOnlyInput::Export(ByteRange range, const std::wstring& wanted,
                           std::wstring& written, IoError& error) {
    error = IoError::none;
    const std::wstring target(wanted); // wanted may refer to written.
    written.clear();
    if (!file_ || !range.bytes || !range.Fits(bytes_)) {
        error = IoError::invalid_range;
        return false;
    }
    if (!ValidPath(target)) { error = IoError::invalid_path; return false; }
    if (!safeexport::CopyRange(file_, range.offset, range.bytes, target, written)) {
        error = IoError::export_failed;
        return false;
    }
    return true;
}

} // namespace jpegsnoop::core
