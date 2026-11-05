// Fast, read-only search within a buffered JPEG entropy-data span.
// Kept independent of MFC so byte-for-byte behavior can be tested on any host.
// A non-FF byte is never a JPEG marker prefix. The caller must still process
// FF 00 stuffing, FF D0..D7 restart markers, and malformed markers itself.
#pragma once

#include <cstddef>
#include <cstring>

namespace modernjpeg {

inline std::size_t SkipNonFF(const unsigned char* data, std::size_t length)
{
    if (length == 0) {
        return 0;
    }
    const void* found = std::memchr(data, 0xFF, length);
    return found ? static_cast<const unsigned char*>(found) - data : length;
}

} // namespace modernjpeg
