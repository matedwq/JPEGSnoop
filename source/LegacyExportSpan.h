// Portable, read-only cached-span copy used by the legacy JPEG exporter.
// Returning zero delegates to the original single-byte Buf() path for cache
// refills, overlays and truncated-file behavior.
#pragma once

#include <cstddef>
#include <cstring>

namespace modernjpeg {

inline std::size_t CopyLegacyCacheSpan(const unsigned char* cache,
    std::size_t windowStart, std::size_t windowLength, std::size_t position,
    unsigned char* destination, std::size_t requested)
{
    if (requested == 0 || !cache || !destination || position < windowStart)
        return 0;

    const std::size_t relative = position - windowStart;
    if (relative >= windowLength)
        return 0;

    const std::size_t available = windowLength - relative;
    const std::size_t copied = requested < available ? requested : available;
    std::memcpy(destination, cache + relative, copied);
    return copied;
}

} // namespace modernjpeg
