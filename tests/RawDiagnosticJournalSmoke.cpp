#include "RawDiagnosticJournal.h"
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <string>

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    namespace fs = std::filesystem;
    const fs::path root = fs::u8path(argv[1]);
    fs::create_directories(root);
    rawdiagnostic::Options options;
    options.build = "journal-smoke";
    options.source = "D:\\quoted\"\nsource.sys";
    options.batchFormats = "*"; options.minimum = 2048;
    options.maximum = 200ULL * 1024 * 1024; options.inputBytes = 4831838208ULL;
    options.partBytes = 8192; options.intervalMs = 0;
    rawdiagnostic::Journal journal;
    if (!journal.Open((root / "journal.jsonl").wstring(), options)) return 3;
    modernraw::Progress progress;
    progress.stage = "subifds"; progress.inputBytes = options.inputBytes;
    progress.candidateActive = true; progress.candidateOffset = 454807548;
    progress.ifdOffset = 685903943; progress.arrayCount = 939524312;
    progress.tag = 330; progress.valueType = 4; progress.valueUnit = 4;
    progress.valueCount = 939524312; progress.valueBytes = progress.valueCount * 4;
    progress.firstPointerCount = 2;
    progress.firstPointerValues[0] = 0; progress.firstPointerActions[0] = 1;
    progress.firstPointerValues[1] = 32; progress.firstPointerActions[1] = 5;
    const bool live = argc > 2 && std::string(argv[2]) == "live";
    for (unsigned i = 0; i < (live ? 1u : 200u); ++i) {
        progress.arrayIndex = i;
        progress.pointersRead = i;
        journal.Observe(progress);
        if (journal.Failed()) return 4;
    }
    if (live) {
        // Deliberately exit without fclose/destructors after the parent has
        // checked the still-open files. Persistence must come from row flushes.
        std::cout << "READY\n" << std::flush;
        std::string command; std::getline(std::cin, command);
        std::_Exit(0);
    }
    modernraw::Statistics statistics;
    statistics.complete = 17; statistics.inputBytes = options.inputBytes;
    journal.Finish(statistics);
    modernraw::Recovered image;
    image.inspection.format = "ORF"; image.inspection.bytes = 8290;
    journal.Repair(image, true); journal.Repair(image, false); journal.StageEnd();
    return journal.Failed() ? 5 : 0;
}
