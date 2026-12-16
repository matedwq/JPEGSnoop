// Expand immutable native Win32 templates into build intermediates only.
// GPL-2.0-or-later. No framework headers, application globals or runtime DLL.
#include "../native_ui/NativeResourceData.h"
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
std::vector<unsigned char> Decode(const char* input, std::size_t expected)
{
    std::vector<unsigned char> result;
    result.reserve(expected);
    unsigned accumulator = 0, bits = 0;
    for (; *input; ++input) {
        const unsigned char value = static_cast<unsigned char>(*input);
        if (value == '=') break;
        unsigned digit;
        if (value >= 'A' && value <= 'Z') digit = value - 'A';
        else if (value >= 'a' && value <= 'z') digit = value - 'a' + 26;
        else if (value >= '0' && value <= '9') digit = value - '0' + 52;
        else if (value == '+') digit = 62;
        else if (value == '/') digit = 63;
        else throw std::runtime_error("invalid native resource byte encoding");
        accumulator = (accumulator << 6) | digit; bits += 6;
        if (bits >= 8) {
            bits -= 8;
            result.push_back(static_cast<unsigned char>(accumulator >> bits));
        }
    }
    if (result.size() != expected) throw std::runtime_error("native resource size mismatch");
    return result;
}
}

int wmain(int count, wchar_t** arguments)
{
    if (count != 2) return 2;
    try {
        const std::filesystem::path directory(arguments[1]);
        std::filesystem::create_directories(directory);
        for (const auto& resource : jpegsnoop::native_resources::resources) {
            const auto bytes = Decode(resource.base64, resource.bytes);
            std::ofstream output(directory / resource.file, std::ios::binary | std::ios::trunc);
            output.exceptions(std::ios::badbit | std::ios::failbit);
            output.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
            output.close();
        }
        std::ofstream stamp(directory / "resources.stamp", std::ios::binary | std::ios::trunc);
        stamp.exceptions(std::ios::badbit | std::ios::failbit);
        stamp << "JPEGsnoop native Win32 templates\n";
        stamp.close();
        return 0;
    } catch (...) { return 1; }
}
