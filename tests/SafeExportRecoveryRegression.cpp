// Content reuse must never drop differing JPEG 2000 bytes, including races.
#include "../source/SafeExport.h"
#include <cassert>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <thread>

namespace fs = std::filesystem;

int main()
{
    const fs::path root = fs::temp_directory_path() / ("jpeg59b-safe-" +
        std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directories(root);
    const std::string bytes(4096, 'x');
    const fs::path source = root / "source.bin";
    { std::ofstream f(source, std::ios::binary); f << bytes; }
    FILE* input = std::fopen(source.string().c_str(), "rb");
    assert(input);
    std::wstring written;
    const fs::path longFinal = root / (std::string(246, 'a') + ".jp2");
    assert(safeexport::CopyRange(input, 0, bytes.size(), longFinal.wstring(), written));
    assert(fs::file_size(written) == bytes.size());
    assert(fs::path(written).filename().wstring().size() <= 230);
    safeexport::ExactContentIndex index;
    assert(index.AddExisting(written));
    bool reused = false;
    std::wstring existing;
    assert(index.CopyRange(input, 0, bytes.size(), (root / "second.jp2").wstring(), existing, reused));
    assert(reused && existing == written && !fs::exists(root / "second.jp2"));
    std::fclose(input);

    // Same length and almost identical data must be retained as a new file.
    std::string changed = bytes; changed.back() = 'y';
    { std::ofstream f(source, std::ios::binary); f << changed; }
    input = std::fopen(source.string().c_str(), "rb");
    assert(index.CopyRange(input, 0, changed.size(), (root / "different.jp2").wstring(), existing, reused));
    assert(!reused && fs::file_size(existing) == changed.size());
    std::fclose(input);

    // Both workers discover the same new content concurrently: one publication.
    safeexport::ExactContentIndex shared;
    std::wstring outputs[2]; bool duplicates[2] = {};
    std::thread workers[2];
    for (unsigned n = 0; n < 2; ++n) workers[n] = std::thread([&, n] {
        FILE* file = std::fopen(source.string().c_str(), "rb");
        assert(file);
        assert(shared.CopyRange(file, 0, changed.size(),
            (root / ("race" + std::to_string(n) + ".jp2")).wstring(), outputs[n], duplicates[n]));
        std::fclose(file);
    });
    for (auto& worker : workers) worker.join();
    assert(outputs[0] == outputs[1] && duplicates[0] != duplicates[1]);
    // Missing cached outputs do not cause a false duplicate decision.
    fs::remove(outputs[0]);
    input = std::fopen(source.string().c_str(), "rb");
    assert(shared.CopyRange(input, 0, changed.size(), (root / "replacement.jp2").wstring(), existing, reused));
    assert(!reused && fs::exists(existing));
    std::fclose(input);
    for (const auto& entry : fs::directory_iterator(root))
        assert(entry.path().filename().string().find(".writing.") == std::string::npos);
    fs::remove_all(root);
    std::puts("PASS: long names, exact content reuse, distinct bytes, concurrent publication, missing outputs");
}
