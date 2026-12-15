#define P42_NATIVE 1
#include "P42ImageProbe.inl"
#include <cwchar>

int wmain(int argc, wchar_t** argv) {
    if (argc != 4) return 180;
    wchar_t* end = nullptr;
    const auto kind = std::wcstoul(argv[3], &end, 10);
    if (end == argv[3] || *end || kind > 8) return 180;
    return RunImageProbe(argv[1], argv[2], static_cast<unsigned>(kind));
}
