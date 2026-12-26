// Real I/O failures must retain the failing stage and publish no partial file.
// No command-line arguments; all files belong to one isolated temporary tree.
#if !defined(_WIN32) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif
#include "../source/SafeExport.h"

#include <chrono>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>
#if defined(__GLIBC__)
#include <fcntl.h>
#endif

namespace {
namespace fs = std::filesystem;

void Require(bool okay, const char* reason)
{
    if (!okay) throw std::runtime_error(reason);
}

struct Directory {
    fs::path root;
    Directory() : root(fs::temp_directory_path() / ("jpegsnoop-safe-failure-" +
        std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()))) {
        Require(fs::create_directory(root), "cannot create isolated test directory");
    }
    ~Directory() { std::error_code error; fs::remove_all(root, error); }
};

void Write(const fs::path& path, const std::string& bytes)
{
    std::ofstream stream(path, std::ios::binary);
    stream.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    stream.close();
    Require(static_cast<bool>(stream), "cannot write test fixture");
}

std::string Read(const fs::path& path)
{
    std::ifstream stream(path, std::ios::binary);
    Require(static_cast<bool>(stream), "cannot open exported file");
    return {std::istreambuf_iterator<char>(stream), std::istreambuf_iterator<char>()};
}

void NoTemporary(const fs::path& root)
{
    for (const auto& entry : fs::recursive_directory_iterator(root))
        Require(entry.path().filename().wstring().find(L".jpegsnoop.writing.") == std::wstring::npos,
                "failed export retained a temporary file or directory");
}

void CleanSuccess(const safeexport::Failure& failure)
{
    Require(failure.stage.empty() && failure.error == 0 && failure.dosError == 0 &&
        failure.win32Error == 0 && failure.offset == 0 && failure.requested == 0 && failure.actual == 0,
        "successful export retained a stale or collision diagnostic");
    Require(safeexport::DescribeFailure(failure).empty(), "success has a failure description");
}

void BasicFailures(const fs::path& root)
{
    const std::size_t chunk = safeexport::detail::CopyScratch().size();
    std::string bytes(chunk + 257, '\0');
    for (std::size_t i = 0; i < bytes.size(); ++i) bytes[i] = static_cast<char>('a' + i % 26);
    const fs::path sourcePath = root / "source.bin";
    Write(sourcePath, bytes);
    auto source = safeexport::detail::OpenRead(sourcePath.wstring());
    Require(static_cast<bool>(source), "cannot open source fixture");
    safeexport::Failure failure;
    std::wstring written = L"stale-name";
    const fs::path failed = root / "short-read.jpg";

    failure.stage = "stale"; failure.error = EACCES; failure.win32Error = 123;
    Require(!safeexport::CopyRange(nullptr, 7, 5, failed.wstring(), written, &failure),
            "null source was accepted");
    Require(written.empty() && failure.stage == "invalid_arguments" && failure.error == 0 &&
        failure.dosError == 0 && failure.win32Error == 0 && failure.offset == 7 &&
        failure.requested == 5 && failure.actual == 0, "invalid-argument receipt is stale or incomplete");
    Require(!safeexport::CopyRange(source.get(), 3, 0, failed.wstring(), written, &failure) &&
        failure.stage == "invalid_arguments" && failure.offset == 3 && failure.requested == 0,
        "empty range has incorrect diagnostics");

    errno = EACCES;
#ifdef _WIN32
    _set_doserrno(ERROR_ACCESS_DENIED);
#endif
    Require(!safeexport::CopyRange(source.get(), 2, bytes.size() + 7,
                                  failed.wstring(), written, &failure), "short source was published");
    Require(written.empty() && !fs::exists(failed), "short read published a partial final output");
    Require(failure.stage == "read" && failure.error == 0 && failure.dosError == 0 &&
        failure.win32Error == 0 && failure.offset == chunk + 2 && failure.requested == 264 &&
        failure.actual == 255, "EOF was misreported as an OS error or has incorrect chunk counts");
    NoTemporary(root);

    const fs::path missing = root / "missing-directory" / "image.jpg";
    Require(!safeexport::CopyRange(source.get(), 3, 16, missing.wstring(), written, &failure),
            "missing destination directory was accepted");
    Require(failure.stage == "create_temp" && failure.error == ENOENT &&
        failure.win32Error == 0 && failure.offset == 3 && failure.requested == 16 && failure.actual == 0 &&
        written.empty() && !fs::exists(missing), "temporary-open error was lost or incorrectly attributed");
#ifndef _WIN32
    Require(failure.dosError == 0, "portable CRT failure has a DOS error");
#endif
    NoTemporary(root);

    const fs::path parentFile = root / "parent-is-a-file";
    Write(parentFile, "KEEP-PARENT");
    Require(!safeexport::CopyRange(source.get(), 0, 8,
        (parentFile / "image.jpg").wstring(), written, &failure), "file accepted as parent directory");
    Require(failure.stage == "create_temp" && failure.error != 0 &&
        Read(parentFile) == "KEEP-PARENT", "failed creation changed existing path or lost its error");

    // A failure before publication must not overwrite even an existing final.
    const fs::path protectedFile = root / "protected.jpg";
    Write(protectedFile, "KEEP-ORIGINAL");
    Require(!safeexport::CopyRange(source.get(), 0, bytes.size() + 1,
        protectedFile.wstring(), written, &failure), "incomplete copy over existing final succeeded");
    Require(failure.stage == "read" && failure.error == 0 && written.empty() &&
        Read(protectedFile) == "KEEP-ORIGINAL", "failed copy overwrote the prior output");
    NoTemporary(root);

    Require(safeexport::CopyRange(source.get(), 7, 4096, protectedFile.wstring(), written, &failure),
            "exact range failed after EOF");
    CleanSuccess(failure);
    const fs::path first = written;
    Require(first != protectedFile && Read(first) == bytes.substr(7, 4096) &&
        Read(protectedFile) == "KEEP-ORIGINAL", "collision changed successful bytes or prior output");
    failure.stage = "stale"; failure.error = EIO; failure.dosError = 99; failure.actual = 17;
    Require(safeexport::CopyRange(source.get(), 7, 4096, protectedFile.wstring(), written, &failure),
            "second exact collision export failed");
    CleanSuccess(failure);
    Require(fs::path(written) != first && Read(written) == bytes.substr(7, 4096),
            "second collision reused or overwrote an output");

    // The original five-argument call remains source-compatible.
    Require(safeexport::CopyRange(source.get(), 0, 32, (root / "old-call.jpg").wstring(), written) &&
        Read(written) == bytes.substr(0, 32), "original CopyRange call changed its successful output");
    NoTemporary(root);

    failure.stage.assign(1000, '\n'); failure.stage[0] = 'x';
    failure.error = (std::numeric_limits<int>::min)();
    failure.dosError = failure.win32Error = (std::numeric_limits<unsigned long>::max)();
    failure.offset = failure.requested = failure.actual = (std::numeric_limits<std::uint64_t>::max)();
    const auto description = safeexport::DescribeFailure(failure);
    Require(description.size() < 320 && description.find_first_of(L"\r\n\t") == std::wstring::npos &&
        description.find(L"errno=") != std::wstring::npos && description.find(L"Win32=") != std::wstring::npos &&
        description.find(L"18446744073709551615") != std::wstring::npos,
        "failure description is unbounded, multiline or truncates numeric values");
}

#ifndef _WIN32
void NonSeekableSource(const fs::path& root)
{
    int descriptors[2] = {-1, -1};
    Require(::pipe(descriptors) == 0, "cannot create non-seekable source");
    ::close(descriptors[1]);
    FILE* handle = ::fdopen(descriptors[0], "rb");
    if (!handle) { ::close(descriptors[0]); throw std::runtime_error("cannot open source pipe stream"); }
    safeexport::detail::File source(handle, &std::fclose);
    safeexport::Failure failure;
    std::wstring written;
    Require(!safeexport::CopyRange(source.get(), 0, 1, (root / "pipe.jpg").wstring(), written, &failure),
            "non-seekable source was accepted");
    Require(failure.stage == "seek" && failure.error == ESPIPE && failure.offset == 0 &&
        failure.requested == 1 && failure.actual == 0 && written.empty(), "seek failure lost its errno");
    NoTemporary(root);
}
#endif

#if defined(__GLIBC__)
// GNU cookie streams allow a controlled failure at the real read boundary,
// after temporary creation. All output operations remain real libc/filesystem
// operations; no SafeExport hooks or fake FILE writer are introduced.
enum class Fault { replaceTemporaryWithDirectory, closeWriterThenFailRead };
struct Cookie {
    fs::path root;
    std::string bytes;
    std::size_t position = 0;
    Fault fault;
    bool applied = false;
    int invalidatedDescriptor = -1;
    std::exception_ptr callbackFailure;
};

fs::path Temporary(const fs::path& root)
{
    fs::path temporary;
    for (const auto& entry : fs::directory_iterator(root)) {
        if (entry.path().filename().string().find(".jpegsnoop.writing.") != 0) continue;
        Require(temporary.empty(), "fault test found multiple temporary writers");
        temporary = entry.path();
    }
    Require(!temporary.empty(), "fault callback ran before temporary writer creation");
    return temporary;
}

int WriterDescriptor(const fs::path& temporary)
{
    int found = -1;
    for (const auto& entry : fs::directory_iterator("/proc/self/fd")) {
        std::error_code error;
        const auto target = fs::read_symlink(entry.path(), error);
        if (error || target != temporary) continue;
        const auto value = std::stol(entry.path().filename().string());
        Require(value >= 3 && value <= (std::numeric_limits<int>::max)(), "invalid writer descriptor");
        Require(found < 0, "fault test found multiple open temporary descriptors");
        found = static_cast<int>(value);
    }
    Require(found >= 0, "cannot find real temporary writer descriptor");
    return found;
}

ssize_t ReadCookie(void* opaque, char* output, std::size_t requested)
{
    auto& cookie = *static_cast<Cookie*>(opaque);
    try {
        if (!cookie.applied) {
            cookie.applied = true;
            const auto temporary = Temporary(cookie.root);
            if (cookie.fault == Fault::replaceTemporaryWithDirectory) {
                Require(::unlink(temporary.c_str()) == 0, "cannot unlink open temporary for publication fault");
                Require(fs::create_directory(temporary), "cannot replace temporary name with a directory");
            } else {
                cookie.invalidatedDescriptor = WriterDescriptor(temporary);
                Require(::close(cookie.invalidatedDescriptor) == 0, "cannot invalidate test writer descriptor");
            }
        }
        if (cookie.fault == Fault::closeWriterThenFailRead) { errno = EIO; return -1; }
        const std::size_t available = cookie.position < cookie.bytes.size() ? cookie.bytes.size() - cookie.position : 0;
        const std::size_t count = (std::min)(requested, available);
        if (count) std::memcpy(output, cookie.bytes.data() + cookie.position, count);
        cookie.position += count;
        return static_cast<ssize_t>(count);
    } catch (...) {
        cookie.callbackFailure = std::current_exception(); errno = EIO; return -1;
    }
}

int SeekCookie(void* opaque, off64_t* offset, int origin)
{
    auto& cookie = *static_cast<Cookie*>(opaque);
    off64_t base = 0;
    if (origin == SEEK_CUR) base = static_cast<off64_t>(cookie.position);
    else if (origin == SEEK_END) base = static_cast<off64_t>(cookie.bytes.size());
    else if (origin != SEEK_SET) { errno = EINVAL; return -1; }
    if ((*offset > 0 && base > (std::numeric_limits<off64_t>::max)() - *offset) ||
        (*offset < 0 && base < (std::numeric_limits<off64_t>::min)() - *offset)) { errno = EINVAL; return -1; }
    const off64_t wanted = base + *offset;
    if (wanted < 0) { errno = EINVAL; return -1; }
    cookie.position = static_cast<std::size_t>(wanted); *offset = wanted;
    return 0;
}

safeexport::detail::File CookieSource(Cookie& cookie)
{
    cookie_io_functions_t operations{};
    operations.read = ReadCookie; operations.seek = SeekCookie;
    FILE* stream = fopencookie(&cookie, "rb", operations);
    Require(stream != nullptr, "cannot open controlled read stream");
    safeexport::detail::File result(stream, &std::fclose);
    Require(std::setvbuf(stream, nullptr, _IONBF, 0) == 0, "cannot disable cookie read buffering");
    return result;
}

void PublicationFailure(const fs::path& root)
{
    Cookie cookie{root, std::string(64, 'p'), 0, Fault::replaceTemporaryWithDirectory, false, -1, {}};
    auto source = CookieSource(cookie);
    safeexport::Failure failure;
    std::wstring written;
    const fs::path final = root / "publication.jpg";
    Require(!safeexport::CopyRange(source.get(), 0, cookie.bytes.size(), final.wstring(), written, &failure),
            "directory was published as image output");
    if (cookie.callbackFailure) std::rethrow_exception(cookie.callbackFailure);
    Require(cookie.applied && failure.stage == "publish" &&
        (failure.error == EPERM || failure.error == EISDIR) && failure.dosError == 0 && failure.win32Error == 0 &&
        failure.offset == cookie.bytes.size() && failure.requested == cookie.bytes.size() &&
        failure.actual == cookie.bytes.size() && written.empty() && !fs::exists(final),
        "real directory publication denial was lost or mislabeled");
    NoTemporary(root);
}

void FirstFailureSurvivesClose(const fs::path& root)
{
    Cookie cookie{root, std::string(64, 'e'), 0, Fault::closeWriterThenFailRead, false, -1, {}};
    auto source = CookieSource(cookie);
    safeexport::Failure failure;
    std::wstring written;
    const fs::path final = root / "double-failure.jpg";
    Require(!safeexport::CopyRange(source.get(), 0, cookie.bytes.size(), final.wstring(), written, &failure),
            "injected read and writer-close failures published an output");
    if (cookie.callbackFailure) std::rethrow_exception(cookie.callbackFailure);
    // The descriptor is invalid for the real fclose as well as here. The read
    // operation's EIO must survive that later EBADF and pathname cleanup.
    Require(cookie.applied && cookie.invalidatedDescriptor >= 3 &&
        ::fcntl(cookie.invalidatedDescriptor, F_GETFD) == -1 && errno == EBADF,
        "writer descriptor was not invalid for close");
    Require(failure.stage == "read" && failure.error == EIO && failure.dosError == 0 &&
        failure.win32Error == 0 && failure.offset == 0 && failure.requested == cookie.bytes.size() &&
        failure.actual == 0 && written.empty() && !fs::exists(final),
        "later close/cleanup failure replaced the first read failure");
    NoTemporary(root);
}
#endif
} // namespace

int main()
{
    try {
        Directory directory;
        BasicFailures(directory.root);
#ifndef _WIN32
        NonSeekableSource(directory.root);
#endif
#if defined(__GLIBC__)
        PublicationFailure(directory.root);
        if (fs::is_directory("/proc/self/fd")) FirstFailureSurvivesClose(directory.root);
        else std::puts("SKIP: descriptor invalidation requires /proc/self/fd");
        std::puts("PASS: SafeExport diagnostics, EOF, creation, seek, publication, cleanup, first failure, exact bytes and no overwrite");
#else
        std::puts("PASS: SafeExport diagnostics, EOF, creation, cleanup, exact bytes and no overwrite; GNU fault cases not available");
#endif
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "SafeExport failure regression FAILED: %s\n", error.what());
        return 1;
    }
}
