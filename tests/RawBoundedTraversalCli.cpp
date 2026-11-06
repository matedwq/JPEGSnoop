// Runtime RAW traversal probe. The same file compiles against frozen 59b and
// the candidate; it deliberately uses only their common public API.
#include "CameraRawRecovery.h"
#include "UnifiedSignatureScanner.h"

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <vector>

int main(int argc, char** argv)
{
    // INPUT OUTPUT_DIRECTORY FORMAT_CSV REPAIR(0/1) INDEX(0/1)
    if (argc != 6) return 2;
    namespace fs = std::filesystem;
    const fs::path input = fs::u8path(argv[1]);
    const fs::path output = fs::u8path(argv[2]);
    fs::create_directories(output);
    const char* labels[] = {"NEF", "CR2", "ARW", "RAF", "ORF", "RW2", "PEF", "SRW", "CR3"};
    for (const char* label : labels) fs::create_directories(output / label);
    std::vector<std::string> formats;
    const std::string csv(argv[3]);
    for (std::size_t begin = 0; begin < csv.size();) {
        const std::size_t end = csv.find(',', begin);
        formats.push_back(csv.substr(begin, end == std::string::npos ? end : end - begin));
        if (end == std::string::npos) break;
        begin = end + 1;
    }
    constexpr std::uint64_t minimum = 2048;
    constexpr std::uint64_t maximum = 200ULL * 1024 * 1024;
    const bool repair = std::atoi(argv[4]) != 0;
    modernscan::Index index;
    modernscan::Statistics scanStats;
    const modernscan::Index* hints = nullptr;
    if (std::atoi(argv[5])) {
        if (!modernscan::ScanFile(input.wstring(), index, scanStats)) {
            std::fprintf(stderr, "index failed: %s\n", scanStats.error.c_str());
            return 4;
        }
        hints = &index;
    }
    modernraw::Statistics stats;
    std::vector<modernraw::Recovered> originals;
    const bool recovered = modernraw::CarveFile(input.wstring(), (output / "original").wstring(),
        (output / "report.txt").wstring(), formats, repair, stats, &originals,
        hints, maximum, minimum);
    if (!recovered) {
        std::fprintf(stderr, "RAW failed: %s\n", stats.error.c_str());
    }
    unsigned ordinal = 0;
    for (const auto& item : originals) {
        const auto& i = item.inspection;
        std::printf("original\t%s\t%s\t%s\t%llu\t%llu\t%u\t%u\t%u\t%u\t%u\t%llu\t%u\t%u\t%u\t%u\t%u\t%u\n",
            fs::path(item.path).u8string().c_str(), i.format.c_str(), i.verdict.c_str(),
            static_cast<unsigned long long>(i.sourceOffset),
            static_cast<unsigned long long>(i.bytes), i.width, i.height, i.ifds, i.segments,
            i.complete ? 1u : 0u, static_cast<unsigned long long>(i.brokenNextPointerOffset),
            i.brokenNextPointerBytes, i.invalidNextIfd ? 1u : 0u,
            i.damaged ? 1u : 0u, i.exportRangeFallback ? 1u : 0u,
            i.hasRawData ? 1u : 0u, ++ordinal);
        std::fflush(stdout);
        if (repair) {
            modernraw::RepairResult fixed;
            if (!modernraw::AttemptRepair(item, (output / ("repair_" + std::to_string(ordinal))).wstring(),
                fixed, maximum, minimum)) return 3;
            if (!fixed.outputPath.empty()) {
                std::printf("repair\t%s\t%s\t%s\t%u\n",
                    fs::path(fixed.outputPath).u8string().c_str(), fixed.status.c_str(),
                    fixed.method.c_str(), ordinal);
                std::fflush(stdout);
            }
        }
    }
    std::printf("stats\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\n",
        static_cast<unsigned long long>(stats.candidates),
        static_cast<unsigned long long>(stats.rejected),
        static_cast<unsigned long long>(stats.complete),
        static_cast<unsigned long long>(stats.partial),
        static_cast<unsigned long long>(stats.skippedSize),
        static_cast<unsigned long long>(stats.exportedBytes));
    return recovered ? 0 : 1;
}
