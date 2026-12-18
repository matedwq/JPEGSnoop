// Fast, read-only search within a buffered JPEG entropy-data span.
// Kept independent of MFC so byte-for-byte behavior can be tested on any host.
// A non-FF byte is never a JPEG marker prefix. The caller must still process
// FF 00 stuffing, FF D0..D7 restart markers, and malformed markers itself.
#pragma once

#include <cstddef>
#include <cstring>

namespace modernjpeg {

// Read a complete big-endian word from an already resident read-only cache.
// Callers must fall back to their original byte accessor for overlays, cache
// misses, EOF or synthetic DHT data, so refill/error side effects are kept.
inline bool ReadCachedBE16(const unsigned char* window, std::size_t start,
    std::size_t length, std::size_t position, unsigned& value)
{
    if (!window || position < start || length < 2) return false;
    const std::size_t relative = position - start;
    if (relative > length - 2) return false;
    value = (static_cast<unsigned>(window[relative]) << 8) |
        window[relative + 1];
    return true;
}

inline std::size_t SkipNonFF(const unsigned char* data, std::size_t length)
{
    if (length == 0) {
        return 0;
    }
    const void* found = std::memchr(data, 0xFF, length);
    return found ? static_cast<const unsigned char*>(found) - data : length;
}

// Check a complete three-byte JPEG SOI signature inside an already loaded
// window. No I/O, buffer status or overlay state may be changed here.
// Callers MUST use the original Buf() path if available == false.
inline bool MatchCachedJpegSoi(const unsigned char* window,
    std::size_t start, std::size_t length, std::size_t position,
    bool& available)
{
    available = false;
    if (!window || position < start || length < 3) return false;
    const std::size_t offset = position - start;
    if (offset > length - 3) return false;
    available = true;
    return window[offset] == 0xFF && window[offset + 1] == 0xD8 &&
        window[offset + 2] == 0xFF;
}

} // namespace modernjpeg
