// Test-only access to the real TIFF parser, including frozen-source builds.
#ifndef TIFF_TRAVERSAL_SOURCE
#define TIFF_TRAVERSAL_SOURCE "../source/TiffDngRecovery.cpp"
#endif
#include TIFF_TRAVERSAL_SOURCE
#include <cstdlib>
#include <filesystem>

void PrintInspection(const moderntiff::Inspection& i)
{
    std::printf("\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%llu\t%llu\t%llu\t%u\t%s\t%s\n",
        i.tiffHeader, i.bigTiff, i.littleEndian, i.dng, i.hasImageData,
        i.complete, i.exportRangeFallback, i.invalidNextIfd, i.otherDamage,
        i.width, i.height, i.ifds, static_cast<unsigned long long>(i.segments),
        static_cast<unsigned long long>(i.bytes), static_cast<unsigned long long>(i.sourceOffset),
        i.brokenNextPointerBytes, i.verdict.c_str(), i.detail.c_str());
    std::printf("link\t%llu\n", static_cast<unsigned long long>(i.brokenNextPointerOffset));
}

int main(int argc, char** argv)
{
    namespace fs = std::filesystem;
    try {
#ifdef JPEGSNOOP_TRAVERSAL_TESTING
        if (const char* fail = std::getenv("TIFF_FAIL_AFTER"))
            RecoveryTraversal::Testing::FailAfter(std::strtoll(fail, nullptr, 10));
#endif
#ifdef TIFF_INITIAL_IFD_PROOF
        if (argc == 5 && std::string(argv[1]) == "--initial-proof") {
            auto file = moderntiff::Open(fs::u8path(argv[2]).wstring(), L"rb");
            std::uint64_t bytes = 0;
            if (!file || !moderntiff::FileSize(file.get(), bytes)) return 3;
            std::printf("proof\t%d\n", moderntiff::InitialIfdExceedsMaximum(file.get(),
                std::strtoull(argv[3], nullptr, 10), bytes, std::strtoull(argv[4], nullptr, 10)));
            return 0;
        }
#endif
        if (argc == 4 && std::string(argv[1]) == "--inspect") {
            FILE* file = std::fopen(argv[2], "rb");
            if (!file) return 3;
            std::uint64_t size = 0;
            if (!moderntiff::FileSize(file, size)) { std::fclose(file); return 3; }
            auto inspection = moderntiff::Parse(file, 0, size, false, std::atoi(argv[3]) != 0);
            std::fclose(file);
            std::printf("inspection"); PrintInspection(inspection);
            return 0;
        }
        // INPUT OUTPUT MAX MIN REPAIR INDEX TIFF DNG
        if (argc != 9) return 64;
        const auto input = fs::u8path(argv[1]), output = fs::u8path(argv[2]);
        fs::create_directories(output);
        const auto maximum = std::strtoull(argv[3], nullptr, 10);
        const auto minimum = std::strtoull(argv[4], nullptr, 10);
        modernscan::Index index;
        modernscan::Statistics scan;
        const modernscan::Index* hints = nullptr;
        if (const char* known = std::getenv("TIFF_TRAVERSAL_HINTS")) {
            // Test-only exact hints for sparse witnesses; no full-input indexing claim.
            index.inputBytes = fs::file_size(input);
            auto& hits = index.offsets[static_cast<unsigned>(modernscan::Family::Tiff)];
            std::string csv(known);
            for (std::size_t begin = 0; begin < csv.size();) {
                const auto end = csv.find(',', begin);
                hits.push_back(std::strtoull(csv.substr(begin, end - begin).c_str(), nullptr, 10));
                if (end == std::string::npos) break;
                begin = end + 1;
            }
            std::sort(hits.begin(), hits.end());
            hints = &index;
        } else if (std::atoi(argv[6])) {
            if (!modernscan::ScanFile(input.wstring(), index, scan)) return 4;
            hints = &index;
        }
        moderntiff::Statistics stats;
        std::vector<moderntiff::Recovered> images;
        const bool okay = moderntiff::CarveFile(input.wstring(), (output / "tiff").wstring(),
            (output / "dng").wstring(), std::wstring(), std::atoi(argv[7]) != 0,
            std::atoi(argv[8]) != 0, true, stats, &images, hints, maximum, minimum);
        if (!okay) { std::fprintf(stderr, "%s\n", stats.error.c_str()); return 2; }
        unsigned ordinal = 0;
        for (const auto& image : images) {
            std::printf("original\t%s", fs::path(image.path).filename().u8string().c_str());
            PrintInspection(image.inspection);
            if (std::atoi(argv[5])) {
                moderntiff::RepairResult fixed;
                if (!moderntiff::AttemptRepair(image, (output / ("repair_" + std::to_string(++ordinal))).wstring(),
                    fixed, maximum, minimum)) return 5;
                std::printf("repair\t%s\t%s\t%s\n", fixed.status.c_str(), fixed.method.c_str(),
                    fs::path(fixed.outputPath).filename().u8string().c_str());
            }
        }
        std::printf("stats\t%llu\t%llu\t%llu\t%llu\t%llu\t%llu\n",
            static_cast<unsigned long long>(stats.candidates), static_cast<unsigned long long>(stats.rejected),
            static_cast<unsigned long long>(stats.skippedSize), static_cast<unsigned long long>(stats.recovered),
            static_cast<unsigned long long>(stats.partial), static_cast<unsigned long long>(stats.exportedBytes));
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "TIFF traversal failed: %s\n", error.what());
#ifdef JPEGSNOOP_TRAVERSAL_TESTING
        if (RecoveryTraversal::Testing::LiveTemporaryFiles() != 0) return 7;
        std::fprintf(stderr, "scratch_cleanup=0\n");
#endif
        return 6;
    }
}
