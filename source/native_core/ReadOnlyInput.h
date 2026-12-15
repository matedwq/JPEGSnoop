// JPEGsnoop native core foundation. GPL-2.0-or-later.
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <optional>
#include <span>
#include <string>

namespace jpegsnoop::core {

struct ByteRange {
    std::uint64_t offset = 0;
    std::uint64_t bytes = 0;

    bool Fits(std::uint64_t size) const noexcept {
        return offset <= size && bytes <= size - offset;
    }
};

// A whole, read-only file. Existing production carvers reopen this path in rb
// mode; this foundation does not pretend that they support bounded subfiles.
// expectedBytes detects a stale catalogue size, not same-size external edits.
struct InputFile {
    std::wstring path;
    std::optional<std::uint64_t> expectedBytes;
};

enum class IoError {
    none, invalid_path, open_failed, size_failed, size_changed,
    invalid_range, read_failed, export_failed
};

// This handle has no writable mode and never owns the input path. It supplies
// the reader/export boundary for later legacy consumers without duplicating
// SafeExport's transactional publication or collision handling.
class ReadOnlyInput final {
public:
    ReadOnlyInput() = default;
    ~ReadOnlyInput() noexcept;
    ReadOnlyInput(const ReadOnlyInput&) = delete;
    ReadOnlyInput& operator=(const ReadOnlyInput&) = delete;
    ReadOnlyInput(ReadOnlyInput&& other) noexcept;
    ReadOnlyInput& operator=(ReadOnlyInput&& other) noexcept;

    bool Open(const InputFile& input, IoError& error);
    void Close() noexcept;
    bool IsOpen() const noexcept { return file_ != nullptr; }
    std::uint64_t Size() const noexcept { return bytes_; }
    const std::wstring& Path() const noexcept { return path_; }

    bool Read(ByteRange range, std::span<std::byte> destination, IoError& error);
    bool Export(ByteRange range, const std::wstring& wanted,
                std::wstring& written, IoError& error);

private:
    FILE* file_ = nullptr;
    std::uint64_t bytes_ = 0;
    std::wstring path_;
};

} // namespace jpegsnoop::core
