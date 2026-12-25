// Optional synchronous observation of an existing repair verification return.
// GPL-2.0-or-later. No codec calls, I/O, allocation, TLS or global observer.
#pragma once
#include <string>
namespace modernrepair {
enum class Phase { source, candidate };
struct Verification {
    const char* family;
    Phase phase;
    const std::wstring& original;
    const std::wstring& checked;
    const char* status;
    const char* backend;
};
struct Observer {
    void* context = nullptr;
    void (*callback)(void*, const Verification&) noexcept = nullptr;
    void Emit(const char* family, Phase phase, const std::wstring& original,
              const std::wstring& checked, const char* status,
              const char* backend = "") const noexcept {
        if (callback) callback(context, {family, phase, original, checked, status, backend});
    }
};
} // namespace modernrepair
