// Portable end-to-end regression: raw image -> JPEG export -> Deep -> repair.
// Linux build: compile JpegAvx2.cpp with -mavx2 separately, then link this
// test with JpegCarver.cpp, JpegIntegrity.cpp, JpegRepair.cpp and that object.
#include "../source/JpegCarver.h"
#include "../source/JpegIntegrity.h"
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

static std::vector<unsigned char> Read(const fs::path& path)
{
	std::ifstream in(path, std::ios::binary);
	assert(in);
	return { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
}

int main()
{
	const auto tick = std::chrono::steady_clock::now().time_since_epoch().count();
	const fs::path root = fs::temp_directory_path() /
		("jpegsnoop_auto_repair_" + std::to_string(tick));
	fs::create_directories(root / "JPG");
	fs::create_directories(root / "JPG_RECOVERED");
	const fs::path raw = root / "image.bin";
	{
		std::ofstream f(raw, std::ios::binary);
		assert(f);
		const unsigned char header[] = {
			0x11,0x22,0x33,0xFF,0xD8,
			0xFF,0xDB,0x00,0x43,0x00
		};
		f.write(reinterpret_cast<const char*>(header), sizeof(header));
		std::vector<char> dqt(64, '\x01');
		f.write(dqt.data(), dqt.size());
		const unsigned char frameAndScan[] = {
			0xFF,0xC0,0x00,0x0B,0x08,0x00,0x08,0x00,0x08,0x01,0x01,0x11,0x00,
			0xFF,0xDA,0x00,0x08,0x01,0x01,0x00,0x00,0x3F,0x00,
			0x09,0x0A,0x0B,0xFF,0x00,0x31
		};
		f.write(reinterpret_cast<const char*>(frameAndScan), sizeof(frameAndScan));
		// Truncated carver candidates need enough scan data to look like
		// a photograph, not just an SOI/SOF/SOS signature stub.
		std::vector<char> entropy(96, '\x31');
		f.write(entropy.data(), entropy.size());
	}
	const auto originalRaw = Read(raw);
	modernjpeg::Statistics stats;
	std::vector<std::wstring> exports;
	const bool carved = modernjpeg::RecoverFile(raw.wstring(),
		(root / "JPG" / "test.carver.export").wstring(),
		(root / "carver_report.txt").wstring(), stats, &exports);
	assert(carved && !exports.empty());
	assert(stats.incomplete == 1);
	for (const auto& extracted : exports) {
		const fs::path exported(extracted);
		const auto savedBytes = Read(exported);
		modernjpeg::IntegrityResult inspected;
		assert(modernjpeg::AnalyzeIntegrity(extracted, inspected));
		assert(inspected.verdict == "TRUNCATED");
		modernjpeg::RepairResult repaired;
		const std::wstring stem = (root / "JPG_RECOVERED" /
			(exported.filename().string() + ".recovered.export")).wstring();
		assert(modernjpeg::RepairExistingJpeg(extracted, stem, repaired, &inspected));
#ifndef _WIN32
		assert(repaired.status == "STRUCTURE_ONLY");
		assert(repaired.after.structureComplete);
		assert(!repaired.outputPath.empty());
#endif
		assert(Read(exported) == savedBytes); // first extraction never modified
	}
	assert(Read(raw) == originalRaw); // original disk image never modified
	fs::remove_all(root); // this test's uniquely created temporary folder only
	std::cout << "Single-pass extract + analyze + repair smoke passed\n";
}
