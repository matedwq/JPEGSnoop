#include "../source/UnifiedSignatureScanner.h"
#include <cstdio>
#include <string>

int main(int argc, char** argv)
{
    if (argc != 2) return 2;
    const std::string input(argv[1]);
    modernscan::Index index;
    modernscan::Statistics scan;
    if (!modernscan::ScanFile(std::wstring(input.begin(), input.end()), index, scan)) {
        std::fprintf(stderr, "%s\n", scan.error.c_str());
        return 1;
    }
    std::printf("source_bytes %llu\n", static_cast<unsigned long long>(scan.inputBytes));
    std::printf("blocks %llu\n", static_cast<unsigned long long>(scan.scanBlocks));
    for (unsigned f = 0; f < modernscan::kFamilies; ++f) {
        const auto family = static_cast<modernscan::Family>(f);
        const auto& hits = index.offsets[f];
        std::printf("family %s %llu %llu %u\n", modernscan::Name(family),
            static_cast<unsigned long long>(index.Count(family)),
            static_cast<unsigned long long>(index.occupiedBlocks[f]),
            index.saturated[f] ? 1u : 0u);
        if (!index.saturated[f]) {
            for (auto position : hits) {
                const std::uint64_t base = (position / (1024u * 1024u)) * (1024u * 1024u);
                if (!index.MayContain(family, base, base + 1024u * 1024u)) return 3;
                std::printf("hit %s %llu\n", modernscan::Name(family),
                    static_cast<unsigned long long>(position));
            }
        }
    }
    return 0;
}
