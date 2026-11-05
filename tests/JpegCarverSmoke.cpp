// Standalone regression test: g++ -std=c++14 source/JpegCarver.cpp
// tests/JpegCarverSmoke.cpp -o /tmp/jpegcarver_smoke
#include "../source/JpegCarver.h"
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

static std::vector<unsigned char> MakeJpeg(bool complete)
{
	std::vector<unsigned char> bytes = {
		0xFF,0xD8, 0xFF,0xE0,0x00,0x04,0xAB,0xCD,
		0xFF,0xC0,0x00,0x0B,0x08,0x75,0x30,0x75,0x30,0x01,0x01,0x11,0x00,
		0xFF,0xDA,0x00,0x08,0x01,0x01,0x00,0x00,0x3F,0x00
	};
	for (int i = 0; i < 128; ++i) bytes.push_back(static_cast<unsigned char>((i % 253) + 1));
	bytes.push_back(0xFF); bytes.push_back(0x00); // stuffed byte
	if (complete) { bytes.push_back(0xFF); bytes.push_back(0xD9); }
	return bytes;
}

int main(int argc, char** argv)
{
	assert(argc == 2 || argc == 3);
	const std::string directory = argv[1];
	const std::string input = directory + "/source.bin";
	FILE* out = std::fopen(input.c_str(), "wb");
	assert(out);
	const unsigned char invalid[] = {0xFF,0xD8,0xFF,0xC0,0,1,0};
	assert(std::fwrite(invalid, 1, sizeof(invalid), out) == sizeof(invalid));
	const auto complete = MakeJpeg(true);
	assert(std::fwrite(complete.data(), 1, complete.size(), out) == complete.size());
	const auto partial = MakeJpeg(false);
	assert(std::fwrite(partial.data(), 1, partial.size(), out) == partial.size());
	std::fclose(out);
	const std::wstring wdir(directory.begin(), directory.end());
	modernjpeg::Statistics stats;
	std::vector<std::wstring> exported;
	const bool okay = modernjpeg::RecoverFile(
		wdir + L"/source.bin", wdir + L"/recovered.export",
		wdir + L"/report.txt", stats, &exported);
	assert(okay);
	assert(stats.candidates == 3);
	assert(stats.rejected == 1);
	assert(stats.recovered == 1);
	assert(stats.incomplete == 1);
	assert(stats.maxWidth == 30000 && stats.maxHeight == 30000);
	assert(exported.size() == 2);
	assert(stats.exportedBytes == complete.size() + partial.size());
	assert(stats.totalMs >= 0 && stats.readMs >= 0 && stats.scanMs >= 0);
	assert(stats.parseMs >= 0 && stats.copyMs >= 0);
	for (const auto& output : exported)
		assert(output.find(L".export.") != std::wstring::npos);
	// Add a marker to the first output; a second run must leave it unchanged.
	const std::string firstName(exported[0].begin(), exported[0].end());
	FILE* oldOutput = std::fopen(firstName.c_str(), "ab");
	assert(oldOutput);
	assert(std::fputc(0xA7, oldOutput) == 0xA7);
	assert(std::fclose(oldOutput) == 0);
	// A second pass must preserve both old JPEGs and the previous report.
	modernjpeg::Statistics repeatedStats;
	std::vector<std::wstring> repeated;
	assert(modernjpeg::RecoverFile(wdir + L"/source.bin", wdir + L"/recovered.export",
		wdir + L"/report.txt", repeatedStats, &repeated));
	assert(repeated.size() == exported.size());
	assert(repeatedStats.reportPath != stats.reportPath);
	for (std::size_t i = 0; i < repeated.size(); ++i) {
		assert(repeated[i] != exported[i]);
		assert(repeated[i].find(L".export.") != std::wstring::npos);
	}
	oldOutput = std::fopen(firstName.c_str(), "rb");
	assert(oldOutput);
	assert(std::fseek(oldOutput, -1, SEEK_END) == 0);
	assert(std::fgetc(oldOutput) == 0xA7);
	assert(std::fclose(oldOutput) == 0);
	std::puts("Smoke test passed: invalid/complete/truncated, 30000x30000");
	const std::string boundary = directory + "/boundary.bin";
	FILE* boundaryFile = std::fopen(boundary.c_str(), "wb");
	assert(boundaryFile);
	std::vector<unsigned char> padding((1024 * 1024) - 1, 0);
	assert(std::fwrite(padding.data(), 1, padding.size(), boundaryFile) == padding.size());
	assert(std::fwrite(complete.data(), 1, complete.size(), boundaryFile) == complete.size());
	std::fclose(boundaryFile);
	modernjpeg::Statistics boundaryStats;
	assert(modernjpeg::RecoverFile(wdir + L"/boundary.bin",
		wdir + L"/boundary_recovered", wdir + L"/boundary_report.txt", boundaryStats));
	assert(boundaryStats.recovered == 1 && boundaryStats.incomplete == 0);
	std::puts("Boundary test passed: SOI crossing a 1 MiB scan block");
	if (argc == 3 && std::string(argv[2]) == "--large") {
		const std::string large = directory + "/large_sparse.bin";
		FILE* sparse = std::fopen(large.c_str(), "wb+");
		assert(sparse);
		const std::uint64_t offset = (4ULL << 30) + 256;
#if defined(_WIN32)
		assert(_fseeki64(sparse, static_cast<__int64>(offset), SEEK_SET) == 0);
#else
		assert(fseeko(sparse, static_cast<off_t>(offset), SEEK_SET) == 0);
#endif
		assert(std::fwrite(complete.data(), 1, complete.size(), sparse) == complete.size());
		std::fclose(sparse);
		modernjpeg::Statistics largeStats;
		assert(modernjpeg::RecoverFile(wdir + L"/large_sparse.bin",
			wdir + L"/large_recovered", wdir + L"/large_report.txt", largeStats));
		assert(largeStats.recovered == 1 && largeStats.incomplete == 0);
		assert(largeStats.inputBytes > (4ULL << 30));
		std::puts("Large-file smoke passed: JPEG recovered after 4 GiB offset");
	}
	return 0;
}
