// Typed product validation routes. GPL-2.0-or-later.
// The original verifier denotes a preserved call path, not proof of the
// particular OS codec/library that eventually supplies pixels.
#pragma once
#include <string_view>
#include <cstdint>

namespace jpegsnoop::app {

// Stable legacy values are retained for the existing diagnostic wire format.
enum class ValidationFamily { png, webp, tiff, bmp, gif, psd, psb, excluded };
enum class ValidationRoute : std::uint8_t {
    png, apng, webp, tiff, dng, bmp, gif, psd, psb, jp2, j2k, jxl,
    jpeg, camera_raw, heic, heif, avif, excluded
};
enum class VerifierPath : std::uint8_t {
    native, original_png, original_webp, original_tiff, original_extra,
    original_jpeg, original_raw, original_heif, original_unspecified
};
enum class ValidationDispatch : std::uint8_t { service, direct_original };
struct ValidationRouteInfo {
    std::string_view name;
    ValidationFamily family;
    VerifierPath original;
    ValidationDispatch dispatch;
};

[[nodiscard]] constexpr ValidationRouteInfo RouteInfo(ValidationRoute route) noexcept {
    using R = ValidationRoute; using F = ValidationFamily; using V = VerifierPath;
    using D = ValidationDispatch;
    switch (route) {
    case R::png: return {"PNG",F::png,V::original_png,D::service};
    case R::apng: return {"APNG",F::png,V::original_png,D::service};
    case R::webp: return {"WEBP",F::webp,V::original_webp,D::service};
    case R::tiff: return {"TIFF",F::tiff,V::original_tiff,D::service};
    case R::dng: return {"DNG",F::excluded,V::original_tiff,D::service};
    case R::bmp: return {"BMP",F::bmp,V::original_extra,D::service};
    case R::gif: return {"GIF",F::gif,V::original_extra,D::service};
    case R::psd: return {"PSD",F::psd,V::original_extra,D::service};
    case R::psb: return {"PSB",F::psb,V::original_extra,D::service};
    case R::jp2: return {"JP2",F::excluded,V::original_extra,D::service};
    case R::j2k: return {"J2K",F::excluded,V::original_extra,D::service};
    case R::jxl: return {"JXL",F::excluded,V::original_extra,D::service};
    // These original routes are classified but not routed through the service.
    case R::jpeg: return {"JPEG",F::excluded,V::original_jpeg,D::direct_original};
    case R::camera_raw: return {"CAMERA_RAW",F::excluded,V::original_raw,D::direct_original};
    case R::heic: return {"HEIC",F::excluded,V::original_heif,D::direct_original};
    case R::heif: return {"HEIF",F::excluded,V::original_heif,D::direct_original};
    case R::avif: return {"AVIF",F::excluded,V::original_heif,D::direct_original};
    case R::excluded: break;
    }
    return {"EXCLUDED",F::excluded,V::original_unspecified,D::service};
}

[[nodiscard]] constexpr ValidationRoute DefaultRoute(ValidationFamily family) noexcept {
    using F = ValidationFamily; using R = ValidationRoute;
    switch (family) {
    case F::png: return R::png;
    case F::webp: return R::webp;
    case F::tiff: return R::tiff;
    case F::bmp: return R::bmp;
    case F::gif: return R::gif;
    case F::psd: return R::psd;
    case F::psb: return R::psb;
    case F::excluded: break;
    }
    return R::excluded;
}
[[nodiscard]] constexpr ValidationRoute PngRoute(bool animated) noexcept {
    return animated ? ValidationRoute::apng : ValidationRoute::png;
}
[[nodiscard]] constexpr ValidationRoute TiffRoute(bool dng) noexcept {
    return dng ? ValidationRoute::dng : ValidationRoute::tiff;
}
[[nodiscard]] constexpr ValidationRoute ExtraImageRoute(std::string_view format) noexcept {
    using R = ValidationRoute;
    if (format == "BMP") return R::bmp;
    if (format == "GIF") return R::gif;
    if (format == "PSD") return R::psd;
    if (format == "PSB") return R::psb;
    if (format == "JP2") return R::jp2;
    if (format == "J2K") return R::j2k;
    if (format == "JXL") return R::jxl;
    return R::excluded;
}
[[nodiscard]] constexpr std::string_view VerifierName(VerifierPath path) noexcept {
    using V = VerifierPath;
    switch (path) {
    case V::native: return "NATIVE";
    case V::original_png: return "ORIGINAL_PNG";
    case V::original_webp: return "ORIGINAL_WEBP";
    case V::original_tiff: return "ORIGINAL_TIFF";
    case V::original_extra: return "ORIGINAL_EXTRA";
    case V::original_jpeg: return "ORIGINAL_JPEG";
    case V::original_raw: return "ORIGINAL_RAW";
    case V::original_heif: return "ORIGINAL_HEIF";
    case V::original_unspecified: break;
    }
    return "ORIGINAL_UNSPECIFIED";
}
static_assert(static_cast<unsigned>(ValidationFamily::excluded)==7);
} // namespace jpegsnoop::app
