// Verification of immutable recovered ranges and closed repair candidates.
// GPL-2.0-or-later.
#pragma once
#include "../native_codecs/Validation.h"
#include "ValidationRoutes.h"
#include <string>
#include <cstdio>

namespace modernjpeg {
std::span<const unsigned char> BaselineDefaults(std::FILE*,std::uint64_t& sos) noexcept;
}

namespace jpegsnoop::app {
namespace admission { class JpegMemo; }

struct MediaRequest {
    ValidationRoute route;
    unsigned width=0,height=0;
    unsigned frames=0; // WebP ANMF count. Zero for a still.
    bool animated=false;
    unsigned scans=0;
    std::uint64_t bytes=0;
    bool detectIso=false; // Select HEIF/AVIF from the actual item graph.
    std::uint64_t sos=0;
    std::span<const unsigned char> defaultTables{};
    admission::JpegMemo* sameInput=nullptr;
};

struct MediaProof {
    codecs::Result evidence;
    ValidationRoute route=ValidationRoute::excluded;
    // A preview and full sensor coverage are distinct observations.
    unsigned previews=0;
    const char* Status() const noexcept {
        if (evidence.complete()) return "DECODE_OK";
        if (evidence.status==codecs::Status::DECODE_FAILED) return "DECODE_FAILED";
        if (evidence.status==codecs::Status::STRUCTURE_ONLY) return "STRUCTURE_ONLY";
        return "CODEC_UNAVAILABLE";
    }
};

// The two generic recovery APIs (extra and ISO) also support signature
// detection. A caller with an identified family should always supply it.
MediaProof VerifyMedia(const std::wstring& path,MediaRequest request) noexcept;

} // namespace jpegsnoop::app
