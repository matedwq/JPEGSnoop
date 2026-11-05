// Compile a CLI with -DUNIFIED_SCAN_CLI and UnifiedSignatureScanner.cpp
// to run the identical carver on a pre-indexed source. With no macro, the
// old full-scan CLI remains the control group for byte-exact parity tests.
#pragma once

#include "../source/UnifiedSignatureScanner.h"
#include <cstdlib>
#include <stdexcept>

// Portable test-only size cap. Normal CLI callers keep the original unlimited
// behavior, so existing reference and parity tests are not affected.
inline std::uint64_t TestExportLimitBytes()
{
    const char* requested = std::getenv("JPEGSNOOP_TEST_EXPORT_LIMIT_BYTES");
    return requested ? static_cast<std::uint64_t>(std::strtoull(requested, nullptr, 10)) : 0;
}

inline std::uint64_t TestMinExportBytes()
{
    const char* requested = std::getenv("JPEGSNOOP_TEST_EXPORT_MIN_BYTES");
    return requested ? static_cast<std::uint64_t>(std::strtoull(requested, nullptr, 10)) : 0;
}

inline const modernscan::Index* ConfigureUnifiedIndex(
    const std::wstring& path, modernscan::Index& index)
{
#ifdef UNIFIED_SCAN_CLI
    modernscan::Statistics scan;
    if (!modernscan::ScanFile(path, index, scan))
        throw std::runtime_error(scan.error);
    return &index;
#else
    (void)path;
    (void)index;
    return nullptr;
#endif
}
