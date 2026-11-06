// Range-aware runtime probe; compiles unchanged against frozen 59b3.
#include "CameraRawRecovery.h"
#include "UnifiedSignatureScanner.h"
#ifdef RAW_DIAGNOSTIC_CLI
#include "RawDiagnosticJournal.h"
#endif

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

namespace {
struct Observation {
    std::uint64_t calls = 0, cuts = 0, enters = 0, leaves = 0;
    std::uint64_t arrayIndex = 0, arrayCount = 0;
#ifdef RAW_DIAGNOSTIC_CLI
    rawdiagnostic::Journal journal;
#endif
};

void Observe(const modernraw::Progress& p, void* opaque)
{
    Observation& state = *static_cast<Observation*>(opaque);
#ifdef RAW_DIAGNOSTIC_CLI
    state.journal.Observe(p);
#endif
    ++state.calls;
    state.arrayIndex = (std::max)(state.arrayIndex, p.arrayIndex);
    state.arrayCount = (std::max)(state.arrayCount, p.arrayCount);
    if (!std::strcmp(p.stage, "candidate-enter")) ++state.enters;
    if (!std::strcmp(p.stage, "candidate-leave")) ++state.leaves;
    if (!std::strcmp(p.stage, "export-limit")) {
        ++state.cuts;
        std::printf("cut\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\t%u",
            static_cast<unsigned long long>(p.candidateOffset),
            static_cast<unsigned long long>(p.ifdOffset),
            static_cast<unsigned long long>(p.entryIndex),
            static_cast<unsigned long long>(p.entryCount),
            static_cast<unsigned long long>(p.arrayIndex),
            static_cast<unsigned long long>(p.arrayCount), p.legacySpan ? 1u : 0u);
#ifdef RAW_RANGE_BUDGET_CURRENT
        std::printf("\t%u\t%llu\t%llu", p.exportLimitReached ? 1u : 0u,
            static_cast<unsigned long long>(p.exportLimitBytes),
            static_cast<unsigned long long>(p.exportSpanLowerBound));
#endif
        std::printf("\n");
        std::fflush(stdout);
    }
}
}

int main(int argc, char** argv)
{
    // INPUT OUTPUT_DIRECTORY FORMAT_CSV REPAIR INDEX MAX_BYTES MIN_BYTES
#ifdef RAW_DIAGNOSTIC_CLI
    if (argc != 8 && argc != 9) return 2;
#else
    if (argc != 8) return 2;
#endif
    namespace fs = std::filesystem;
    const fs::path input = fs::u8path(argv[1]), output = fs::u8path(argv[2]);
    fs::create_directories(output);
    for (const char* label : {"NEF", "CR2", "ARW", "RAF", "ORF", "RW2", "PEF", "SRW", "CR3"})
        fs::create_directories(output / label);
    std::vector<std::string> formats;
    const std::string csv(argv[3]);
    for (std::size_t begin = 0; begin < csv.size();) {
        const std::size_t end = csv.find(',', begin);
        formats.push_back(csv.substr(begin, end == std::string::npos ? end : end - begin));
        if (end == std::string::npos) break;
        begin = end + 1;
    }
    const bool repair = std::atoi(argv[4]) != 0;
    const std::uint64_t maximum = std::strtoull(argv[6], nullptr, 10);
    const std::uint64_t minimum = std::strtoull(argv[7], nullptr, 10);
    modernscan::Index index;
    modernscan::Statistics scan;
    const modernscan::Index* hints = nullptr;
    if (std::atoi(argv[5])) {
        if (!modernscan::ScanFile(input.wstring(), index, scan)) return 4;
        hints = &index;
    }
    modernraw::Statistics stats;
    std::vector<modernraw::Recovered> originals;
    Observation observed;
#ifdef RAW_DIAGNOSTIC_CLI
    const int diagnosticMode = argc == 9 ? std::atoi(argv[8]) : 1;
    rawdiagnostic::Options options;
    options.build = "diagnostic-regression";
    options.source = input.u8string(); options.batchFormats = csv;
    options.inputBytes = fs::file_size(input); options.minimum = minimum; options.maximum = maximum;
    options.repair = repair; options.indexed = hints != nullptr;
    if (diagnosticMode) observed.journal.Open((output /
        (diagnosticMode == 2 ? "missing/diagnostic.jsonl" : "diagnostic.jsonl")).wstring(), options);
#endif
    const bool ok = modernraw::CarveFile(input.wstring(), (output / "original").wstring(),
        (output / "report.txt").wstring(), formats, repair, stats, &originals,
        hints, maximum, minimum, &Observe, &observed);
#ifdef RAW_DIAGNOSTIC_CLI
    observed.journal.Finish(stats);
#endif
    if (!ok) std::fprintf(stderr, "RAW failed: %s\n", stats.error.c_str());
    unsigned ordinal = 0;
    for (const auto& item : originals) {
        const auto& i = item.inspection;
        std::printf("original\t%s\t%s\t%s\t%llu\t%llu\t%u\t%u\t%u\t%u\t%u\t%llu\t%u\t%u\t%u\t%u\t%u\t%u\n",
            fs::path(item.path).u8string().c_str(), i.format.c_str(), i.verdict.c_str(),
            static_cast<unsigned long long>(i.sourceOffset), static_cast<unsigned long long>(i.bytes),
            i.width, i.height, i.ifds, i.segments, i.complete ? 1u : 0u,
            static_cast<unsigned long long>(i.brokenNextPointerOffset), i.brokenNextPointerBytes,
            i.invalidNextIfd ? 1u : 0u, i.damaged ? 1u : 0u, i.exportRangeFallback ? 1u : 0u,
            i.hasRawData ? 1u : 0u, ++ordinal);
        if (repair) {
            modernraw::RepairResult fixed;
            if (!modernraw::AttemptRepair(item, (output / ("repair_" + std::to_string(ordinal))).wstring(),
                fixed, maximum, minimum)) return 3;
            if (!fixed.outputPath.empty())
                std::printf("repair\t%s\t%s\t%s\t%u\n", fs::path(fixed.outputPath).u8string().c_str(),
                    fixed.status.c_str(), fixed.method.c_str(), ordinal);
        }
    }
    std::printf("stats\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\n",
        static_cast<unsigned long long>(stats.candidates), static_cast<unsigned long long>(stats.rejected),
        static_cast<unsigned long long>(stats.complete), static_cast<unsigned long long>(stats.partial),
        static_cast<unsigned long long>(stats.skippedSize), static_cast<unsigned long long>(stats.exportedBytes));
    std::printf("observe\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\n",
        static_cast<unsigned long long>(observed.calls), static_cast<unsigned long long>(observed.cuts),
        static_cast<unsigned long long>(observed.enters), static_cast<unsigned long long>(observed.leaves),
        static_cast<unsigned long long>(observed.arrayIndex), static_cast<unsigned long long>(observed.arrayCount));
    return ok ? 0 : 1;
}
