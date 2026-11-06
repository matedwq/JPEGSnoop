// Portable PNG lossless-export and interrupted-repair driver.
#include "../source/PngRecovery.h"
#include "UnifiedIndexCliSupport.h"
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
static std::wstring Wide(const char* value) {
    const std::string s(value);
    return std::wstring(s.begin(), s.end());
}
int main(int argc, char** argv) {
    if (argc != 6 && argc != 7) return 2;
    const auto minimum = std::strtoull(argv[4], nullptr, 10);
    const auto maximum = std::strtoull(argv[5], nullptr, 10);
    modernpng::Statistics stats;
    modernscan::Index index;
    const auto signatures = ConfigureUnifiedIndex(Wide(argv[1]), index);
    std::vector<modernpng::Recovered> images;
    if (!modernpng::CarveFile(Wide(argv[1]), Wide(argv[2]), L"", true, true,
        true, stats, &images, signatures, maximum, minimum)) {
        std::fprintf(stderr, "%s\n", stats.error.c_str());
        return 1;
    }
    for (auto& image : images) {
        const std::string path(image.path.begin(), image.path.end());
        std::printf("original\t%s\t%s\t%llu\t%d\t%d\n", path.c_str(),
            image.inspection.verdict.c_str(),
            static_cast<unsigned long long>(image.inspection.bytes),
            image.inspection.hasImageData, image.inspection.truncatedChunk);
        std::fflush(stdout);
        if (argc == 7 && !image.inspection.corrections.empty()) {
            // Repeating a genuine correction gives the parent enough time
            // to interrupt real repair I/O without production test hooks.
            image.inspection.corrections.resize(1000000, image.inspection.corrections.front());
        }
        modernpng::RepairResult repaired;
        if (!modernpng::AttemptRepair(image, Wide(argv[3]), repaired, maximum, minimum)) {
            std::fprintf(stderr, "%s\n", repaired.detail.c_str());
            return 3;
        }
        const std::string repairedPath(repaired.outputPath.begin(), repaired.outputPath.end());
        std::printf("repair\t%s\t%s\n", repaired.status.c_str(), repairedPath.c_str());
    }
}
