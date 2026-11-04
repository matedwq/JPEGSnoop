// Portable regression for atomic no-overwrite output publication.
// g++ -std=c++17 -O2 tests/SafeExportSmoke.cpp -o safe_export_smoke
#include "../source/SafeExport.h"

#include <chrono>
#include <cstdlib>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>

void Require(bool okay, const char* reason)
{
	if (!okay) {
		std::fprintf(stderr, "Safe export FAILED: %s\n", reason);
		std::exit(EXIT_FAILURE);
	}
}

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
	Require(file != nullptr, "cannot open source file");
	std::wstring saved;
	Require(!safeexport::CopyRange(file, 0, 20, output.wstring(), saved),
		"truncated source was unexpectedly published");
	Require(saved.empty(), "truncated source assigned a final name");
	Require(!fs::exists(output), "truncated source left a final output");
	for (const auto& entry : fs::directory_iterator(root))
		Require(entry.path().filename().string().find(".writing.") == std::string::npos,
			"truncated source left a temporary output");
	Require(safeexport::CopyRange(file, 0, 10, output.wstring(), saved),
		"failed to publish an exact ten-byte source");
	Require(fs::exists(output) && fs::path(saved) == output,
		"first output has wrong path");
	std::ifstream first(output, std::ios::binary);
	Require(std::string(std::istreambuf_iterator<char>(first),
		std::istreambuf_iterator<char>()) == "1234567890", "output bytes differ");
	Require(safeexport::CopyRange(file, 0, 10, output.wstring(), saved),
		"second no-overwrite export failed");
	Require(fs::path(saved) != output, "second export overwrote first");
	Require(fs::exists(saved), "second output missing");
	Require(fs::file_size(output) == 10 && fs::file_size(saved) == 10,
		"output sizes differ");
	// Unlike POSIX, Windows does not permit deleting a file still held open
	// by an ordinary std::ifstream. Keep it open during collision testing,
	// then release it before cleaning the temporary test directory.
	first.close();
	std::fclose(file);
	fs::remove_all(root);
	std::puts("Safe export: short reads leave no final/partial file; exact bytes and no-overwrite passed");
}
