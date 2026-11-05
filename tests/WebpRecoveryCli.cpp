#include "../source/WebpRecovery.h"
#include "UnifiedIndexCliSupport.h"

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

int main(int argc, char* argv[])
{
	if (argc != 5) return 64;
	const std::wstring input(argv[1], argv[1] + std::strlen(argv[1]));
	const std::wstring prefix(argv[2], argv[2] + std::strlen(argv[2]));
	const std::wstring report(argv[3], argv[3] + std::strlen(argv[3]));
	const std::wstring repairPrefix(argv[4], argv[4] + std::strlen(argv[4]));
	modernwebp::Statistics stats;
	modernscan::Index index;
	const auto signatures = ConfigureUnifiedIndex(input, index);
	std::vector<modernwebp::Recovered> images;
	if (!modernwebp::CarveFile(input, prefix, report, true, stats, &images,
		signatures, TestExportLimitBytes(), TestMinExportBytes())) {
		std::fprintf(stderr, "carve failed: %s\n", stats.error.c_str());
		return 2;
	}
	for (const auto& image : images) {
		const std::string path(image.path.begin(), image.path.end());
		const std::string decoded = modernwebp::VerifyImage(image.path,
			image.inspection.width, image.inspection.height,
			image.inspection.animated, image.inspection.frames);
		std::printf("original %s %s %u %u %u %s\n", path.c_str(),
			image.inspection.verdict.c_str(), image.inspection.width,
			image.inspection.height, image.inspection.frames, decoded.c_str());
		modernwebp::RepairResult repair;
		if (!modernwebp::AttemptRepair(image, repairPrefix, repair,
			TestExportLimitBytes(), TestMinExportBytes())) return 3;
		if (repair.status == "REPAIRED" || repair.status == "REPAIRED_STRUCTURE_ONLY") {
			const std::string repaired(repair.outputPath.begin(), repair.outputPath.end());
			std::printf("repaired %s %s %s\n", repaired.c_str(),
				repair.status.c_str(), repair.method.c_str());
		}
	}
	std::printf("stats %llu %llu %llu %llu\n",
		static_cast<unsigned long long>(stats.candidates),
		static_cast<unsigned long long>(stats.recovered),
		static_cast<unsigned long long>(stats.partial),
		static_cast<unsigned long long>(stats.rejected));
	return 0;
}
