// Test-only link traps: preserved upstream tests contain guarded references
// to internal AVX2 kernels, even in a scalar build. Never linked in the library.
#include "../source/native_codecs/upstream/jpeg_color.hpp"
#include "../source/native_codecs/upstream/jpeg_idct.hpp"
#include <stdexcept>
namespace cpv::jpeg_idct {
Samples avx2_kernel(const Block&, const Basis&) { throw std::logic_error("AVX2 called in scalar-only test"); }
}
namespace cpv::jpeg_color {
void avx2_kernel(const std::uint8_t*,const std::uint8_t*,const std::uint8_t*,std::uint8_t*,std::size_t) {
    throw std::logic_error("AVX2 called in scalar-only test");
}
}
