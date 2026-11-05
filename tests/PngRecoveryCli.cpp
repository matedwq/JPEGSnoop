// Portable test driver. Compile with PngRecovery.cpp, no external libraries.
#include "../source/PngRecovery.h"
#include "UnifiedIndexCliSupport.h"
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

int main(int argc, char** argv)
{
	if (argc != 7) return 2;
	auto wide = [](const char* s) {
		const std::string narrow(s);
		return std::wstring(narrow.begin(), narrow.end());
	};
	modernpng::Statistics stats;
	modernscan::Index index;
	const auto signatures = ConfigureUnifiedIndex(wide(argv[1]), index);
	std::vector<modernpng::Recovered> originals;
	if (!modernpng::CarveFile(wide(argv[1]), wide(argv[2]), wide(argv[3]),
		argv[5][0] == '1', argv[6][0] == '1', true, stats, &originals,
		signatures, TestExportLimitBytes(), TestMinExportBytes())) {
		std::fprintf(stderr, "Error: %s\n", stats.error.c_str());
		return 1;
	}
	std::printf("stats candidates=%llu complete=%llu partial=%llu rejected=%llu\n",
		static_cast<unsigned long long>(stats.candidates),
		static_cast<unsigned long long>(stats.recovered),
		static_cast<unsigned long long>(stats.partial),
		static_cast<unsigned long long>(stats.rejected));
	for (const auto& entry : originals) {
		if (std::getenv("JPEGSNOOP_TEST_VERIFY_EXPORTED_PNG")) {
			std::string decodeDetail;
			if (!modernpng::VerifyDefaultImage(entry.path,
				entry.inspection.width, entry.inspection.height, decodeDetail))
				return 4;
			std::printf("verified %s\n", decodeDetail.c_str());
		}
		const std::string name(entry.path.begin(), entry.path.end());
		std::printf("original %s %s %u\n", name.c_str(),
			entry.inspection.verdict.c_str(), entry.inspection.crcErrors);
		modernpng::RepairResult repair;
		const std::wstring prefix = wide(argv[4]) +
			entry.path.substr(entry.path.find_last_of(L"/\\") + 1);
		if (!modernpng::AttemptRepair(entry, prefix, repair,
			TestExportLimitBytes(), TestMinExportBytes())) return 3;
		if (repair.status == "REPAIRED") {
			const std::string restored(repair.outputPath.begin(), repair.outputPath.end());
			std::printf("repaired %s %s\n", restored.c_str(), repair.method.c_str());
		}
	}
	return 0;
}
