// Portable developer diagnostic CLI for the streaming carver.
#include "../source/JpegCarver.h"
#include "UnifiedIndexCliSupport.h"
#include <cstdio>
#include <cstdlib>
#include <string>

int main(int argc, char** argv)
{
	if (argc != 4 && argc != 5) {
		std::fprintf(stderr, "Usage: JpegCarverCli SOURCE OUTPUT_PREFIX REPORT [MAX_EXPORT_BYTES]\n");
		return 2;
	}
	const auto wide = [](const char* value) {
		const std::string s(value);
		return std::wstring(s.begin(), s.end());
	};
	modernjpeg::Statistics stats;
	modernscan::Index index;
	const auto signatures = ConfigureUnifiedIndex(wide(argv[1]), index);
	const std::uint64_t maxJpegBytes = argc == 5 ?
		static_cast<std::uint64_t>(std::strtoull(argv[4], nullptr, 10)) : 0;
	if (!modernjpeg::RecoverFile(wide(argv[1]), wide(argv[2]), wide(argv[3]),
		stats, nullptr, signatures, maxJpegBytes, TestMinExportBytes())) {
		std::fprintf(stderr, "Carver I/O failure\n");
		return 1;
	}
	std::printf("Complete=%llu Truncated=%llu Rejected=%llu SkippedSize=%llu\n",
		static_cast<unsigned long long>(stats.recovered),
		static_cast<unsigned long long>(stats.incomplete),
		static_cast<unsigned long long>(stats.rejected),
		static_cast<unsigned long long>(stats.skippedSize));
	return stats.recovered || stats.incomplete || stats.skippedSize ? 0 : 1;
}
