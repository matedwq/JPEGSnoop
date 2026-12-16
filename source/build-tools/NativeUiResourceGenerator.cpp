// Expand immutable native Win32 templates into build intermediates only.
// GPL-2.0-or-later. No framework headers, application globals or runtime DLL.
#include "../native_ui/NativeResourceData.h"
#include <cstdint>
#include <cstdio>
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

namespace {
void Word(std::ofstream& output, std::uint16_t value)
{
    const char bytes[]{static_cast<char>(value), static_cast<char>(value >> 8)};
    output.write(bytes, sizeof(bytes));
}
void Dword(std::ofstream& output, std::uint32_t value)
{
    Word(output, static_cast<std::uint16_t>(value));
    Word(output, static_cast<std::uint16_t>(value >> 16));
}
void Header(std::ofstream& output, std::uint32_t bytes, unsigned type,
            unsigned id, unsigned language, std::uint16_t flags)
{
    // Win32 RESOURCEHEADER: numeric type/name ordinals, 32-byte header.
    // https://learn.microsoft.com/windows/win32/menurc/resourceheader
    if (type > 65535 || id > 65535 || language > 65535)
        throw std::runtime_error("native resource ordinal outside WORD range");
    Dword(output, bytes); Dword(output, 32);
    Word(output, 0xffff); Word(output, static_cast<std::uint16_t>(type));
    Word(output, 0xffff); Word(output, static_cast<std::uint16_t>(id));
    Dword(output, 0); Word(output, flags); Word(output, static_cast<std::uint16_t>(language));
    Dword(output, 0); Dword(output, 0);
}
int Generate(const std::filesystem::path& directory)
{
    try {
        std::filesystem::create_directories(directory);
        std::ofstream output(directory / "NativeUiResources.res", std::ios::binary | std::ios::trunc);
        output.exceptions(std::ios::badbit | std::ios::failbit);
        // The initial empty record identifies a Win32 rather than Win16 RES.
        Header(output, 0, 0, 0, 0, 0);
        for (const auto& resource : jpegsnoop::native_resources::resources) {
            unsigned type = 0, id = 0, language = 0;
#ifdef _MSC_VER
            const int matched = sscanf_s(resource.file, "ui-%u-%u-%u.bin", &type, &id, &language);
#else
            const int matched = std::sscanf(resource.file, "ui-%u-%u-%u.bin", &type, &id, &language);
#endif
            if (matched != 3)
                throw std::runtime_error("invalid native resource identity");
            const auto bytes = Decode(resource.base64, resource.bytes);
            if (bytes.size() > UINT32_MAX) throw std::runtime_error("native resource size overflow");
            Header(output, static_cast<std::uint32_t>(bytes.size()), type, id, language, 0x1030);
            output.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
            const char zero[3]{};
            output.write(zero, static_cast<std::streamsize>((4 - bytes.size() % 4) % 4));
        }
        output.close();
        std::ofstream stamp(directory / "resources.stamp", std::ios::binary | std::ios::trunc);
        stamp.exceptions(std::ios::badbit | std::ios::failbit);
        stamp << "JPEGsnoop native Win32 templates\n";
        stamp.close();
        return 0;
    } catch (...) { return 1; }
}
}
#ifdef _WIN32
int wmain(int count, wchar_t** arguments)
#else
int main(int count, char** arguments)
#endif
{
    return count == 2 ? Generate(std::filesystem::path(arguments[1])) : 2;
}
