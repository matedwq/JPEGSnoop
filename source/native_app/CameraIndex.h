// JPEGsnoop native camera metadata and embedded previews. GPL-2.0-or-later.
#pragma once
#include "../native_core/RandomAccess.h"
#include "../native_codecs/Jpeg.h"
#include <string_view>
#include <vector>

namespace jpegsnoop::app {

enum class CameraPart { directory, metadata, image, preview, media };
struct CameraRange {
    CameraPart kind{};
    std::uint32_t tag{};
    core::ByteRange source{};
};

struct CameraIndex {
    // All ranges use the original reader's 64-bit coordinates. A successful
    // index never asserts full decoding of the sensor or private metadata.
    codecs::Status status = codecs::Status::CODEC_UNAVAILABLE;
    codecs::Reason reason = codecs::Reason::UNKNOWN_FORMAT;
    std::string_view family;
    std::uint64_t extent = 0, metadataRead = 0;
    std::uint32_t directories = 0, entries = 0, shared = 0;
    unsigned orientation = 1;
    std::vector<CameraRange> ranges;
    bool Indexed() const noexcept {
        return status == codecs::Status::STRUCTURE_ONLY && reason == codecs::Reason::PARTIAL_IMAGE_COVERAGE;
    }
};

struct CameraPreview {
    core::ByteRange source{};
    codecs::Jpeg jpeg;
    unsigned attempted = 0, decoded = 0;
};

// This supplemental index never determines what to carve. Failed traversal
// returns no usable ranges. JPEG evidence belongs to its exact slice only.
[[nodiscard]] CameraIndex IndexCamera(core::RandomAccessReader& input) noexcept;
[[nodiscard]] CameraPreview DecodeCameraPreview(core::RandomAccessReader& input,
                                                const CameraIndex& index) noexcept;

} // namespace jpegsnoop::app
