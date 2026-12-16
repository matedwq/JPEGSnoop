// Test-only first-IFD wrapper: unchanged upstream TIFF suites exercise the
// selected-directory entry point without modifying any qualified P51 file.
#include "../source/native_codecs/tiff_pages/SelectedTiff.h"
#include <stdexcept>

namespace cpv {
Image decode_tiff(std::span<const std::uint8_t> bytes) {
    if (bytes.size() < 8) throw std::runtime_error("short TIFF header");
    const bool little = bytes[0] == 'I' && bytes[1] == 'I';
    if (!little && !(bytes[0] == 'M' && bytes[1] == 'M'))
        throw std::runtime_error("TIFF byte order");
    auto number = [&](std::size_t at, unsigned count) {
        if (at > bytes.size() || count > bytes.size() - at)
            throw std::runtime_error("short TIFF value");
        std::uint64_t value = 0;
        for (unsigned i = 0; i < count; ++i)
            value = (value << 8) | bytes[at + (little ? count - i - 1 : i)];
        return value;
    };
    const auto magic = number(2, 2);
    if (magic != 42 && magic != 43) throw std::runtime_error("TIFF version");
    const auto first = magic == 43 ? number(8, 8) : number(4, 4);
    return decode_tiff_selected(bytes, first);
}
}
