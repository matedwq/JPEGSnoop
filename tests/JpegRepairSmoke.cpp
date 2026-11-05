// Run on Linux/macOS with:
// g++ -std=c++17 -O2 tests/JpegRepairSmoke.cpp source/JpegIntegrity.cpp
// source/JpegRepair.cpp -o /tmp/jpeg_repair_smoke && /tmp/jpeg_repair_smoke
// The portable checker verifies marker structure, NOT decoded image pixels.
#include "../source/JpegRepair.h"

#include <cassert>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

namespace fs = std::filesystem;

static std::vector<unsigned char> Baseline(bool endMarker)
{
	std::vector<unsigned char> jpeg = { 0xFF, 0xD8, 0xFF, 0xDB, 0x00, 0x43, 0x00 };
	jpeg.insert(jpeg.end(), 64, 0x01);
	const unsigned char frame[] = {
		0xFF,0xC0, 0x00,0x11, 0x08,0x00,0x08,0x00,0x08, 0x03,
		0x01,0x11,0x00, 0x02,0x11,0x00, 0x03,0x11,0x00
	};
	jpeg.insert(jpeg.end(), std::begin(frame), std::end(frame));
	const unsigned char scan[] = {
		0xFF,0xDA, 0x00,0x0C, 0x03,0x01,0x00,0x02,0x11,0x03,0x11,
		0x00,0x3F,0x00, 0xA0,0xFF,0x00,0x15,0x07
	};
	jpeg.insert(jpeg.end(), std::begin(scan), std::end(scan));
	if (endMarker) { jpeg.push_back(0xFF); jpeg.push_back(0xD9); }
	return jpeg;
}

static void Write(const fs::path& path, const std::vector<unsigned char>& data)
{
	std::ofstream out(path, std::ios::binary);
	assert(out);
	out.write(reinterpret_cast<const char*>(data.data()),
		static_cast<std::streamsize>(data.size()));
	assert(out);
}

static std::vector<unsigned char> Read(const fs::path& path)
{
	std::ifstream in(path, std::ios::binary);
	assert(in);
	return { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
}

int main()
{
	const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
	const fs::path root = fs::temp_directory_path() /
		("jpegsnoop_repair_" + std::to_string(stamp));
	fs::create_directories(root);
	const fs::path original = root / "original.jpg";
	const fs::path truncated = root / "truncated.jpg";
	const fs::path invalid = root / "invalid.jpg";
	Write(original, Baseline(true));
	Write(truncated, Baseline(false));
	Write(invalid, { 0x00, 0x01, 0x02 });
	const auto originalBytes = Read(original);
	const auto truncatedBytes = Read(truncated);

	modernjpeg::RepairResult fixed;
	assert(modernjpeg::RepairExistingJpeg(truncated.wstring(),
		(root / "truncated.recovered.export").wstring(), fixed));
	assert(fixed.method == "INSERT_STANDARD_DHT+APPEND_EOI");
#ifndef _WIN32
	assert(fixed.status == "STRUCTURE_ONLY");
	assert(fixed.after.structureComplete && fixed.after.huffmanTables == 4);
	assert(Read(fixed.outputPath).size() == truncatedBytes.size() + 420 + 2);
#endif
	assert(Read(truncated) == truncatedBytes);
	// The automatic pipeline passes its already-computed Deep result to the
	// repairer rather than decoding the exported JPEG a second time.
	modernjpeg::IntegrityResult prior;
	assert(modernjpeg::AnalyzeIntegrity(truncated.wstring(), prior));
	modernjpeg::RepairResult autoFixed;
	assert(modernjpeg::RepairExistingJpeg(truncated.wstring(),
		(root / "truncated.recovered.export").wstring(), autoFixed, &prior));
	assert(autoFixed.before.verdict == prior.verdict);
#ifndef _WIN32
	assert(autoFixed.status == "STRUCTURE_ONLY");
	assert(autoFixed.outputPath != fixed.outputPath); // even between modes
#endif
	assert(Read(truncated) == truncatedBytes);

	modernjpeg::RepairResult first;
	assert(modernjpeg::RepairExistingJpeg(original.wstring(),
		(root / "original.recovered.export").wstring(), first));
	assert(first.method == "INSERT_STANDARD_DHT");
#ifndef _WIN32
	assert(first.status == "STRUCTURE_ONLY");
	const auto firstBytes = Read(first.outputPath);
	modernjpeg::RepairResult second;
	assert(modernjpeg::RepairExistingJpeg(original.wstring(),
		(root / "original.recovered.export").wstring(), second));
	assert(second.status == "STRUCTURE_ONLY");
	assert(second.outputPath != first.outputPath);
	assert(Read(first.outputPath) == firstBytes); // no overwrite, ever
#endif
	assert(Read(original) == originalBytes);

	modernjpeg::RepairResult rejected;
	assert(modernjpeg::RepairExistingJpeg(invalid.wstring(),
		(root / "invalid.recovered.export").wstring(), rejected));
	assert(rejected.status == "UNSUPPORTED");
	assert(rejected.outputPath.empty());
	assert(Read(invalid) == std::vector<unsigned char>({0,1,2}));
	fs::remove_all(root); // uniquely created disposable test directory only
	std::cout << "JPEG repair smoke tests passed\n";
}
