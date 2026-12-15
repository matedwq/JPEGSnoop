// JPEGsnoop native read-only input boundary. GPL-2.0-or-later.
#pragma once

#include "ReadOnlyInput.h"

#include <cstddef>
#include <cstdint>
#include <span>

namespace jpegsnoop::core {

struct ReadResult {
    std::size_t bytes = 0;
    IoError error = IoError::none;
};

// Borrowed by NativeWindow. Each worker owns its reader/window pair: these
// objects do not serialize seeks and are not shared mutable worker state.
// ReadAt may return a short prefix, but must never report more than requested.
// The native file reader reports I/O failures through error. A host adapter
// may preserve its existing exception contract; no foreign exception type is
// required here. The caller owns that adapter's exception boundary.
class RandomAccessReader {
public:
    virtual ~RandomAccessReader() = default;
    virtual std::uint64_t Size() const noexcept = 0;
    virtual ReadResult ReadAt(std::uint64_t absolute,
                              std::span<std::uint8_t> destination) = 0;
};

// Reuses the already qualified P3.1 read-only handle and path handling.
// A cached length is not an immutable snapshot of externally edited content.
class ReadOnlyFileReader final : public RandomAccessReader {
public:
    bool Open(const InputFile& input, IoError& error) { return input_.Open(input, error); }
    void Close() noexcept { input_.Close(); }
    bool IsOpen() const noexcept { return input_.IsOpen(); }
    std::uint64_t Size() const noexcept override { return input_.Size(); }
    const std::wstring& Path() const noexcept { return input_.Path(); }
    ReadResult ReadAt(std::uint64_t absolute,
                      std::span<std::uint8_t> destination) override;

private:
    ReadOnlyInput input_;
};

} // namespace jpegsnoop::core
