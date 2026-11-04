// Portable diagnostic runner for testing the JPEG integrity module.
#include "../source/JpegIntegrity.h"
#include <cstdio>
#include <string>

int main(int argc, char** argv)
{
	if (argc != 2) return 2;
	const std::string path(argv[1]);
	const std::wstring wide(path.begin(), path.end());
	modernjpeg::IntegrityResult result;
	modernjpeg::AnalyzeIntegrity(wide, result);
	std::printf("verdict=%s decoder=%s dimensions=%ux%u EOI=%u scans=%u DQT=%u DHT=%u rows=%llu error_offset=%llu detail=%s\n",
		result.verdict.c_str(), result.decoder.c_str(),
		result.width, result.height, result.hasEndMarker ? 1u : 0u,
		result.scans, result.quantizationTables, result.huffmanTables,
		static_cast<unsigned long long>(result.decodedRows),
		static_cast<unsigned long long>(result.errorOffset), result.detail.c_str());
	return result.structureComplete ? 0 : 1;
}
