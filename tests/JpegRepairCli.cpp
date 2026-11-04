// Portable development probe for independent, already-extracted JPEG repair.
// g++ -std=c++17 tests/JpegRepairCli.cpp source/JpegRepair.cpp 
//   source/JpegIntegrity.cpp -o /tmp/jpeg_repair_cli
#include "../source/JpegRepair.h"
#include <iostream>
#include <string>

int main(int argc, char** argv)
{
	if (argc != 3 && argc != 4) {
		std::cerr << "usage: jpeg_repair_cli input.jpg unique-output-stem [max-output-bytes]\n";
		return 2;
	}
	const std::string input(argv[1]), output(argv[2]);
	modernjpeg::RepairResult report;
	const bool okay = modernjpeg::RepairExistingJpeg(
		std::wstring(input.begin(), input.end()),
		std::wstring(output.begin(), output.end()), report, nullptr,
		argc == 4 ? std::stoull(argv[3]) : 0);
	std::cout << "status=" << report.status << " method=" << report.method
		<< " before=" << report.before.verdict
		<< " after=" << report.after.verdict << "\n";
	if (!report.outputPath.empty()) {
		std::cout << "saved="
			<< std::string(report.outputPath.begin(), report.outputPath.end()) << "\n";
	}
	return okay ? 0 : 1;
}
