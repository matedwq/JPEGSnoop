#include "../source/TiffDngRecovery.h"
#include "UnifiedIndexCliSupport.h"

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

int main(int argc, char* argv[])
{
	if (argc != 8) return 64;
	const auto wide = [](const char* text) {
		return std::wstring(text, text + std::strlen(text));
	};
	const std::wstring input = wide(argv[1]);
	const std::wstring tiffPrefix = wide(argv[2]);
	const std::wstring dngPrefix = wide(argv[3]);
	const std::wstring report = wide(argv[4]);
	const std::wstring repaired = wide(argv[5]);
	moderntiff::Statistics stats;
	modernscan::Index index;
	const auto signatures = ConfigureUnifiedIndex(input, index);
	std::vector<moderntiff::Recovered> images;
	if (!moderntiff::CarveFile(input, tiffPrefix, dngPrefix, report,
		argv[6][0] == '1', argv[7][0] == '1', true, stats, &images,
		signatures, TestExportLimitBytes(), TestMinExportBytes())) {
		std::fprintf(stderr, "carve failed: %s\n", stats.error.c_str());
		return 2;
	}
	for (const auto& image : images) {
		const std::string path(image.path.begin(), image.path.end());
		const auto& i = image.inspection;
		std::printf("original %s %s %s %u %u\n", path.c_str(),
			i.dng ? "DNG" : "TIFF", i.verdict.c_str(), i.width, i.height);
		moderntiff::RepairResult fix;
		if (!moderntiff::AttemptRepair(image, repaired, fix,
			TestExportLimitBytes(), TestMinExportBytes())) return 3;
		if (fix.status == "REPAIRED" || fix.status == "REPAIRED_STRUCTURE_ONLY") {
			const std::string pathFixed(fix.outputPath.begin(), fix.outputPath.end());
			std::printf("repaired %s %s %s\n", pathFixed.c_str(),
				fix.status.c_str(), fix.method.c_str());
		}
	}
	std::printf("stats %llu %llu %llu %llu\n",
		static_cast<unsigned long long>(stats.candidates),
		static_cast<unsigned long long>(stats.recovered),
		static_cast<unsigned long long>(stats.partial),
		static_cast<unsigned long long>(stats.rejected));
	return 0;
}
