// The qualified JpegCarver CPUID/OS-state guard, independent of recovery I/O.
// GPL-2.0-or-later.
#include "CpuFeatures.h"
#if defined(_MSC_VER) && defined(_M_X64)
#include <intrin.h>
#endif

namespace jpegsnoop::forensic {
bool CanUseAvx2() noexcept {
#if defined(_MSC_VER) && defined(_M_X64)
    int cpu[4] = {};
    __cpuid(cpu, 1);
    if (!(cpu[2] & (1 << 27)) || !(cpu[2] & (1 << 28))) return false;
    if ((_xgetbv(0) & 0x6) != 0x6) return false;
    __cpuidex(cpu, 7, 0);
    return (cpu[1] & (1 << 5)) != 0;
#else
    return false;
#endif
}
}
