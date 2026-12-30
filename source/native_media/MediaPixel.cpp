// JPEGsnoop viewer adapter. GPL-2.0-or-later.
#include "upstream/pixel_ops.hpp"

namespace cpv {
#ifdef CPV_ARM64
// The application owns the worker pool. Permit no nested decoder workers.
unsigned arm_decode_capacity() noexcept { return 1; }
#endif
namespace pixel_ops {
void expand24(const std::uint8_t* src,std::uint8_t* dst,std::size_t count,bool rgb) noexcept {
    for (std::size_t x=0;x<count;++x) {
        const auto* p=src+x*3;
        auto* pixel=dst+x*4;
        pixel[0]=p[rgb ? 2 : 0];
        pixel[1]=p[1];
        pixel[2]=p[rgb ? 0 : 2];
        pixel[3]=255;
    }
}
}
}
