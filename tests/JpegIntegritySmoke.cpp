// Standalone structure/integrity smoke tests (no MFC or Windows needed).
#include "../source/JpegIntegrity.h"

#include <cassert>
#include <cstdio>
#include <string>
#include <vector>

using Bytes = std::vector<unsigned char>;

void WriteFile(const char* path, const Bytes& bytes)
{
	FILE* f = std::fopen(path, "wb");
	assert(f);
	assert(std::fwrite(bytes.data(), 1, bytes.size(), f) == bytes.size());
	assert(std::fclose(f) == 0);
}

Bytes Sample()
{
	Bytes bytes = {0xFF, 0xD8};
	bytes.insert(bytes.end(), {0xFF, 0xDB, 0x00, 0x43, 0x00});
	bytes.insert(bytes.end(), 64, 1);
	bytes.insert(bytes.end(), {0xFF, 0xC4, 0x00, 0x14, 0x00, 0x01});
	bytes.insert(bytes.end(), 15, 0);
	bytes.push_back(0x00); // One Huffman symbol with a one-bit code.
	bytes.insert(bytes.end(), {0xFF, 0xC0, 0x00, 0x0B, 0x08,
		0x75, 0x30, 0x75, 0x30, 0x01, 0x01, 0x11, 0x00}); // 30000x30000.
	bytes.insert(bytes.end(), {0xFF, 0xDA, 0x00, 0x08,
		0x01, 0x01, 0x00, 0x00, 0x3F, 0x00,
		0x31, 0xFF, 0x00, 0x42, 0xFF, 0xD9});
	return bytes;
}

int main(int argc, char** argv)
{
	assert(argc == 2);
	const std::string path(argv[1]);
	const std::wstring wide(path.begin(), path.end());
	modernjpeg::IntegrityResult result;
	Bytes bytes = Sample();
	WriteFile(path.c_str(), bytes);
	assert(modernjpeg::AnalyzeIntegrity(wide, result));
	assert(result.structureComplete && result.hasEndMarker);
	assert(result.width == 30000 && result.height == 30000);
	assert(result.huffmanTables == 1 && result.quantizationTables == 1);
	assert(result.scans == 1);
	assert(result.totalMs >= 0 && result.structureMs >= 0);
	assert(result.decoderMs >= 0);

	bytes.pop_back(); bytes.pop_back(); // No EOI.
	WriteFile(path.c_str(), bytes);
	assert(modernjpeg::AnalyzeIntegrity(wide, result));
	assert(result.verdict == "TRUNCATED" && !result.structureComplete);

	bytes = Sample();
	// Oversubscribed Huffman tree: 3 one-bit codes are impossible.
	const std::size_t dhtStart = 2 + 5 + 64;
	bytes[dhtStart + 5] = 3;
	WriteFile(path.c_str(), bytes);
	assert(modernjpeg::AnalyzeIntegrity(wide, result));
	assert(result.verdict == "CORRUPT");

	bytes = Sample();
	bytes[7] = 0; // DQT contains a forbidden zero quantization value.
	WriteFile(path.c_str(), bytes);
	assert(modernjpeg::AnalyzeIntegrity(wide, result));
	assert(result.verdict == "CORRUPT");

	bytes = Sample();
	bytes.insert(bytes.end() - 2, {0xFF, 0xD3}); // RST3 where RST0 is expected.
	WriteFile(path.c_str(), bytes);
	assert(modernjpeg::AnalyzeIntegrity(wide, result));
	assert(result.verdict == "CORRUPT");

	bytes = Sample();
	bytes.resize(1);
	WriteFile(path.c_str(), bytes);
	assert(modernjpeg::AnalyzeIntegrity(wide, result));
	assert(result.verdict == "CORRUPT");

	std::puts("JPEG deep integrity smoke passed: 30000x30000, truncation, DQT/DHT/RST errors, invalid SOI");
	return 0;
}
