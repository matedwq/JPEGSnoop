#include "../source/UnifiedSignatureScanner.h"
#include <algorithm>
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
        if (index.HasCandidates(family) !=
            (index.saturated[f] || !hits.empty())) return 4;
        std::printf("family %s %llu %llu %u\n", modernscan::Name(family),
            static_cast<unsigned long long>(index.Count(family)),
            static_cast<unsigned long long>(index.occupiedBlocks[f]),
            index.saturated[f] ? 1u : 0u);
        if (!index.saturated[f]) {
            for (auto position : hits) {
                const std::uint64_t base = (position / (1024u * 1024u)) * (1024u * 1024u);
                if (!index.MayContain(family, base, base + 1024u * 1024u)) return 3;
                // The cached bitmap and exact offset search must agree, even
                // on partially filled final blocks and empty neighboring ones.
                const std::uint64_t boundedEnd = std::min<std::uint64_t>(
                    index.inputBytes, base + 1024u * 1024u);
                if (!index.MayContain(family, base, boundedEnd)) return 5;
                std::printf("hit %s %llu\n", modernscan::Name(family),
                    static_cast<unsigned long long>(position));
            }
            if (index.inputBytes <= 64ULL * 1024 * 1024) {
                constexpr std::uint64_t step = 1024ULL * 1024;
                for (std::uint64_t base = 0; base < index.inputBytes; base += step) {
                    const std::uint64_t end = std::min<std::uint64_t>(
                        index.inputBytes, base + step);
                    const auto first = std::lower_bound(hits.begin(), hits.end(), base);
                    const bool expected = first != hits.end() && *first < end;
                    if (index.MayContain(family, base, end) != expected) return 6;
                    // The fallback must remain exact for unaligned ranges.
                    const auto tail = std::lower_bound(hits.begin(), hits.end(), base + 1);
                    if (index.MayContain(family, base + 1, end) !=
                        (tail != hits.end() && *tail < end)) return 7;
                }
            }
        }
    }
    return 0;
}
