// Optional synchronous observation of an existing repair verification return.
// GPL-2.0-or-later. No codec calls, I/O, allocation, TLS or global observer.
#pragma once
#include <cstdint>
#include <string>
namespace modernrepair {
// The caller may route a closed candidate only after verification. Diagnostic
// and standalone codec tools can continue to supply a literal output stem.
// For PNG, WebP, BMP and GIF a router also opts in to retaining structurally
// rechecked candidates rejected by the decoder, exclusively as unverified.
enum class Grade { verified, halfOrMore, underHalf, partial, structureOnly, unverified };
using Destination = std::wstring (*)(const std::wstring&, Grade);
constexpr Grade Coverage(std::uint64_t samples, std::uint64_t total) noexcept {
    if (!samples || !total || samples > total) return Grade::partial;
    return samples >= total - samples ? Grade::halfOrMore : Grade::underHalf;
}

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
