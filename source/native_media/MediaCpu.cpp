// Use the qualified baseline CPUID / OSXSAVE gate in the P5.1 library.
#include "upstream/yuv_pairs.hpp"
#undef cpv
#include "../native_codecs/upstream/jpeg_idct.hpp"
namespace jpegsnoop_media_viewer::pixel_ops {
const Features& features() noexcept {
    static const Features available=[] {
        Features value{};
#ifdef JPEGSNOOP_MEDIA_AVX2
        value.avx2=cpv::jpeg_idct::avx2_available();
#endif
        return value;
    }();
    return available;
}
}
#ifndef JPEGSNOOP_MEDIA_AVX2
namespace jpegsnoop_media_viewer::yuv {
void avx2_8bit(const Row& row,bool full,bool hd) { row.dispatch<8>(full,hd); }
}
#endif
