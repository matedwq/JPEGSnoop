#include "../source/ExtraImageRecovery.h"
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
    modernextra::Statistics stats;
    modernscan::Index index;
    const auto signatures = ConfigureUnifiedIndex(Wide(argv[1]), index);
    std::vector<modernextra::Recovered> recovered;
    if (!modernextra::CarveFile(Wide(argv[1]), Wide(argv[2]), Wide(argv[3]),
        formats, stats, &recovered, signatures, TestExportLimitBytes(),
        TestMinExportBytes())) {
        std::fprintf(stderr, "%s\n", stats.error.c_str());
        return 1;
    }
    for (const auto& image : recovered) {
        const std::string original(image.path.begin(), image.path.end());
        std::printf("original %s %s %s %llu\n", original.c_str(),
            image.inspection.format.c_str(), image.inspection.verdict.c_str(),
            static_cast<unsigned long long>(image.inspection.sourceOffset));
        if (std::getenv("JPEGSNOOP_TEST_VERIFY_EXPORTED_EXTRA"))
            std::printf("verified %s\n", modernextra::VerifyImage(image.path).c_str());
        modernextra::RepairResult repaired;
        if (!modernextra::AttemptRepair(image, Wide(argv[4]), repaired,
            TestExportLimitBytes(), TestMinExportBytes())) return 3;
        if (!repaired.outputPath.empty()) {
            const std::string fixed(repaired.outputPath.begin(),
                repaired.outputPath.end());
            std::printf("repaired %s %s %s\n", fixed.c_str(),
                repaired.status.c_str(), repaired.method.c_str());
        }
    }
    return 0;
}
