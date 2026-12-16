// Test-only narrow dispatch for three preserved upstream PNG/TIFF tests.
// This is not the viewer's full production dispatcher or JPEGSnoop integration.
#include "P51Upstream/image_decode.hpp"
#include "../source/native_codecs/upstream/png.hpp"
#include "../source/native_codecs/upstream/tiff.hpp"
#include <stdexcept>
namespace cpv {
Image decode_image(std::span<const std::uint8_t> bytes) {
    if (bytes.size() >= 4 && bytes[0] == 137 && bytes[1] == 'P' && bytes[2] == 'N' && bytes[3] == 'G')
        return decode_png(bytes);
    if (bytes.size() >= 4 && ((bytes[0] == 'I' && bytes[1] == 'I') || (bytes[0] == 'M' && bytes[1] == 'M')))
        return decode_tiff(bytes);
    throw std::runtime_error("P51 test-only PNG/TIFF dispatch scope");
}
}
