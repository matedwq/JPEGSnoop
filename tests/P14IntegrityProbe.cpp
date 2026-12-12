// Test-only full semantic result serialization (timing intentionally separate).
#include "JpegIntegrity.h"
#include <cstdio>
int wmain(int argc, wchar_t** argv) {
    for(int i=1;i<argc;++i) {
        modernjpeg::IntegrityResult r;
        const bool ok=modernjpeg::AnalyzeIntegrity(argv[i],r);
        std::printf("%u|%llu|%llu|%u|%u|%u|%u|%u|%u|%u|%llu|%u|%u|%u|%s|%s|%s\t%.6f\t%.6f\t%.6f\n",
            unsigned(ok), static_cast<unsigned long long>(r.bytes), static_cast<unsigned long long>(r.errorOffset),
            r.width,r.height,r.markerSegments,r.scans,r.restartMarkers,r.quantizationTables,r.huffmanTables,
            static_cast<unsigned long long>(r.decodedRows),unsigned(r.hasEndMarker),unsigned(r.structureComplete),
            unsigned(r.decoderAcceptedAllRows),r.verdict.c_str(),r.decoder.c_str(),r.detail.c_str(),
            r.structureMs,r.decoderMs,r.totalMs);
    }
    return 0;
}
