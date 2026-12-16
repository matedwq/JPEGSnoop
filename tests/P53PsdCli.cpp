#include "P53PsdReport.h"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
int run(const std::filesystem::path& path) {
    try {
        const auto size = std::filesystem::file_size(path);
        if (size > 256ull * 1024 * 1024) throw std::runtime_error("input exceeds qualification bound");
        std::ifstream input(path, std::ios::binary);
        if (!input) throw std::runtime_error("cannot open input");
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(size));
        if (size) input.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(size));
        if (!input || (size && static_cast<std::uint64_t>(input.gcount()) != size))
            throw std::runtime_error("short input read");
        p53::report(std::cout, jpegsnoop::codecs::psd::decode_merged(bytes));
        std::cout << '\n';
        return 0;
    } catch (const std::exception& e) { std::cerr << "FAIL: " << e.what() << '\n'; return 1; }
}
} // namespace
#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    if (argc != 2) return 2;
    return run(std::filesystem::path(argv[1]));
}
