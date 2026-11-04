// Portable integration smoke CLI for the runtime HEIF/AVIF pixel decoder.
#include "../source/HeifBuiltinDecoder.h"
#include <iostream>
#include <string>
#include <thread>
#include <vector>

int main(int argc, char** argv)
{
    if (argc < 2) return 2;
    const std::string path(argv[1]);
    const unsigned count = argc > 2 ? static_cast<unsigned>(std::stoul(argv[2])) : 1;
    if (!count || count > 128) return 2;
    std::vector<modernheif::BuiltinDecodeResult> results(count);
    std::vector<std::thread> workers;
    for (unsigned n = 0; n < count; ++n) {
        workers.emplace_back([&results, &path, n]() {
            results[n] = modernheif::DecodeWithBuiltin(
                std::wstring(path.begin(), path.end()));
        });
    }
    for (auto& worker : workers) worker.join();
    bool okay = true;
    for (const auto& value : results) {
        std::cout << "status=" << value.status << " backend=" << value.backend
            << " detail=" << value.detail << '\n';
        if (value.status != "DECODE_OK") okay = false;
    }
    return okay ? 0 : 1;
}
