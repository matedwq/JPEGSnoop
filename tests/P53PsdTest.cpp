#include "P53PsdFixtures.h"
#include "P53PsdReport.h"
#include "../source/native_codecs/psd/DeflatePrefix.h"
#include <iostream>
#include <string>
#include <utility>

namespace {
using namespace p53;
namespace psd = jpegsnoop::codecs::psd;
using S = jpegsnoop::codecs::Status;
using R = jpegsnoop::codecs::Reason;
struct Case { std::string name; psd::Result result; Bytes expected_samples, expected_bgra; };
std::vector<Case> cases;
std::uint64_t independent_pixels = 0;
void check(const std::string& name, const Fixture& fixture, S status = S::FULL_DECODE,
           R reason = R::NONE, const psd::Options& options = {}) {
    auto result = psd::decode_merged(fixture.bytes, options);
    if (result.status != status || result.reason != reason)
        throw std::runtime_error(name + ": unexpected status " + p53::status(result.status) + "/" + p53::reason(result.reason));
    Bytes expected_samples, expected_bgra;
    if (result.merged_decoded) {
        require(result.planar_samples == fixture.samples, "all merged samples equal independent source");
        require(result.bgra == fixture.bgra, "every displayed pixel equals source mapping");
        require(result.decoded_channels == fixture.channels && result.decoded_sample_bytes == fixture.samples.size(), "channel/sample coverage");
        expected_samples = fixture.samples; expected_bgra = fixture.bgra;
        independent_pixels += fixture.bgra.size() / 4;
    } else require(result.planar_samples.empty() && result.bgra.empty(), "no synthetic pixels after rejection");
    if (status == S::FULL_DECODE)
        require(result.container_extent_known && result.container_bytes == fixture.bytes.size() &&
                result.all_visual_content_covered && result.merged_decoded, "full coverage extent");
    cases.push_back({name, std::move(result), std::move(expected_samples), std::move(expected_bgra)});
}
template<class F> void mutate(const char* name, F edit, S status, R reason) {
    Fixture f; f.build(); edit(f); check(name, f, status, reason);
}

std::uint64_t prefix_contracts() {
    std::uint64_t count = 0;
    for (const auto mode : {cpv::deflate::BlockMode::stored, cpv::deflate::BlockMode::fixed, cpv::deflate::BlockMode::dynamic}) {
        for (const std::size_t n : {0u, 1u, 2u, 255u, 256u, 257u, 65535u, 65536u}) {
            Bytes raw(n);
            for (std::size_t i = 0; i < n; ++i) raw[i] = static_cast<std::uint8_t>((i * i + i * 23) % 251);
            auto encoded = cpv::deflate::encode_zlib(raw, 128, mode);
            const auto original_size = encoded.size();
            require(cpv::deflate::inflate_zlib(encoded, n) == raw, "strict original decoder oracle");
            encoded.insert(encoded.end(), {0, 0xff, 0x78, 0x01, 0x03, 0, 0, 0, 0, 1});
            const auto decoded = cpv::deflate::inflate_zlib_prefix(encoded, n);
            require(decoded.bytes == raw && decoded.consumed == original_size, "prefix endpoint from actual final block");
            bool strict_rejects = false;
            try { (void)cpv::deflate::inflate_zlib(encoded, n); }
            catch (const std::runtime_error&) { strict_rejects = true; }
            require(strict_rejects, "original strict stream still rejects suffix");
            encoded[original_size - 1] ^= 1;
            bool checksum_rejects = false;
            try { (void)cpv::deflate::inflate_zlib_prefix(encoded, n); }
            catch (const std::runtime_error&) { checksum_rejects = true; }
            require(checksum_rejects, "prefix checks its own footer, not trailing bytes");
            ++count;
        }
    }
    bool limited = false;
    try { (void)cpv::deflate::inflate_zlib_prefix(Bytes{0x78,1,3,0,0,0,0,1}, cpv::pack::limit + 1); }
    catch (const std::runtime_error&) { limited = true; }
    require(limited, "prefix retains original output cap");
    return count + 1;
}
} // namespace

int main() {
    try {
        for (const unsigned version : {1u, 2u}) for (const unsigned mode : {1u, 3u})
            for (const unsigned depth : {8u, 16u}) for (const unsigned compression : {0u, 1u, 2u, 3u}) {
                Fixture f; f.version = version; f.mode = mode; f.channels = mode == 1 ? 1 : 3;
                f.depth = depth; f.compression = compression; f.build();
                const char* methods[] = {"raw", "RLE", "ZIP", "ZIP-prediction"};
                check(std::string(version == 1 ? "PSD-" : "PSB-") + (mode == 1 ? "gray-" : "RGB-") +
                    std::to_string(depth) + "-" + methods[compression], f);
            }
        Fixture f;
        f.version = 2; f.width = 70000; f.height = 1; f.mode = 1; f.channels = 1; f.compression = 1; f.build();
        check("PSB-RLE-u32-row-size", f);
        f = Fixture{}; f.width = 259; f.repeated = true; f.compression = 1; f.build(); check("PackBits-repeat-and-no-op", f);
        f = Fixture{}; f.depth = 16; f.compression = 3; f.blocks = cpv::deflate::BlockMode::fixed; f.build(); check("ZIP-fixed-Huffman", f);
        f.blocks = cpv::deflate::BlockMode::dynamic; f.build(); check("ZIP-dynamic-Huffman", f);
        f = Fixture{}; f.width = 1; f.height = 1; f.depth = 16; f.compression = 3; f.build(); check("single-pixel-prediction-row", f);
        f = Fixture{}; f.resources = resource(1057, version_info(true));
        append(f.resources, resource(1005, Bytes(16, 0))); append(f.resources, resource(1039, Bytes{'i','c','c'}));
        append(f.resources, resource(1041, Bytes{1})); f.build(); check("known-metadata-real-merged", f);

        f = Fixture{}; f.version = 2; be(f.layers, 2, 8); be(f.layers, 65534, 2); f.build();
        check("layers-negative-count-coverage", f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);
        require(cases.back().result.layer_count_known && cases.back().result.declared_layers == 2 && cases.back().result.merged_alpha_declared, "diagnostic signed layer count");
        f = Fixture{}; f.layers = Bytes(4, 0); f.build(); check("opaque-layer-section", f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);
        f = Fixture{}; f.channels = 4; f.build(); check("extra-merged-channel", f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);
        f = Fixture{}; f.resources = resource(1036, Bytes{0,1,2,3}); f.build(); check("unvalidated-thumbnail", f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);
        f.resources = resource(4000, Bytes{1,2,3}); f.build(); check("unknown-resource-payload", f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);
        f = Fixture{}; f.color = Bytes{1,2,3}; f.build(); check("uninterpreted-color-section", f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);
        for (unsigned compression : {0u, 1u, 2u}) {
            f = Fixture{}; f.compression = compression; f.build(); const auto size = f.bytes.size();
            append(f.bytes, Bytes{'s','u','f','f','i','x'});
            check("trailing-data-" + std::to_string(compression), f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);
            require(cases.back().result.container_bytes == size && cases.back().result.trailing_bytes == 6, "exact leading extent");
        }
        f = Fixture{}; f.resources = resource(1057, version_info(false)); f.build(); check("merged-placeholder-not-real", f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);
        f.resources = resource(1057, version_info(true)); const auto duplicate = f.resources; append(f.resources, duplicate); f.build();
        check("duplicate-version-info", f, S::STRUCTURE_ONLY, R::PARTIAL_IMAGE_COVERAGE);

        psd::Options options; options.decode_pixels = false;
        f = Fixture{}; f.build(); check("structure-only-raw", f, S::STRUCTURE_ONLY, R::STRUCTURE_REQUESTED, options);
        f.compression = 3; f.build(); check("structure-only-ZIP", f, S::STRUCTURE_ONLY, R::STRUCTURE_REQUESTED, options);
        require(!cases.back().result.container_extent_known, "ZIP extent requires final-block decode");
        mutate("not-PSD", [](auto& x){x.bytes[0] = 0;}, S::CODEC_UNAVAILABLE, R::UNKNOWN_FORMAT);
        mutate("future-version", [](auto& x){set(x.bytes, 4, 3, 2);}, S::CODEC_UNAVAILABLE, R::UNSUPPORTED_VARIANT);
        mutate("unsupported-depth-32", [](auto& x){set(x.bytes, 22, 32, 2);}, S::CODEC_UNAVAILABLE, R::UNSUPPORTED_VARIANT);
        mutate("unsupported-depth-1", [](auto& x){set(x.bytes, 22, 1, 2);}, S::CODEC_UNAVAILABLE, R::UNSUPPORTED_VARIANT);
        mutate("unsupported-CMYK", [](auto& x){set(x.bytes, 24, 4, 2);}, S::CODEC_UNAVAILABLE, R::UNSUPPORTED_VARIANT);
        mutate("unsupported-indexed", [](auto& x){set(x.bytes, 24, 2, 2);}, S::CODEC_UNAVAILABLE, R::UNSUPPORTED_VARIANT);
        mutate("unsupported-compression", [](auto& x){set(x.bytes, x.compression_at, 4, 2);}, S::CODEC_UNAVAILABLE, R::UNSUPPORTED_VARIANT);
        f = Fixture{}; f.compression = 2; f.build(); f.bytes[f.payload_at] = 0x78; f.bytes[f.payload_at + 1] = 0x20;
        check("zlib-preset-dictionary", f, S::CODEC_UNAVAILABLE, R::UNSUPPORTED_VARIANT);

        mutate("nonzero-reserved", [](auto& x){x.bytes[6] = 1;}, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        mutate("zero-channel-count", [](auto& x){set(x.bytes, 12, 0, 2);}, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        mutate("too-few-RGB-channels", [](auto& x){set(x.bytes, 12, 2, 2);}, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        mutate("zero-width", [](auto& x){set(x.bytes, 18, 0, 4);}, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        mutate("PSD-dimension-outside-spec", [](auto& x){set(x.bytes, 18, 30001, 4);}, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        f = Fixture{}; f.version = 2; f.build(); set(f.bytes, 18, 300001, 4);
        check("PSB-dimension-outside-spec", f, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        mutate("resource-section-outside-input", [](auto& x){set(x.bytes, x.resource_size_at, 0xffffffffu, 4);}, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        f = Fixture{}; f.version = 2; f.build(); set(f.bytes, f.layer_size_at, 0xffffffffffffffffull, 8);
        check("PSB-layer-u64-overflow", f, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        f = Fixture{}; f.resources = resource(1057, Bytes{0,0,0,1,1}); f.build(); check("truncated-VersionInfo", f, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        auto info = version_info(true); info[4] = 2; f.resources = resource(1057, info); f.build();
        check("invalid-VersionInfo-boolean", f, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        f = Fixture{}; f.compression = 1; f.build(); set(f.bytes, f.payload_at, 0, 2);
        check("empty-RLE-row", f, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        f.build(); set(f.bytes, f.payload_at, 65535, 2); check("RLE-extent-outside-input", f, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        f = Fixture{}; f.compression = 2; f.build(); f.bytes[f.payload_at + 1] ^= 1;
        check("zlib-header-check-bits", f, S::DECODE_FAILED, R::MALFORMED_STRUCTURE);
        f.build(); f.bytes.back() ^= 1; check("ZIP-checksum-inconclusive", f, S::CODEC_UNAVAILABLE, R::UPSTREAM_REJECTION_UNCLASSIFIED);
        f = Fixture{}; f.compression = 1; f.build(); f.bytes[f.payload_at + f.height * f.channels * 2] = 127;
        check("RLE-entropy-inconclusive", f, S::CODEC_UNAVAILABLE, R::UPSTREAM_REJECTION_UNCLASSIFIED);

        f = Fixture{}; f.build(); options = {};
        options.limits.input_bytes = f.bytes.size() - 1; check("input-budget", f, S::CODEC_UNAVAILABLE, R::LIMIT_EXCEEDED, options);
        options = {}; options.limits.sample_bytes = f.samples.size() - 1; check("sample-budget", f, S::CODEC_UNAVAILABLE, R::LIMIT_EXCEEDED, options);
        options = {}; options.limits.raster_bytes = f.bgra.size() - 1; check("raster-budget", f, S::CODEC_UNAVAILABLE, R::LIMIT_EXCEEDED, options);
        options = {}; options.limits.rows = f.height * f.channels - 1; check("row-budget", f, S::CODEC_UNAVAILABLE, R::LIMIT_EXCEEDED, options);
        options = {}; options.limits.resources = 1; f.resources = resource(1005, Bytes(16, 0)); append(f.resources, resource(1041, Bytes{1})); f.build();
        check("resource-budget", f, S::CODEC_UNAVAILABLE, R::LIMIT_EXCEEDED, options);
        options = {}; options.limits.input_bytes += 1; check("cannot-expand-qualified-cap", f, S::CODEC_UNAVAILABLE, R::INVALID_REQUEST, options);
        options = {}; options.limits.sample_bytes = 0; check("zero-budget-invalid", f, S::CODEC_UNAVAILABLE, R::INVALID_REQUEST, options);
        mutate("huge-admitted-dimension-budget", [](auto& x){set(x.bytes, 18, 30000, 4);set(x.bytes, 14, 30000, 4);}, S::CODEC_UNAVAILABLE, R::LIMIT_EXCEEDED);

        std::uint64_t prefixes = 0; std::vector<std::size_t> prefix_sizes;
        for (unsigned version : {1u, 2u}) for (unsigned compression : {0u, 1u, 2u, 3u}) {
            f = Fixture{}; f.version = version; f.compression = compression; f.depth = 16; f.build();
            prefix_sizes.push_back(f.bytes.size());
            for (std::size_t n = 0; n < f.bytes.size(); ++n) {
                const auto result = psd::decode_merged(View(f.bytes).first(n));
                require(!result.complete() && !result.merged_decoded, "all truncated prefixes reject complete raster");
                require(result.planar_samples.empty() && result.bgra.empty(), "prefix never returns invented raster");
                ++prefixes;
            }
        }
        const auto deflate_contracts = prefix_contracts();
        std::cout << "{\"status\":\"PASS\",\"independent_pixels\":" << independent_pixels
            << ",\"truncated_prefixes\":" << prefixes << ",\"deflate_prefix_contracts\":" << deflate_contracts << ",\"prefix_fixture_sizes\":[";
        for (std::size_t i = 0; i < prefix_sizes.size(); ++i) { if (i) std::cout << ','; std::cout << prefix_sizes[i]; }
        std::cout << "],\"cases\":[";
        for (std::size_t i = 0; i < cases.size(); ++i) {
            if (i) std::cout << ',';
            const auto& c = cases[i];
            std::cout << "{\"name\":\"" << c.name << "\",\"result\":"; report(std::cout, c.result);
            std::cout << ",\"expected_samples\":"; hex(std::cout, c.expected_samples);
            std::cout << ",\"expected_bgra\":"; hex(std::cout, c.expected_bgra); std::cout << '}';
        }
        std::cout << "]}\n";
    } catch (const std::exception& e) { std::cerr << "FAIL: " << e.what() << '\n'; return 1; }
}
