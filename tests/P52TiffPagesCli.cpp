// Bounded file-to-memory test frontend; the library itself performs no I/O.
#include "P52TiffReport.h"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
        if (argc != 2) throw std::runtime_error("usage: P52TiffPagesCli input.tif");
        const auto path = std::filesystem::path(argv[1]);
        std::ifstream input(path, std::ios::binary | std::ios::ate);
        if (!input) throw std::runtime_error("cannot open input");
        const auto length = input.tellg();
        if (length < 0 || static_cast<std::uint64_t>(length) > 256 * jpegsnoop::codecs::MiB)
            throw std::runtime_error("input is outside bounded CLI profile");
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(length));
        input.seekg(0);
        if (!bytes.empty() && !input.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(bytes.size())))
            throw std::runtime_error("input read failed");
        p52::report(std::cout, jpegsnoop::codecs::tiff_pages::validate_all(bytes));
        std::cout << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
