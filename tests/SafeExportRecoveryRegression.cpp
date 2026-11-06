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
    static_assert(noexcept(safeexport::detail::Delete(written)),
        "Temporary-file cleanup must not throw during stack unwinding");
#ifdef _WIN32
    // This console EXE deliberately has no longPathAware manifest. Path
    // support must come from production API boundaries, not runner settings.
    const std::wstring shortName = L"C:\\short-name.jp2";
    assert(safeexport::detail::NativePath(shortName) == shortName);
    const std::wstring namespaced = L"\\\\?\\C:\\already-native.jp2";
    const std::wstring device = L"\\\\.\\pipe\\already-native";
    assert(safeexport::detail::NativePath(namespaced) == namespaced);
    assert(safeexport::detail::NativePath(device) == device);
    const std::wstring unc = L"\\\\server\\share\\" + std::wstring(180, L'd') +
        L"\\" + std::wstring(100, L'f') + L".jp2";
    assert(safeexport::detail::NativePath(unc) == L"\\\\?\\UNC\\" + unc.substr(2));
#endif
    const fs::path longFinal = root / (std::string(246, 'a') + ".jp2");
    assert(safeexport::CopyRange(input, 0, bytes.size(), longFinal.wstring(), written));
    assert(fs::file_size(written) == bytes.size());
    assert(fs::path(written).filename().wstring().size() <= 230);
#ifdef _WIN32
    assert(written.compare(0, 4, L"\\\\?\\") == 0);
    assert(safeexport::detail::NativePath(written) == written);
    assert(safeexport::detail::FitComponentName(longFinal.wstring()) == written);
    // Both publication and later consumers receive a usable extended path.
    std::wstring collision;
    assert(safeexport::CopyRange(input, 0, bytes.size(), longFinal.wstring(), collision));
    assert(collision != written && fs::file_size(collision) == bytes.size());
    assert(collision.compare(0, 4, L"\\\\?\\") == 0);
    auto readback = safeexport::detail::OpenRead(collision);
    assert(readback);
    std::string actual(bytes.size(), '\0');
    assert(std::fread(&actual[0], 1, actual.size(), readback.get()) == actual.size() && actual == bytes);
    readback.reset();
    safeexport::detail::Delete(collision);
    assert(!fs::exists(collision));
    // Also cover a directory whose full path alone exceeds MAX_PATH, so
    // temporary creation and deletion need the same API normalization.
    const fs::path deep = root / std::wstring(180, L'd') / std::wstring(120, L'e');
    assert(deep.wstring().size() >= MAX_PATH);
    fs::create_directories(safeexport::detail::NativePath(deep.wstring()));
    const std::wstring deepWanted = (deep / "deep.jp2").wstring();
    std::wstring deepWritten;
    assert(safeexport::CopyRange(input, 0, bytes.size(), deepWanted, deepWritten));
    assert(deepWritten.compare(0, 4, L"\\\\?\\") == 0 && fs::file_size(deepWritten) == bytes.size());
    safeexport::detail::Delete(deepWanted); // Deliberately pass the non-prefixed spelling.
    assert(!fs::exists(deepWritten));
    std::wstring failedDeep;
    assert(!safeexport::CopyRange(input, 0, bytes.size() + 1,
        (deep / "failed.jp2").wstring(), failedDeep));
    assert(fs::directory_iterator(safeexport::detail::NativePath(deep.wstring())) == fs::directory_iterator());
    fs::remove(safeexport::detail::NativePath(deep.wstring()));
    fs::remove(safeexport::detail::NativePath(deep.parent_path().wstring()));
#endif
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
#ifdef _WIN32
    // Filesystem consumers use the returned extended path too; remove the
    // long leaf explicitly before the ordinary short-root cleanup walk.
    safeexport::detail::Delete(written);
    assert(!fs::exists(written));
#endif
    for (const auto& entry : fs::directory_iterator(root))
        assert(entry.path().filename().string().find(".writing.") == std::string::npos);
    fs::remove_all(root);
    std::puts("PASS: long names, exact content reuse, distinct bytes, concurrent publication, missing outputs");
}
