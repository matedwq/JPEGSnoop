// JPEGsnoop Modern 1.8.6.4.6.7 - independent HEIC/HEIF/AVIF pixel verification.
// Runtime adapter to the public libheif C API (ABI checked against libheif 1.23.7).
// libheif itself is LGPL-3.0-only; see third_party/libheif/README.md.
// Image bits remain in the extracted original; no image is re-encoded here.
#include "HeifBuiltinDecoder.h"

#include <cstdint>
#include <cstdio>
#include <limits>
#include <mutex>
#include <string>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <dlfcn.h>
#include <sys/types.h>
#endif

namespace modernheif {
namespace {

// Only the stable, public C ABI of libheif is used. Compiling this adapter
// does not require the vendor SDK and never pulls libheif into the EXE import
// table, which permits a WIC-only installation without codec DLLs.
struct Context;
struct ImageHandle;
struct Image;

struct Error {
    int code;
    int subcode;
    const char* message;
};

struct Reader {
    int reader_api_version;
    std::int64_t (*get_position)(void*);
    int (*read)(void*, std::size_t, void*);
    int (*seek)(std::int64_t, void*);
    int (*wait_for_file_size)(std::int64_t, void*);
};

struct Api {
#ifdef _WIN32
    HMODULE library = nullptr;
#else
    void* library = nullptr;
#endif
    Error (*init)(void*) = nullptr;
    void (*deinit)() = nullptr;
    Context* (*alloc)() = nullptr;
    void (*freeContext)(Context*) = nullptr;
    Error (*read)(Context*, const Reader*, void*, const void*) = nullptr;
    Error (*primary)(Context*, ImageHandle**) = nullptr;
    void (*freeHandle)(const ImageHandle*) = nullptr;
    Error (*decode)(const ImageHandle*, Image**, int, int, const void*) = nullptr;
    void (*freeImage)(const Image*) = nullptr;
    int (*width)(const Image*, int) = nullptr;
    int (*height)(const Image*, int) = nullptr;
    const unsigned char* (*plane)(const Image*, int, int*) = nullptr;
    void (*sizeLimit)(Context*, int) = nullptr;
    bool ready = false;
};

#ifdef _WIN32
std::wstring ProgramCodecPath()
{
    std::wstring executable(32768, L'\0');
    const DWORD size = ::GetModuleFileNameW(nullptr, &executable[0],
        static_cast<DWORD>(executable.size()));
    if (size == 0 || size >= executable.size()) return L"";
    executable.resize(size);
    const std::wstring::size_type slash = executable.find_last_of(L"\\/");
    return slash == std::wstring::npos ? L"" :
        executable.substr(0, slash + 1) + L"codecs\\libheif.dll";
}
#endif

template <typename T>
bool Resolve(Api& api, T& output, const char* name)
{
#ifdef _WIN32
    output = reinterpret_cast<T>(::GetProcAddress(api.library, name));
#else
    output = reinterpret_cast<T>(::dlsym(api.library, name));
#endif
    return output != nullptr;
}

const Api& Library()
{
    static Api api;
    static std::once_flag once;
    std::call_once(once, []() {
#ifdef _WIN32
        const std::wstring path = ProgramCodecPath();
        if (path.empty()) return;
        // Absolute path plus DLL-load-directory restriction: no PATH hijack.
        api.library = ::LoadLibraryExW(path.c_str(), nullptr,
            LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
#else
        api.library = ::dlopen("libheif.so.1", RTLD_NOW | RTLD_LOCAL);
#endif
        if (!api.library) return;
        api.ready =
            Resolve(api, api.init, "heif_init") &&
            Resolve(api, api.deinit, "heif_deinit") &&
            Resolve(api, api.alloc, "heif_context_alloc") &&
            Resolve(api, api.freeContext, "heif_context_free") &&
            Resolve(api, api.read, "heif_context_read_from_reader") &&
            Resolve(api, api.primary, "heif_context_get_primary_image_handle") &&
            Resolve(api, api.freeHandle, "heif_image_handle_release") &&
            Resolve(api, api.decode, "heif_decode_image") &&
            Resolve(api, api.freeImage, "heif_image_release") &&
            Resolve(api, api.width, "heif_image_get_width") &&
            Resolve(api, api.height, "heif_image_get_height") &&
            Resolve(api, api.plane, "heif_image_get_plane_readonly");
        // This limit is optional for compatibility with older libheif builds.
        Resolve(api, api.sizeLimit, "heif_context_set_maximum_image_size_limit");
    });
    return api;
}

// libheif's public heif_init/heif_deinit API is reference-counted. Keep one
// matching pair per worker instead of unloading/reinitializing codec plugins
// for every recovered AVIF/HEIF file. Context, image handle and decoded
// pixel plane are still allocated and released independently for each file.
struct WorkerLibraryInit {
    const Api* api = nullptr;
    bool active = false;

    Error Acquire(const Api& library) {
        if (active) return {0, 0, nullptr};
        const Error result = library.init(nullptr);
        if (result.code == 0) {
            api = &library;
            active = true;
        }
        // A transient init error is retried on the next candidate, exactly
        // as with the old per-file initialization.
        return result;
    }
    ~WorkerLibraryInit() {
        if (active) api->deinit();
    }
};

WorkerLibraryInit& LibraryThreadState()
{
    static thread_local WorkerLibraryInit state;
    return state;
}

bool Seek(FILE* file, std::int64_t offset)
{
    if (offset < 0) return false;
#ifdef _WIN32
    return _fseeki64(file, offset, SEEK_SET) == 0;
#else
    return fseeko(file, static_cast<off_t>(offset), SEEK_SET) == 0;
#endif
}

std::int64_t Position(FILE* file)
{
#ifdef _WIN32
    return _ftelli64(file);
#else
    return static_cast<std::int64_t>(ftello(file));
#endif
}

struct Source {
    FILE* file;
    std::int64_t length;
};

std::int64_t GetPosition(void* user)
{
    return Position(static_cast<Source*>(user)->file);
}

int ReadBytes(void* buffer, std::size_t bytes, void* user)
{
    if (bytes == 0) return 0;
    return std::fread(buffer, 1, bytes, static_cast<Source*>(user)->file) == bytes
        ? 0 : -1;
}

int SeekPosition(std::int64_t at, void* user)
{
    return Seek(static_cast<Source*>(user)->file, at) ? 0 : -1;
}

int WaitForSize(std::int64_t requested, void* user)
{
    // 0: size reached; 2: beyond EOF (heif_reader_grow_status).
    const Source* src = static_cast<Source*>(user);
    return requested >= 0 && requested <= src->length ? 0 : 2;
}

bool MissingDecoder(const Error& error)
{
    return error.code == 3 || error.code == 4 || error.subcode == 6003;
}

std::string Describe(const Error& error)
{
    if (!error.message) return "libheif returned an unspecified error";
    const std::string message(error.message);
    return message.substr(0, 220);
}

} // namespace

BuiltinDecodeResult DecodeWithBuiltin(const std::wstring& path)
{
    BuiltinDecodeResult result;
    const Api& api = Library();
    if (!api.ready) {
        result.detail = "Bundled libheif codec runtime is not available";
        return result;
    }
    result.backend = "LIBHEIF";

    FILE* file = nullptr;
#ifdef _WIN32
    if (_wfopen_s(&file, path.c_str(), L"rb") != 0) file = nullptr;
#else
    const std::string utf8(path.begin(), path.end());
    file = std::fopen(utf8.c_str(), "rb");
#endif
    if (!file) {
        result.status = "DECODE_FAILED";
        result.detail = "Could not open the extracted original for pixel decode";
        return result;
    }
    if (!Seek(file, 0)) {
        std::fclose(file);
        result.status = "DECODE_FAILED";
        return result;
    }
#ifdef _WIN32
    const bool measured = _fseeki64(file, 0, SEEK_END) == 0;
#else
    const bool measured = fseeko(file, 0, SEEK_END) == 0;
#endif
    const std::int64_t length = measured ? Position(file) : -1;
    if (length < 0 || !Seek(file, 0)) {
        std::fclose(file);
        result.status = "DECODE_FAILED";
        result.detail = "Could not determine extracted original size";
        return result;
    }
    Source source = {file, length};
    const Reader reader = {1, &GetPosition, &ReadBytes, &SeekPosition, &WaitForSize};

    const Error init = LibraryThreadState().Acquire(api);
    if (init.code != 0) {
        result.detail = Describe(init);
        std::fclose(file);
        return result;
    }
    Context* ctx = api.alloc();
    ImageHandle* handle = nullptr;
    Image* decoded = nullptr;
    do {
        if (!ctx) { result.detail = "libheif context allocation failed"; break; }
        if (api.sizeLimit) api.sizeLimit(ctx, 30000);
        const Error loaded = api.read(ctx, &reader, &source, nullptr);
        if (loaded.code != 0) {
            result.status = MissingDecoder(loaded) ? "CODEC_UNAVAILABLE" : "DECODE_FAILED";
            result.detail = Describe(loaded);
            break;
        }
        const Error primary = api.primary(ctx, &handle);
        if (primary.code != 0 || !handle) {
            result.status = MissingDecoder(primary) ? "CODEC_UNAVAILABLE" : "DECODE_FAILED";
            result.detail = Describe(primary);
            break;
        }
        // RGB color space=1, interleaved RGB=10, from the libheif public C API.
        const Error convert = api.decode(handle, &decoded, 1, 10, nullptr);
        if (convert.code != 0 || !decoded) {
            result.status = MissingDecoder(convert) ? "CODEC_UNAVAILABLE" : "DECODE_FAILED";
            result.detail = Describe(convert);
            break;
        }
        const int width = api.width(decoded, 10);
        const int height = api.height(decoded, 10);
        int stride = 0;
        const unsigned char* pixels = api.plane(decoded, 10, &stride);
        if (width <= 0 || height <= 0 || width > 30000 || height > 30000 ||
            stride <= 0 || !pixels ||
            static_cast<std::int64_t>(stride) < static_cast<std::int64_t>(width) * 3) {
            result.status = "DECODE_FAILED";
            result.detail = "Decoder did not return a complete RGB image plane";
            break;
        }
        // heif_decode_image has already decoded the full primary image. Touch
        // the first and last valid rows to verify the returned plane address.
        volatile unsigned char sample = pixels[0];
        sample ^= pixels[static_cast<std::size_t>(height - 1) *
            static_cast<std::size_t>(stride) + static_cast<std::size_t>(width - 1) * 3];
        (void)sample;
        result.status = "DECODE_OK";
        result.detail = "Full primary-image RGB pixels decoded by bundled libheif";
    } while (false);
    if (decoded) api.freeImage(decoded);
    if (handle) api.freeHandle(handle);
    if (ctx) api.freeContext(ctx);
    std::fclose(file);
    return result;
}

} // namespace modernheif
