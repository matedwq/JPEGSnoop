// Portable regression for atomic no-overwrite output publication.
// g++ -std=c++17 -O2 tests/SafeExportSmoke.cpp -o safe_export_smoke
#include "../source/SafeExport.h"

#include <cassert>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>

int main()
{
	namespace fs = std::filesystem;
	const fs::path root = fs::temp_directory_path() /
		("jpegsnoop_safe_export_" + std::to_string(
			std::chrono::steady_clock::now().time_since_epoch().count()));
	fs::create_directories(root);
	const fs::path input = root / "input.bin";
	const fs::path output = root / "image.export.jpg";
	{
		std::ofstream file(input, std::ios::binary);
		file << "1234567890";
	}
	FILE* file = std::fopen(input.string().c_str(), "rb");
	assert(file);
	std::wstring saved;
	assert(!safeexport::CopyRange(file, 0, 20, output.wstring(), saved));
	assert(saved.empty());
	assert(!fs::exists(output));
	for (const auto& entry : fs::directory_iterator(root))
		assert(entry.path().filename().string().find(".writing.") == std::string::npos);
	assert(safeexport::CopyRange(file, 0, 10, output.wstring(), saved));
	assert(fs::exists(output) && fs::path(saved) == output);
	std::ifstream first(output, std::ios::binary);
	assert(std::string(std::istreambuf_iterator<char>(first),
		std::istreambuf_iterator<char>()) == "1234567890");
	assert(safeexport::CopyRange(file, 0, 10, output.wstring(), saved));
	assert(fs::path(saved) != output);
	assert(fs::exists(saved));
	assert(fs::file_size(output) == 10 && fs::file_size(saved) == 10);
	std::fclose(file);
	fs::remove_all(root);
	std::puts("Safe export: short reads leave no final/partial file; exact bytes and no-overwrite passed");
}
