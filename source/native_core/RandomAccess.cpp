// JPEGsnoop native read-only input boundary. GPL-2.0-or-later.
#include "RandomAccess.h"

#include <algorithm>

namespace jpegsnoop::core {

ReadResult ReadOnlyFileReader::ReadAt(std::uint64_t absolute,
                                     std::span<std::uint8_t> destination) {
    if (!input_.IsOpen() || absolute > input_.Size())
        return {0, IoError::invalid_range};
    const auto available = input_.Size() - absolute;
    const auto count = static_cast<std::size_t>(
        (std::min)(available, static_cast<std::uint64_t>(destination.size())));
    IoError error = IoError::none;
    const auto bytes = std::as_writable_bytes(destination.first(count));
    if (!input_.Read({absolute, count}, bytes, error)) return {0, error};
    return {count, IoError::none};
}

} // namespace jpegsnoop::core
