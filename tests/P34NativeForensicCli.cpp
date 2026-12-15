// Standalone console probe: links the actual native forensic archive only.
// GPL-2.0-or-later.
#define P34_NATIVE 1
#include "P34ForensicDriver.inl"

int ProbeMain(int argc, wchar_t** argv) {
    try {
        if (argc == 6 && std::wstring_view(argv[1]) == L"--tiff")
            return RunTiffProbe(argv[2], static_cast<unsigned>(std::stoul(argv[3])),
                                static_cast<unsigned>(std::stoul(argv[4])), static_cast<unsigned>(std::stoul(argv[5])));
        if (argc != 5) return 170;
        return RunForensicProbe(argv[1], argv[2], static_cast<unsigned>(std::stoul(argv[3])),
                                static_cast<unsigned>(std::stoul(argv[4])));
    } catch (const std::exception& error) {
        std::fprintf(stderr, "forensic probe: %s\n", error.what());
        return 174;
    }
}
#ifdef _WIN32
int wmain(int argc, wchar_t** argv) { return ProbeMain(argc, argv); }
#else
int main(int argc, char** argv) {
    // Native POSIX I/O uses the established byte-preserving path convention.
    std::vector<std::wstring> args;
    for (int i = 0; i < argc; ++i) {
        const std::string value(argv[i]);
        args.emplace_back(value.begin(), value.end());
    }
    std::vector<wchar_t*> values;
    for (auto& arg : args) values.push_back(arg.data());
    return ProbeMain(argc, values.data());
}
#endif
