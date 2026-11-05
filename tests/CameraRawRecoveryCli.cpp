#include "../source/CameraRawRecovery.h"
#include "UnifiedIndexCliSupport.h"

#include <cstdio>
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
    const std::wstring input = Wide(argv[1]);
    const std::wstring prefix = Wide(argv[2]);
    const std::wstring log = Wide(argv[3]);
    const std::wstring repairPrefix = Wide(argv[4]);
    std::vector<std::string> formats;
    for (int i = 5; i < argc; ++i) formats.push_back(argv[i]);
    modernraw::Statistics stats;
    modernscan::Index index;
    const auto signatures = ConfigureUnifiedIndex(input, index);
    std::vector<modernraw::Recovered> outputs;
    if (!modernraw::CarveFile(input, prefix, log, formats, true, stats, &outputs,
        signatures, TestExportLimitBytes(), TestMinExportBytes())) {
        std::fprintf(stderr, "RAW carving failed: %s\n", stats.error.c_str());
        return 1;
    }
    for (const auto& entry : outputs) {
        const std::string path(entry.path.begin(), entry.path.end());
        std::printf("original %s %s %s %llu\n", path.c_str(),
            entry.inspection.format.c_str(), entry.inspection.verdict.c_str(),
            static_cast<unsigned long long>(entry.inspection.sourceOffset));
        modernraw::RepairResult result;
        if (!modernraw::AttemptRepair(entry, repairPrefix, result,
            TestExportLimitBytes(), TestMinExportBytes())) return 3;
        if (!result.outputPath.empty()) {
            const std::string recovered(result.outputPath.begin(), result.outputPath.end());
            std::printf("repaired %s %s %s\n", recovered.c_str(),
                result.status.c_str(), result.method.c_str());
        }
    }
    return 0;
}
