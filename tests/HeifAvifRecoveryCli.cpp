#include "../source/HeifAvifRecovery.h"
#include "UnifiedIndexCliSupport.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static std::wstring Wide(const char* s)
{
    return std::wstring(s, s + std::strlen(s));
}

int main(int argc, char** argv)
{
    if (argc < 6) return 2;
    std::vector<std::string> formats;
    for (int i = 5; i < argc; ++i) formats.push_back(argv[i]);
    modernheif::Statistics stats;
    modernscan::Index index;
    const auto signatures = ConfigureUnifiedIndex(Wide(argv[1]), index);
    std::vector<modernheif::Recovered> outputs;
    if (!modernheif::CarveFile(Wide(argv[1]), Wide(argv[2]), Wide(argv[3]),
        formats, true, stats, &outputs, signatures, TestExportLimitBytes(),
        TestMinExportBytes())) {
        std::fprintf(stderr, "%s\n", stats.error.c_str());
        return 1;
    }
    for (const auto& entry : outputs) {
        const std::string path(entry.path.begin(), entry.path.end());
        std::printf("original %s %s %s %llu\n", path.c_str(),
            entry.inspection.format.c_str(), entry.inspection.verdict.c_str(),
            static_cast<unsigned long long>(entry.inspection.sourceOffset));
        if (std::getenv("JPEGSNOOP_TEST_VERIFY_EXPORTED_HEIF")) {
            std::string backend;
            const std::string verified = modernheif::VerifyImage(entry.path, &backend);
            std::printf("verified %s %s\n", verified.c_str(), backend.c_str());
        }
        modernheif::RepairResult repair;
        if (!modernheif::AttemptRepair(entry, Wide(argv[4]), repair,
            TestExportLimitBytes(), TestMinExportBytes())) return 3;
        if (!repair.outputPath.empty()) {
            const std::string fixed(repair.outputPath.begin(), repair.outputPath.end());
            std::printf("repaired %s %s %s\n", fixed.c_str(),
                repair.status.c_str(), repair.method.c_str());
        }
    }
    return 0;
}
