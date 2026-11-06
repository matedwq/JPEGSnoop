// Regression driver: one exact-content registry shared across multiple sources.
#include "../source/ExtraImageRecovery.h"
#include "../source/SafeExport.h"
#include "UnifiedIndexCliSupport.h"
#include <cstdio>
#include <filesystem>
#include <sstream>
#include <string>
#include <vector>

static std::wstring Wide(const char* value) {
    const std::string s(value);
    return std::wstring(s.begin(), s.end());
}
int main(int argc, char** argv) {
    if (argc < 4) return 2;
    const std::filesystem::path output(argv[1]);
    std::vector<std::string> formats;
    std::istringstream names(argv[2]);
    for (std::string name; std::getline(names, name, ',');) {
        formats.push_back(name);
        std::filesystem::create_directories(output / name);
    }
    safeexport::ExactContentIndex exact;
    for (const char* format : {"JP2", "J2K"}) {
        const auto folder = output / format;
        if (!std::filesystem::exists(folder)) continue;
        for (const auto& entry : std::filesystem::recursive_directory_iterator(folder))
            if (entry.is_regular_file()) exact.AddExisting(entry.path().wstring());
    }
    for (int i = 3; i < argc; ++i) {
        const auto prefix = output / ("input" + std::to_string(i - 2));
        modernextra::Statistics stats;
        modernscan::Index index;
        const auto signatures = ConfigureUnifiedIndex(Wide(argv[i]), index);
        std::vector<modernextra::Recovered> recovered;
        if (!modernextra::CarveFile(Wide(argv[i]), prefix.wstring(), L"", formats,
            stats, &recovered, signatures, TestExportLimitBytes(),
            TestMinExportBytes(), &exact)) {
            std::fprintf(stderr, "%s\n", stats.error.c_str());
            return 1;
        }
        for (const auto& image : recovered) {
            const std::string path(image.path.begin(), image.path.end());
            std::printf("original\t%s\t%s\t%s\t%llu\n", path.c_str(),
                image.inspection.format.c_str(), image.inspection.verdict.c_str(),
                static_cast<unsigned long long>(image.inspection.sourceOffset));
        }
        std::printf("duplicates\t%llu\n", static_cast<unsigned long long>(stats.duplicates));
    }
}
