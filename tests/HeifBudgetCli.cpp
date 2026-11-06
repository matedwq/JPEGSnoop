// The same probe builds against frozen b5; only current gets an observer.
#include "HeifAvifRecovery.h"
#include "UnifiedSignatureScanner.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
std::string Hex(const std::string& bytes) {
    std::string text;
    for (unsigned char b : bytes) { text += "0123456789abcdef"[b >> 4]; text += "0123456789abcdef"[b & 15]; }
    return text;
}
#ifdef HEIF_PROGRESS_CURRENT
struct Observer {
    bool throwing = false;
    std::uint64_t calls = 0, cuts = 0, zeros = 0, reads = 0, readBytes = 0, brands = 0;
    static void Observe(const modernheif::Progress& p, void* opaque) {
        auto& self = *static_cast<Observer*>(opaque);
        ++self.calls;
        self.zeros = (std::max)(self.zeros, p.zeroWidthExtents);
        self.reads = p.sourceReadCalls; self.readBytes = p.sourceReadBytes;
        self.brands = (std::max)(self.brands, p.brandsRead);
        if (!std::strcmp(p.stage, "heif-export-limit")) {
            ++self.cuts;
            std::printf("cut\t%llu\t%llu\t%llu\t%u\n",
                static_cast<unsigned long long>(p.candidateOffset),
                static_cast<unsigned long long>(p.exportSpanLowerBound),
                static_cast<unsigned long long>(p.exportLimitBytes), p.legacySpan ? 1u : 0u);
        }
        if (self.throwing) throw std::runtime_error("Injected observer failure");
    }
};
#endif
}

int main(int argc, char** argv) {
    // INPUT OUTPUT MIN_BYTES MAX_BYTES INDEX CALLBACK_MODE
    if (argc != 7) return 2;
    namespace fs = std::filesystem;
    const fs::path input = fs::u8path(argv[1]), output = fs::u8path(argv[2]);
    for (const char* type : {"HEIC", "HEIF", "AVIF"}) fs::create_directories(output / type);
    const auto minimum = std::strtoull(argv[3], nullptr, 10), maximum = std::strtoull(argv[4], nullptr, 10);
    modernscan::Index index;
    modernscan::Statistics scan;
    const modernscan::Index* hints = nullptr;
    if (std::atoi(argv[5])) {
        if (!modernscan::ScanFile(input.wstring(), index, scan)) return 3;
        hints = &index;
    }
    modernheif::Statistics stats;
    std::vector<modernheif::Recovered> originals;
#ifdef HEIF_PROGRESS_CURRENT
    Observer observer; observer.throwing = std::atoi(argv[6]) == 2;
#endif
    if (!modernheif::CarveFile(input.wstring(), (output / "original").wstring(),
        (output / "report.txt").wstring(), {"HEIC", "HEIF", "AVIF"}, false,
        stats, &originals, hints, maximum, minimum
#ifdef HEIF_PROGRESS_CURRENT
        , std::atoi(argv[6]) ? &Observer::Observe : nullptr, &observer
#endif
        )) { std::fprintf(stderr, "%s\n", stats.error.c_str()); return 4; }
    unsigned ordinal = 0;
    for (const auto& image : originals) {
        const auto& p = image.inspection;
        std::printf("original\t%s\t%s\t%s\t%s", fs::path(image.path).u8string().c_str(),
            p.format.c_str(), p.verdict.c_str(), Hex(p.majorBrand).c_str());
        for (const auto value : {p.sourceOffset, p.bytes,
            static_cast<std::uint64_t>(p.complete), static_cast<std::uint64_t>(p.exportRangeFallback),
            static_cast<std::uint64_t>(p.damaged), static_cast<std::uint64_t>(p.hasImageData),
            static_cast<std::uint64_t>(p.brokenLastBoxSize), static_cast<std::uint64_t>(p.shortLastMdatSize),
            static_cast<std::uint64_t>(p.openEndedMdat), static_cast<std::uint64_t>(p.boxes),
            static_cast<std::uint64_t>(p.metaBoxes), static_cast<std::uint64_t>(p.itemExtents),
            p.brokenSizeOffset, static_cast<std::uint64_t>(p.brokenSizeBytes), p.repairTargetEnd,
            p.highestExtentStart, p.highestExtentEnd, static_cast<std::uint64_t>(++ordinal)})
            std::printf("\t%llu", static_cast<unsigned long long>(value));
        std::printf("\n");
        modernheif::RepairResult repair;
        if (!modernheif::AttemptRepair(image, (output / ("repair_" + std::to_string(ordinal))).wstring(),
            repair, maximum, minimum)) return 5;
        if (!repair.outputPath.empty()) std::printf("repair\t%s\t%s\t%u\n",
            fs::path(repair.outputPath).u8string().c_str(), repair.method.c_str(), ordinal);
    }
    std::printf("stats\t%llu\t%llu\t%llu\t%llu\n", static_cast<unsigned long long>(stats.candidates),
        static_cast<unsigned long long>(stats.complete), static_cast<unsigned long long>(stats.partial),
        static_cast<unsigned long long>(stats.exportedBytes));
#ifdef HEIF_PROGRESS_CURRENT
    std::printf("observe\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\n",
        static_cast<unsigned long long>(observer.calls), static_cast<unsigned long long>(observer.cuts),
        static_cast<unsigned long long>(observer.zeros), static_cast<unsigned long long>(observer.reads),
        static_cast<unsigned long long>(observer.readBytes), static_cast<unsigned long long>(observer.brands));
#endif
    return 0;
}
