#include "P51Report.h"
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <vector>

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
        if (argc != 2) throw std::runtime_error("usage: P51NativeCodecsCli <read-only-input>");
        const std::filesystem::path path(argv[1]);
        std::ifstream stream(path, std::ios::binary | std::ios::ate);
        if (!stream) throw std::runtime_error("cannot open read-only input");
        const auto end = stream.tellg();
        if (end < 0 || static_cast<std::uint64_t>(end) > 256 * jpegsnoop::codecs::MiB)
            throw std::runtime_error("input size unavailable or exceeds 256 MiB capability");
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(end)); stream.seekg(0);
        if (!bytes.empty() && !stream.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(bytes.size())))
            throw std::runtime_error("incomplete read-only input");
        const auto result = jpegsnoop::codecs::validate(bytes);
        p51::report(std::cout, result); std::cout << '\n'; return 0;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 2; }
}
