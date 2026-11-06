// Actual-module regression driver; GNU --wrap=fread injects a persistent read fault.
#if defined(_WIN32) && !defined(NOMINMAX)
#define NOMINMAX
#endif
#include "../source/JpegCarver.h"
#include "../source/JpegIntegrity.h"
#include "../source/JpegRepair.h"
#include <cstdio>
#include <cstdlib>
#include <new>
#include <string>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#include <objbase.h>
#endif

static bool allocationFaultArmed = false;
static unsigned allocationFaultCount = 0;
static std::size_t allocationFaultBytes = 0;

// Isolated test-only failure at the first reusable export scratch allocation.
// MSVC STL adds alignment/metadata bytes for large vector allocations, unlike
// libstdc++, so compare against the scratch threshold rather than its exact size.
// A missing-EOI source reaches this allocation after opening its private repair file.
void* operator new(std::size_t bytes)
{
    if (allocationFaultArmed && bytes >= 1024u * 1024u &&
        std::getenv("JPEGSNOOP_REGRESSION_ALLOC_FAULT")) {
        ++allocationFaultCount;
        allocationFaultBytes = bytes;
        throw std::bad_alloc();
    }
    if (void* allocation = std::malloc(bytes ? bytes : 1)) return allocation;
    throw std::bad_alloc();
}

void operator delete(void* allocation) noexcept { std::free(allocation); }
void operator delete(void* allocation, std::size_t) noexcept { std::free(allocation); }

#ifdef JPEG_REGRESSION_WRAP_FREAD
extern "C" std::size_t __real_fread(void*, std::size_t, std::size_t, FILE*);
extern "C" std::size_t __wrap_fread(void* p, std::size_t size, std::size_t n, FILE* f)
{
    static unsigned reads = 0;
    if (std::getenv("JPEGSNOOP_REGRESSION_READ_FAULT") && ++reads >= 2)
        return 0;
    return __real_fread(p, size, n, f);
}
#endif

static std::wstring Wide(const char* text)
{
    const std::string value(text);
    return std::wstring(value.begin(), value.end());
}

int main(int argc, char** argv)
{
    if (argc < 2) return 2;
    const std::string mode(argv[1]);
    if (mode == "platform" && argc == 2) {
#ifdef _WIN32
        std::printf("native_wic=1\n");
#else
        std::printf("native_wic=0\n");
#endif
        return 0;
    }
    if (mode == "integrity" && argc == 3) {
        modernjpeg::IntegrityResult result;
        const bool ok = modernjpeg::AnalyzeIntegrity(Wide(argv[2]), result);
        std::printf("ok=%u verdict=%s complete=%u width=%u height=%u decoder=%s accepted_rows=%u decoded_rows=%llu\n", ok ? 1u : 0u,
            result.verdict.c_str(), result.structureComplete ? 1u : 0u,
            result.width, result.height, result.decoder.c_str(),
            result.decoderAcceptedAllRows ? 1u : 0u,
            static_cast<unsigned long long>(result.decodedRows));
        return 0;
    }
    if (mode == "wic-sequence" && argc == 4) {
        modernjpeg::IntegrityResult first, rejected, again;
        const bool one = modernjpeg::AnalyzeIntegrity(Wide(argv[2]), first);
        const bool two = modernjpeg::AnalyzeIntegrity(Wide(argv[3]), rejected);
        const bool three = modernjpeg::AnalyzeIntegrity(Wide(argv[2]), again);
        std::printf("ok=%u first=%s rejected=%s rejected_decoder=%s rejected_rows=%u again=%s\n",
            one && two && three ? 1u : 0u, first.verdict.c_str(), rejected.verdict.c_str(),
            rejected.decoder.c_str(), rejected.decoderAcceptedAllRows ? 1u : 0u,
            again.verdict.c_str());
        return 0;
    }
#ifdef _WIN32
    if (mode == "wic-sta-sequence" && argc == 3) {
        // This process has not used WIC before its external caller enters STA.
        // The cached context must own its own COM reference after that caller exits.
        const HRESULT external = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
        modernjpeg::IntegrityResult first, again;
        bool one = false, two = false;
        HRESULT remaining = E_FAIL;
        if (SUCCEEDED(external)) {
            one = modernjpeg::AnalyzeIntegrity(Wide(argv[2]), first);
            CoUninitialize(); // Balance only the external caller's original reference.
            two = modernjpeg::AnalyzeIntegrity(Wide(argv[2]), again);
            remaining = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
            if (SUCCEEDED(remaining)) CoUninitialize(); // Balance this test's final probe.
        }
        std::printf("ok=%u init_ok=%u init_fresh=%u first=%s again=%s owned_reference=%u\n",
            one && two ? 1u : 0u, SUCCEEDED(external) ? 1u : 0u,
            external == S_OK ? 1u : 0u, first.verdict.c_str(), again.verdict.c_str(),
            remaining == S_FALSE ? 1u : 0u);
        // At thread exit the cached factory is released, then its COM reference is balanced.
        return 0;
    }
#endif
    if (mode == "repair" && argc == 6) {
        modernjpeg::RepairResult result;
        const bool ok = modernjpeg::RepairExistingJpeg(Wide(argv[2]), Wide(argv[3]),
            result, nullptr, std::strtoull(argv[5], nullptr, 10),
            std::strtoull(argv[4], nullptr, 10));
        std::printf("ok=%u status=%s before=%s after=%s after_complete=%u after_rows=%u after_decoder=%s\n",
            ok ? 1u : 0u, result.status.c_str(), result.before.verdict.c_str(),
            result.after.verdict.c_str(), result.after.structureComplete ? 1u : 0u,
            result.after.decoderAcceptedAllRows ? 1u : 0u, result.after.decoder.c_str());
        if (!result.outputPath.empty()) {
            const std::string path(result.outputPath.begin(), result.outputPath.end());
            std::printf("path=%s\n", path.c_str());
        }
        return ok ? 0 : 1;
    }
    if (mode == "repair-alloc-fault" && argc == 4) {
        bool caught = false;
        allocationFaultArmed = true;
        try {
            modernjpeg::RepairResult result;
            modernjpeg::RepairExistingJpeg(Wide(argv[2]), Wide(argv[3]), result);
        } catch (const std::bad_alloc&) {
            caught = true;
        }
        allocationFaultArmed = false;
        std::printf("caught_bad_alloc=%u injected=%u allocation_bytes=%llu\n",
            caught ? 1u : 0u, allocationFaultCount,
            static_cast<unsigned long long>(allocationFaultBytes));
        return 0;
    }
    if (mode == "recover" && argc == 8) {
        modernscan::Index index;
        modernscan::Statistics scan;
        const bool indexed = std::strtoul(argv[7], nullptr, 10) != 0;
        if (indexed && !modernscan::ScanFile(Wide(argv[2]), index, scan)) return 3;
        modernjpeg::Statistics result;
        std::vector<std::wstring> paths;
        const bool ok = modernjpeg::RecoverFile(Wide(argv[2]), Wide(argv[3]),
            Wide(argv[4]), result, &paths, indexed ? &index : nullptr,
            std::strtoull(argv[6], nullptr, 10), std::strtoull(argv[5], nullptr, 10));
        std::printf("ok=%u complete=%llu partial=%llu dubious=%llu rejected=%llu skipped=%llu report_warning=%u\n",
            ok ? 1u : 0u, static_cast<unsigned long long>(result.recovered),
            static_cast<unsigned long long>(result.incomplete),
            static_cast<unsigned long long>(result.dubious),
            static_cast<unsigned long long>(result.rejected),
            static_cast<unsigned long long>(result.skippedSize),
            result.reportError.empty() ? 0u : 1u);
        for (const auto& path : paths) {
            const std::string narrow(path.begin(), path.end());
            std::printf("path=%s\n", narrow.c_str());
        }
        return ok ? 0 : 1;
    }
    return 2;
}
