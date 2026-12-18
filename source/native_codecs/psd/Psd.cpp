#include "Psd.h"
#include "DeflatePrefix.h"
#include "../upstream/tiff_packbits.hpp"

#include <algorithm>
#include <new>
#include <stdexcept>
#include <utility>

namespace jpegsnoop::codecs::psd {
namespace {
using View = std::span<const std::uint8_t>;
struct Failure { Status status; Reason reason; };
[[noreturn]] void malformed() { throw Failure{Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE}; }
[[noreturn]] void unavailable(Reason reason) { throw Failure{Status::CODEC_UNAVAILABLE, reason}; }

class Reader {
public:
    explicit Reader(View bytes) : bytes_(bytes) {}
    std::size_t position() const noexcept { return at_; }
    std::size_t remaining() const noexcept { return bytes_.size() - at_; }
    View take(std::uint64_t size) {
        if (size > remaining()) malformed();
        const auto n = static_cast<std::size_t>(size);
        const auto value = bytes_.subspan(at_, n);
        at_ += n;
        return value;
    }
    std::uint8_t u8() { return take(1)[0]; }
    std::uint16_t u16() {
        const auto b = take(2);
        return static_cast<std::uint16_t>((std::uint16_t(b[0]) << 8) | b[1]);
    }
    std::uint32_t u32() {
        const auto b = take(4);
        std::uint32_t value = 0;
        for (const auto v : b) value = (value << 8) | v;
        return value;
    }
    std::uint64_t u64() {
        const auto b = take(8);
        std::uint64_t value = 0;
        for (const auto v : b) value = (value << 8) | v;
        return value;
    }
private:
    View bytes_;
    std::size_t at_ = 0;
};

bool signature(View b, const char* value) noexcept {
    return b.size() == 4 && b[0] == value[0] && b[1] == value[1] &&
        b[2] == value[2] && b[3] == value[3];
}

void limits(const Limits& l) {
    constexpr Limits cap{};
    if (!l.input_bytes || l.input_bytes > cap.input_bytes ||
        !l.sample_bytes || l.sample_bytes > cap.sample_bytes ||
        !l.raster_bytes || l.raster_bytes > cap.raster_bytes ||
        !l.rows || l.rows > cap.rows || !l.resources || l.resources > cap.resources)
        unavailable(Reason::INVALID_REQUEST);
}

std::uint64_t digest(View data) noexcept {
    std::uint64_t value = 14695981039346656037ull;
    for (const auto b : data) { value ^= b; value *= 1099511628211ull; }
    return value;
}

void resources(View bytes, Result& result, const Limits& budget) {
    Reader r(bytes);
    while (r.remaining()) {
        if (result.resource_count == budget.resources) unavailable(Reason::LIMIT_EXCEEDED);
        ++result.resource_count;
        if (!signature(r.take(4), "8BIM")) unavailable(Reason::UNSUPPORTED_VARIANT);
        const auto id = r.u16();
        const auto name_size = r.u8();
        (void)r.take(name_size);
        if ((1u + name_size) % 2u) (void)r.take(1);
        const auto size = r.u32();
        const auto data = r.take(size);
        if (size % 2u) (void)r.take(1);
        if (id == 1057) { // VersionInfo; the real merged-data bit is significant.
            if (result.version_info_present) ++result.opaque_resources;
            result.version_info_present = true;
            Reader v(data);
            if (v.u32() != 1) unavailable(Reason::UNSUPPORTED_VARIANT);
            const auto real = v.u8();
            if (real > 1) malformed();
            result.real_merged_data = result.real_merged_data && real != 0;
            const auto writer_units = v.u32();
            (void)v.take(std::uint64_t(writer_units) * 2);
            const auto reader_units = v.u32();
            (void)v.take(std::uint64_t(reader_units) * 2);
            (void)v.u32(); // File version; metadata, not a format admission gate.
            if (v.remaining()) ++result.opaque_resources;
        } else if (id == 1033 || id == 1036) {
            ++result.thumbnail_resources;
            ++result.opaque_resources;
        } else if (id == 1039) {
            result.icc_profile_present = true;
        } else if (id != 1005 && id != 1041) {
            // Only ResolutionInfo, ICC profile/untagged marker and VersionInfo
            // are admitted as metadata here. Unknown/private blocks can carry
            // visual data, so a successful merged raster cannot close them.
            ++result.opaque_resources;
        }
    }
}

void layer_count(View bytes, bool psb, Result& result) noexcept {
    // This section is deliberately opaque. Expose a leading bounded count
    // only, without accepting/rejecting its unqualified internal grammar.
    const std::size_t width = psb ? 8 : 4;
    if (bytes.size() < width) return;
    std::uint64_t size = 0;
    for (std::size_t i = 0; i < width; ++i) size = (size << 8) | bytes[i];
    if (size < 2 || size > bytes.size() - width) return;
    const auto count = (std::uint32_t(bytes[width]) << 8) | bytes[width + 1];
    result.layer_count_known = true;
    result.merged_alpha_declared = count >= 32768;
    result.declared_layers = result.merged_alpha_declared ? 65536 - count : count;
}

void predict(std::vector<std::uint8_t>& samples, std::uint32_t width, std::uint16_t depth) noexcept {
    const std::size_t row = std::size_t(width) * (depth / 8);
    for (std::size_t y = 0; y < samples.size(); y += row) {
        if (depth == 8) {
            for (std::size_t x = 1; x < row; ++x)
                samples[y + x] = static_cast<std::uint8_t>(samples[y + x] + samples[y + x - 1]);
        } else {
            std::uint32_t previous = (std::uint32_t(samples[y]) << 8) | samples[y + 1];
            for (std::size_t x = 2; x < row; x += 2) {
                const auto delta = (std::uint32_t(samples[y + x]) << 8) | samples[y + x + 1];
                previous = (previous + delta) & 65535u;
                samples[y + x] = static_cast<std::uint8_t>(previous >> 8);
                samples[y + x + 1] = static_cast<std::uint8_t>(previous);
            }
        }
    }
}

void render(Result& result) {
    const auto pixels = std::size_t(result.width) * result.height;
    const auto sample_step = result.depth / 8;
    const auto plane = pixels * sample_step;
    result.bgra.resize(pixels * 4);
    for (std::size_t p = 0; p < pixels; ++p) {
        const auto r = result.planar_samples[p * sample_step];
        const auto g = result.color_mode == 1 ? r : result.planar_samples[plane + p * sample_step];
        const auto b = result.color_mode == 1 ? r : result.planar_samples[plane * 2 + p * sample_step];
        result.bgra[p * 4] = b;
        result.bgra[p * 4 + 1] = g;
        result.bgra[p * 4 + 2] = r;
        result.bgra[p * 4 + 3] = 255;
    }
}

void decode(View bytes, const Options& options, Result& result) {
    limits(options.limits);
    if (bytes.size() > options.limits.input_bytes) unavailable(Reason::LIMIT_EXCEEDED);
    if (bytes.size() < 4 || !signature(bytes.first(4), "8BPS")) return;
    Reader r(bytes);
    (void)r.take(4);
    const auto version = r.u16();
    if (version != 1 && version != 2) unavailable(Reason::UNSUPPORTED_VARIANT);
    result.format = version == 1 ? Format::PSD : Format::PSB;
    for (const auto v : r.take(6)) if (v) malformed();
    result.channels = r.u16();
    result.height = r.u32(); result.width = r.u32();
    result.depth = r.u16(); result.color_mode = r.u16();
    const std::uint32_t max_dimension = version == 1 ? 30000u : 300000u;
    if (!result.channels || result.channels > 56 || !result.width || !result.height ||
        result.width > max_dimension || result.height > max_dimension) malformed();
    if ((result.depth != 8 && result.depth != 16) ||
        (result.color_mode != 1 && result.color_mode != 3)) unavailable(Reason::UNSUPPORTED_VARIANT);
    const unsigned base_channels = result.color_mode == 1 ? 1u : 3u;
    if (result.channels < base_channels) malformed();
    result.extra_channels_uninterpreted = result.channels != base_channels;
    const auto pixels = std::uint64_t(result.width) * result.height;
    result.expected_sample_bytes = pixels * result.channels * (result.depth / 8);
    const auto rows = std::uint64_t(result.height) * result.channels;
    if (result.expected_sample_bytes > options.limits.sample_bytes ||
        pixels * 4 > options.limits.raster_bytes || rows > options.limits.rows)
        unavailable(Reason::LIMIT_EXCEEDED);
    result.color_data_bytes = r.u32(); (void)r.take(result.color_data_bytes);
    result.resource_bytes = r.u32();
    resources(r.take(result.resource_bytes), result, options.limits);
    result.layer_mask_bytes = version == 1 ? r.u32() : r.u64();
    const auto layers = r.take(result.layer_mask_bytes);
    result.unvalidated_layer_data = !layers.empty();
    layer_count(layers, version == 2, result);
    result.compression = r.u16();
    if (result.compression > 3) unavailable(Reason::UNSUPPORTED_VARIANT);
    const auto expected = static_cast<std::size_t>(result.expected_sample_bytes);
    const auto data_start = r.position();
    View raw, row_table, rle;
    if (result.compression == 0) {
        raw = r.take(expected);
    } else if (result.compression == 1) {
        row_table = r.take(rows * (version == 1 ? 2 : 4));
        Reader counts(row_table);
        std::uint64_t total = 0;
        while (counts.remaining()) {
            const auto n = version == 1 ? counts.u16() : counts.u32();
            if (!n) malformed();
            total += n; // <= 2^32 * qualified row cap, never uint64 overflow.
        }
        rle = r.take(total);
    } else {
        const auto zipped = bytes.subspan(data_start);
        if (zipped.size() < 6) malformed();
        const unsigned cmf = zipped[0], flg = zipped[1];
        if ((cmf * 256 + flg) % 31) malformed();
        if ((cmf & 15) != 8 || (cmf >> 4) > 7 || (flg & 32))
            unavailable(Reason::UNSUPPORTED_VARIANT);
    }
    if (result.compression < 2) {
        result.container_bytes = r.position();
        result.container_extent_known = true;
        result.trailing_bytes = bytes.size() - r.position();
    }
    if (!options.decode_pixels) {
        result.status = Status::STRUCTURE_ONLY;
        result.reason = Reason::STRUCTURE_REQUESTED;
        return;
    }
    result.decode_attempted = true;
    if (result.compression == 0) {
        result.planar_samples.assign(raw.begin(), raw.end());
    } else if (result.compression == 1) {
        result.planar_samples.reserve(expected);
        Reader counts(row_table), payload(rle);
        const auto row_bytes = std::size_t(result.width) * (result.depth / 8);
        while (counts.remaining()) {
            const auto n = version == 1 ? counts.u16() : counts.u32();
            auto row = cpv::decode_tiff_packbits(payload.take(n), row_bytes, 1);
            result.planar_samples.insert(result.planar_samples.end(), row.begin(), row.end());
        }
    } else {
        const auto zipped = bytes.subspan(data_start);
        const bool clamped = zipped.size() > cpv::deflate::prefix_input_limit;
        cpv::deflate::InflatedPrefix decoded;
        try {
            decoded = cpv::deflate::inflate_zlib_prefix(
                zipped.first(std::min(zipped.size(), cpv::deflate::prefix_input_limit)), expected);
        } catch (const std::runtime_error&) {
            if (clamped) unavailable(Reason::LIMIT_EXCEEDED);
            throw;
        }
        result.planar_samples = std::move(decoded.bytes);
        result.container_bytes = data_start + decoded.consumed;
        result.container_extent_known = true;
        result.trailing_bytes = bytes.size() - result.container_bytes;
        if (result.compression == 3) predict(result.planar_samples, result.width, result.depth);
    }
    if (result.planar_samples.size() != expected) unavailable(Reason::UPSTREAM_REJECTION_UNCLASSIFIED);
    render(result);
    result.merged_decoded = true;
    result.decoded_channels = result.channels;
    result.decoded_sample_bytes = result.planar_samples.size();
    result.sample_digest = digest(result.planar_samples);
    result.bgra_digest = digest(result.bgra);
    result.all_visual_content_covered = !result.unvalidated_layer_data &&
        !result.extra_channels_uninterpreted && !result.color_data_bytes &&
        !result.opaque_resources && result.real_merged_data && !result.trailing_bytes;
    result.status = result.all_visual_content_covered ? Status::FULL_DECODE : Status::STRUCTURE_ONLY;
    result.reason = result.all_visual_content_covered ? Reason::NONE : Reason::PARTIAL_IMAGE_COVERAGE;
}
} // namespace

Result decode_merged(View bytes, const Options& options) noexcept {
    Result result;
    result.supplied_bytes = bytes.size();
    try { decode(bytes, options, result); }
    catch (const Failure& failure) { result.status = failure.status; result.reason = failure.reason; }
    catch (const std::bad_alloc&) { result.status = Status::CODEC_UNAVAILABLE; result.reason = Reason::RESOURCE_UNAVAILABLE; }
    catch (...) { result.status = Status::CODEC_UNAVAILABLE; result.reason = Reason::UPSTREAM_REJECTION_UNCLASSIFIED; }
    if (!result.merged_decoded) {
        // Do not retain a failed candidate's partially allocated raster.
        std::vector<std::uint8_t>{}.swap(result.planar_samples);
        std::vector<std::uint8_t>{}.swap(result.bgra);
    }
    return result;
}

const char* name(Format format) noexcept {
    switch (format) {
    case Format::PSD: return "PSD";
    case Format::PSB: return "PSB";
    default: return "UNKNOWN";
    }
}
} // namespace jpegsnoop::codecs::psd
