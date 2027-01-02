// Bounded product use of qualified P5 validators, with the original fallback.
// GPL-2.0-or-later.
#include "ImageValidation.h"
#include "Admission.h"
#include "RecoveredMedia.h"
#include "CameraIndex.h"
#include "../native_media/IsoMedia.h"
#include "../native_media/Still.h"
#include "../native_codecs/Webp.h"
#include "ValidationEvidence.h"
#include "RepairRaster.h"
#include "../native_codecs/upstream/png.hpp"
#include "PsdDocument.h"
#include "../native_core/ReadOnlyInput.h"
#include "../native_codecs/tiff_pages/TiffPages.h"
#include "../native_codecs/psd/Psd.h"
#include <algorithm>
#include <array>
#include <exception>
#include <new>
#include <span>
#include <vector>

namespace jpegsnoop::app {
namespace {
// Resource admission is shared by simultaneous application owners as well as
// the workers of one Batch. It owns no document/config/log/codec object.
std::atomic_flag nativeBusy = ATOMIC_FLAG_INIT;
class NativeLease {
    admission::Permit reservation_;
    bool held_ = false;
    std::atomic<unsigned>& active_;
public:
    explicit NativeLease(std::atomic<unsigned>& active) noexcept : active_(active) {}
    bool Acquire(std::atomic<unsigned>& maximum) noexcept {
        if (nativeBusy.test_and_set(std::memory_order_acquire)) return false;
        if (!reservation_.Try(admission::Decoders(),admission::Primary)) {
            nativeBusy.clear(std::memory_order_release);
            return false;
        }
        held_ = true;
        const auto active = active_.fetch_add(1, std::memory_order_relaxed) + 1;
        auto previous = maximum.load(std::memory_order_relaxed);
        while (previous < active && !maximum.compare_exchange_weak(previous, active,
                std::memory_order_relaxed)) {}
        return true;
    }
    ~NativeLease() {
        if (held_) {
            active_.fetch_sub(1, std::memory_order_relaxed);
            nativeBusy.clear(std::memory_order_release);
        }
    }
};
// Both routes use these limits under a Primary reservation. A larger
// raster or unproved graph still needs exclusive admission.
codecs::tiff_pages::Options TiffProfile() noexcept {
    codecs::tiff_pages::Options options;
    options.limits.input_bytes = ImageValidation::InputLimit;
    options.limits.raster_bytes = ImageValidation::RasterLimit;
    options.limits.decoded_work_bytes = ImageValidation::RasterWorkLimit;
    options.limits.directories = ImageValidation::FrameLimit;
    options.limits.entries_per_directory = 512;
    options.limits.total_entries = 4096;
    options.limits.edges = 256;
    return options;
}

codecs::psd::Options PsdProfile() noexcept {
    codecs::psd::Options options;
    options.limits.input_bytes = ImageValidation::InputLimit;
    options.limits.sample_bytes = ImageValidation::RetainedAnimationLimit;
    options.limits.raster_bytes = ImageValidation::RasterLimit;
    options.limits.rows = 262144;
    options.limits.resources = 256;
    return options;
}

codecs::Options RasterProfile() noexcept {
    codecs::Options options;
    options.limits.input_bytes = ImageValidation::InputLimit;
    options.limits.frame_bytes = ImageValidation::RasterLimit;
    options.limits.retained_animation_bytes = ImageValidation::RetainedAnimationLimit;
    options.limits.composited_bytes = ImageValidation::RasterWorkLimit;
    options.limits.frames = ImageValidation::FrameLimit;
    return options;
}

void Diagnostic(codecs::Result& r, codecs::Reason reason, const char* text) noexcept {
    r.status = codecs::Status::CODEC_UNAVAILABLE;
    r.reason = reason;
    r.diagnostic.fill(0);
    for (std::size_t i = 0; text[i] && i + 1 < r.diagnostic.size(); ++i) r.diagnostic[i] = text[i];
}
bool Matches(ValidationFamily wanted, codecs::Format actual) noexcept {
    switch (wanted) {
    case ValidationFamily::png: return actual == codecs::Format::PNG || actual == codecs::Format::APNG;
    case ValidationFamily::webp: return actual == codecs::Format::WEBP;
    case ValidationFamily::bmp: return actual == codecs::Format::BMP;
    case ValidationFamily::gif: return actual == codecs::Format::GIF;
    default: return false;
    }
}
std::uint64_t RasterDigest(unsigned width, unsigned height, std::span<const std::uint8_t> pixels) noexcept {
    std::uint64_t value = 14695981039346656037ull;
    const auto byte = [&](std::uint8_t b) { value = (value ^ b) * 1099511628211ull; };
    for (auto dimension : {width, height})
        for (unsigned shift = 0; shift < 32; shift += 8) byte(static_cast<std::uint8_t>(dimension >> shift));
    for (auto b : pixels) byte(b);
    return value;
}
codecs::Result PsdEvidence(const PsdDocument& document) noexcept {
    const auto& psd=document.merged;
    codecs::Result result;
    result.status = psd.status; result.reason = psd.reason;
    result.inspection = psd.format == codecs::psd::Format::UNKNOWN ?
        codecs::Inspection::SIGNATURE_ONLY : codecs::Inspection::FRAMING;
    result.width = psd.width; result.height = psd.height;
    result.decode_attempted = psd.decode_attempted;
    auto& coverage = result.coverage;
    coverage.supplied_bytes = psd.supplied_bytes;
    coverage.container_bytes = psd.container_bytes;
    coverage.container_extent_known = psd.container_extent_known;
    coverage.unexamined_trailing_bytes = psd.trailing_bytes != 0;
    coverage.expected_frames = psd.format == codecs::psd::Format::UNKNOWN ? 0u : 1u;
    coverage.decoded_frames = coverage.composited_frames = psd.merged_decoded ? 1u : 0u;
    coverage.frame_count_known = psd.all_visual_content_covered;
    coverage.untraversed_image_graph = !document.documentCovered &&
        (psd.unvalidated_layer_data || psd.extra_channels_uninterpreted || psd.opaque_resources ||
         psd.thumbnail_resources || psd.color_data_bytes || !psd.real_merged_data || psd.merged_decoded);
    result.decoded_pixel_bytes = result.composited_pixel_bytes = psd.bgra.size();
    if (psd.merged_decoded)
        result.rectangle_digest = result.canvas_digest = RasterDigest(psd.width, psd.height, psd.bgra);
    return result;
}
// P5.2 bounds the visible raster. Padded TIFF tiles can be much larger than
// that raster, so narrow product admission using the already indexed IFDs.
// This is only a resource proof: rejection retains the original verifier and
// cannot declare a file malformed or replace the qualified TIFF parser.
codecs::Reason TiffStorageBudget(std::span<const std::uint8_t> bytes,
                                const codecs::tiff_pages::Result& indexed,
                                const std::uint64_t budget=ImageValidation::RasterWorkLimit) noexcept {
    const bool little = bytes[0] == 'I', big = little ? bytes[2] == 43 : bytes[3] == 43;
    const unsigned countWidth = big ? 8u : 2u, entryWidth = big ? 20u : 12u, fieldWidth = big ? 8u : 4u;
    const auto integer = [&](std::uint64_t at, unsigned count, std::uint64_t& out) {
        if (at > bytes.size() || count > bytes.size() - at) return false;
        out = 0;
        for (unsigned i = 0; i < count; ++i)
            out = (out << 8) | bytes[static_cast<std::size_t>(at + (little ? count - i - 1 : i))];
        return true;
    };
    std::uint64_t totalWork = 0, totalFaxWork = 0, totalEncoded = 0;
    std::uint64_t remainingBlocks = 1048576;
    for (const auto& page : indexed.pages) {
        std::uint64_t fields = 0, samples = 1, depth = 1, planar = 1, compression = 1;
        std::uint64_t tileWidth = 0, tileHeight = 0, tables = 0, blocks = 0;
        bool tiled = false;
        if (!integer(page.ifd_offset,countWidth,fields)) return codecs::Reason::UNSUPPORTED_VARIANT;
        for (std::uint64_t i = 0; i < fields; ++i) {
            const auto entry = page.ifd_offset + countWidth + i * entryWidth;
            std::uint64_t tag = 0, type = 0, count = 0, value = 0;
            if (!integer(entry,2,tag)) return codecs::Reason::UNSUPPORTED_VARIANT;
            if (tag >= 322 && tag <= 325) tiled = true;
            // A single on-disk segment can occur in many strips, tiles or
            // pages. Charge the encoded bytes on each traversal, including
            // shared JPEG tables, independently of the visible pixel budget.
            if (tag == 347) {
                if (!integer(entry+4,fieldWidth,tables)) return codecs::Reason::UNSUPPORTED_VARIANT;
                continue;
            }
            if (tag == 279 || tag == 325) {
                if (blocks || !integer(entry+2,2,type) || !integer(entry+4,fieldWidth,count) ||
                    !count || (type != 3 && type != 4 && !(big && type == 16)))
                    return codecs::Reason::UNSUPPORTED_VARIANT;
                if (count > remainingBlocks) return codecs::Reason::LIMIT_EXCEEDED;
                remainingBlocks -= count;
                const unsigned unit = type == 3 ? 2u : type == 4 ? 4u : 8u;
                auto pos = entry + 4 + fieldWidth;
                if (count * unit > fieldWidth && !integer(pos,fieldWidth,pos))
                    return codecs::Reason::UNSUPPORTED_VARIANT;
                if (pos > bytes.size() || count > (bytes.size()-pos)/unit)
                    return codecs::Reason::UNSUPPORTED_VARIANT;
                blocks = count;
                for (std::uint64_t b = 0; b < count; ++b) {
                    if (!integer(pos + b * unit,unit,value)) return codecs::Reason::UNSUPPORTED_VARIANT;
                    if (value > budget - totalEncoded) return codecs::Reason::LIMIT_EXCEEDED;
                    totalEncoded += value;
                }
                continue;
            }
            if (tag != 258 && tag != 259 && tag != 277 && tag != 284 && tag != 322 && tag != 323) continue;
            if (!integer(entry+2,2,type) || !integer(entry+4,fieldWidth,count) ||
                (type != 3 && type != 4 && !(big && type == 16)) || !count || count > 4)
                return codecs::Reason::UNSUPPORTED_VARIANT;
            const unsigned size = type == 3 ? 2u : type == 4 ? 4u : 8u;
            auto data = entry + 4 + fieldWidth;
            if (count * size > fieldWidth && !integer(data,fieldWidth,data))
                return codecs::Reason::UNSUPPORTED_VARIANT;
            if (tag == 258) {
                for (std::uint64_t n = 0; n < count; ++n) {
                    if (!integer(data+n*size,size,value) || !value || value > 16)
                        return codecs::Reason::UNSUPPORTED_VARIANT;
                    depth = (std::max)(depth,value);
                }
            } else {
                if (count != 1 || !integer(data,size,value)) return codecs::Reason::UNSUPPORTED_VARIANT;
                switch (tag) {
                case 259: compression = value; break;
                case 277: samples = value; break;
                case 284: planar = value; break;
                case 322: tileWidth = value; break;
                case 323: tileHeight = value; break;
                }
            }
        }
        if (!samples || samples > 4 || (planar != 1 && planar != 2) ||
            !page.source_width || !page.source_height || (tiled && (!tileWidth || !tileHeight)))
            return codecs::Reason::UNSUPPORTED_VARIANT;
        const auto width = tiled ? tileWidth : page.source_width;
        const auto height = tiled ? tileHeight : page.source_height;
        const auto planes = planar == 2 ? samples : 1;
        const auto bits = compression == 7 ? 32u : depth * (planar == 2 ? 1u : samples);
        if (compression == 7 && blocks) {
            if (tables > (budget - totalEncoded) / blocks) return codecs::Reason::LIMIT_EXCEEDED;
            totalEncoded += blocks * tables;
        }
        if (width > budget * 8 / bits) return codecs::Reason::LIMIT_EXCEEDED;
        const auto row = (width * bits + 7) / 8;
        const auto across = tiled ? (page.source_width - 1) / width + 1 : 1;
        const auto down = tiled ? (page.source_height - 1) / height + 1 : 1;
        std::uint64_t work = row;
        for (auto factor : {height,planes,across,down}) {
            if (!factor || work > budget / factor) return codecs::Reason::LIMIT_EXCEEDED;
            work *= factor;
        }
        if (work > budget - totalWork) return codecs::Reason::LIMIT_EXCEEDED;
        totalWork += work;
        // Fax scratch also processes expanded per-pixel runs, not only packed
        // output bytes. Bound that work independently before entering it.
        if (compression >= 2 && compression <= 4) {
            if (width > budget / height / across / down) return codecs::Reason::LIMIT_EXCEEDED;
            const auto faxWork = width * height * across * down;
            if (faxWork > budget - totalFaxWork) return codecs::Reason::LIMIT_EXCEEDED;
            totalFaxWork += faxWork;
        }
    }
    return codecs::Reason::NONE;
}
}

// Look only at marker boundaries. A SOF-like string in an APP payload
// cannot select the cheaper sequential profile. The prefix must also
// agree byte-for-byte with the immutable buffer used for the full decode.
struct JpegLookahead {
    std::array<std::uint8_t,4096> bytes;
    std::size_t offset=0, count=0;
};

static bool SequentialHeader(std::span<const std::uint8_t> header, core::RandomAccessReader& file,
                             std::uint64_t length,JpegLookahead& tail) noexcept {
    std::size_t p=2;
    while (p<header.size() && header[p++]==255) {
        while (p<header.size() && header[p]==255) ++p;
        if (header.size()-p<3) return false;
        const unsigned marker=header[p++];
        const std::size_t n=unsigned(header[p])*256+header[p+1];
        if (n<2) return false;
        // An EXIF/ICC block may hide SOF beyond the first 4 KiB.
        // Jump only to its declared end. One extra fixed-size read
        // bounds the I/O even on streams with many APP segments.
        if (n>header.size()-p) {
            if (tail.count || marker<0xe0 || marker>0xef || p+n>=length) return false;
            tail.offset=p+n;
            tail.count=static_cast<std::size_t>((std::min<std::uint64_t>)(length-tail.offset,tail.bytes.size()));
            auto extra=std::span(tail.bytes).first(tail.count);
            const auto read=file.ReadAt(tail.offset,extra);
            if (read.error!=core::IoError::none || read.bytes!=extra.size()) return false;
            header=extra;
            p=0;
            continue;
        }
        if (marker==0xc0 || marker==0xc1) return true;
        if (!(marker==0xc4 || marker==0xdb || marker==0xdd || marker==0xfe ||
              (marker>=0xe0 && marker<=0xef))) return false;
        p+=n;
    }
    return false;
}

struct JpegVerification {
    static codecs::Result Read(core::RandomAccessReader& input, const codecs::Options& options,
                               unsigned& scans, std::vector<std::uint8_t>* pixels,
                               admission::JpegMemo* memo) noexcept;
};

codecs::Result JpegVerification::Read(core::RandomAccessReader& input, const codecs::Options& options,
                                      unsigned& scans, std::vector<std::uint8_t>* pixels,
                                      admission::JpegMemo* memo) noexcept {
    codecs::Result r;
    r.coverage.supplied_bytes = input.Size();
    if (r.coverage.supplied_bytes > (std::min)(options.limits.input_bytes, codecs::Limits{}.input_bytes)) {
        Diagnostic(r, codecs::Reason::LIMIT_EXCEEDED, "JPEG file admission limit");
        return r;
    }
    try {
        // Read only a fixed stack prefix before the FIFO. Do not hold a
        // decoder on disk latency, or allocate the input before admission.
        const auto length=r.coverage.supplied_bytes;
        std::array<std::uint8_t,4096> header;
        const auto amount=length>=header.size() && options.limits.frame_bytes>=codecs::MiB ?
            header.size() : std::size_t{2};
        const auto prefix=std::span(header).first(amount);
        const auto first = input.ReadAt(0, prefix);
        if (first.error != core::IoError::none || first.bytes != prefix.size() ||
            prefix[0] != 255 || prefix[1] != 216) {
            Diagnostic(r, first.error == core::IoError::none ? codecs::Reason::UNKNOWN_FORMAT :
                       codecs::Reason::RESOURCE_UNAVAILABLE, "JPEG signature unavailable");
            return r;
        }
        JpegLookahead tail;
        const bool sequential=SequentialHeader(prefix,input,length,tail);
        const auto limit=options.limits.frame_bytes;
        const auto readAll=[&](std::vector<std::uint8_t>& bytes) {
            bytes.resize(static_cast<std::size_t>(length));
            const auto read=input.ReadAt(0,bytes);
            if (read.error!=core::IoError::none || read.bytes!=length || input.Size()!=length) {
                Diagnostic(r,codecs::Reason::RESOURCE_UNAVAILABLE,"Incomplete JPEG input");
                return false;
            }
            if (sequential && (!std::equal(prefix.begin(),prefix.end(),bytes.begin()) ||
                (tail.count && !std::equal(tail.bytes.data(),tail.bytes.data()+tail.count,bytes.data()+tail.offset)))) {
                Diagnostic(r,codecs::Reason::RESOURCE_UNAVAILABLE,"JPEG header changed during read");
                return false;
            }
            return true;
        };
        // A prefix match only selects a cheaper FIFO reservation for the
        // immutable input. A hit still requires comparing every byte.
        // Small frames stay on the single-reservation path.
        const bool reuse=!pixels && memo;
        if (reuse && (length>admission::SmallInput || limit>codecs::MiB) &&
            memo->Possible(prefix,length,limit)) {
            admission::Permit compare;
            if (!compare.Wait(admission::Decoders(),{8*codecs::MiB+length,length})) {
                Diagnostic(r,codecs::Reason::RESOURCE_UNAVAILABLE,"JPEG comparison reservation unavailable");
                return r;
            }
            std::vector<std::uint8_t> candidate;
            if (!readAll(candidate)) return r;
            if (memo->Match(candidate,limit,r,scans)) return r;
            if (admission::activeMetrics) ++admission::activeMetrics->jpegCompareMisses;
            // Mismatch or eviction. Drop the buffer and reservation before
            // waiting for the full profile. Recheck the header on reread.
        }
        admission::Permit jpeg;
        if (!jpeg.Wait(admission::Decoders(),admission::JpegCost(length,limit,sequential))) {
            Diagnostic(r, codecs::Reason::RESOURCE_UNAVAILABLE, "Native JPEG reservation unavailable");
            return r;
        }
        std::vector<std::uint8_t> bytes;
        if (!readAll(bytes)) return r;
        if (reuse && memo->Match(bytes,limit,r,scans)) return r;
        if (reuse && admission::activeMetrics) ++admission::activeMetrics->jpegDecodes;
        auto result = codecs::decode_jpeg(bytes, options);
        r = result.evidence;
        if (r.complete() && (!HasCompletePixelEvidence(r) || r.format != codecs::Format::JPEG ||
            !r.coverage.container_extent_known || r.coverage.expected_frames != 1 ||
            r.decoded_pixel_bytes != result.pixels.size() || !result.scans ||
            std::uint64_t(r.width)*r.height*4 != result.pixels.size())) {
            r = {};
            Diagnostic(r, codecs::Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "Inconsistent JPEG pixel proof");
        } else if (r.complete()) {
            scans = result.scans;
            if (pixels) pixels->swap(result.pixels);
            else if (memo) memo->Remember(std::move(bytes), options.limits.frame_bytes, r, scans);
        }
    } catch (...) {
        Diagnostic(r, codecs::Reason::RESOURCE_UNAVAILABLE, "JPEG input or allocation unavailable");
    }
    return r;
}

codecs::Jpeg ImageValidation::DecodeJpeg(core::RandomAccessReader& input,
                                         const codecs::Options& options) noexcept {
    codecs::Jpeg result;
    result.evidence = JpegVerification::Read(input, options, result.scans, &result.pixels, nullptr);
    return result;
}

modernjpeg::PixelProof ImageValidation::VerifyJpegCandidate(const std::wstring& path,
        const modernjpeg::IntegrityResult& expected) noexcept {
    using Proof = modernjpeg::PixelProof;
    if (!expected.structureComplete || !expected.hasEndMarker || !expected.bytes ||
        !expected.scans || !expected.width || !expected.height) return Proof::failed;
    try {
        core::ReadOnlyFileReader file;
        core::IoError error{};
        if (!file.Open({path, expected.bytes}, error)) return Proof::failed;
        codecs::Options options;
        options.limits.input_bytes = InputLimit;
        // Match the independently inspected geometry in both the admission
        // charge and the decoder. Never reserve a full 8 MiB for a thumbnail.
        const auto pixels = std::uint64_t(expected.width)*expected.height;
        options.limits.frame_bytes = pixels <= RasterLimit/4 ? pixels*4 : RasterLimit;
        options.limits.composited_bytes = RasterWorkLimit;
        const auto decoded = DecodeJpeg(file, options);
        const auto& r = decoded.evidence;
        if ((r.width && r.width!=expected.width) || (r.height && r.height!=expected.height))
            return Proof::failed;
        if (r.status == codecs::Status::CODEC_UNAVAILABLE) return Proof::unavailable;
        return r.complete() && r.width == expected.width && r.height == expected.height &&
            decoded.scans == expected.scans && r.coverage.container_bytes == expected.bytes
            ? Proof::complete : Proof::failed;
    } catch (...) {
        return Proof::unavailable;
    }
}

modernwebp::PixelProof ImageValidation::VerifyWebpCandidate(const std::wstring& path,
        const modernwebp::Inspection& expected) noexcept {
    using Proof = modernwebp::PixelProof;
    if (!expected.complete || !expected.containerOk || !expected.bytes || !expected.width ||
        !expected.height || expected.animated != (expected.frames != 0)) return Proof::failed;
    // Use the same admission lease and evidence checks as an original. The
    // repaired file is checked independently, with its corrected byte count.
    ImageValidation verifier;
    const auto r = verifier.Validate(path, ValidationFamily::webp, expected.width, expected.height,
        WebpExpectation{expected.animated, expected.frames}).evidence;
    if (r.status == codecs::Status::CODEC_UNAVAILABLE) {
        if (r.reason == codecs::Reason::UNSUPPORTED_VARIANT && r.coverage.decoded_frames)
            return Proof::failed;
        return Proof::unavailable;
    }
    return r.complete() && r.coverage.container_bytes == expected.bytes ? Proof::complete : Proof::failed;
}

moderntiff::PixelProof ImageValidation::VerifyTiffCandidate(const std::wstring& path,
        const moderntiff::Inspection& expected) noexcept {
    using Proof = moderntiff::PixelProof;
    if (expected.dng) return Proof::unavailable;
    if (!expected.complete || !expected.tiffHeader || !expected.hasImageData || !expected.bytes ||
        !expected.width || !expected.height || !expected.ifds || expected.invalidNextIfd ||
        expected.otherDamage) return Proof::failed;
    ImageValidation verifier;
    const auto r = verifier.Validate(path, ValidationFamily::tiff, expected.width, expected.height).evidence;
    if (r.status == codecs::Status::DECODE_FAILED) return Proof::failed;
    if (!r.complete()) return Proof::unavailable;
    // Recovery may have counted non-visual metadata IFDs too.
    return r.coverage.supplied_bytes == expected.bytes &&
           r.coverage.decoded_frames <= expected.ifds ? Proof::complete : Proof::failed;
}

NativeValidation ImageValidation::Finish(const std::wstring& path, NativeValidation value) noexcept {
    switch (value.evidence.status) {
    case codecs::Status::FULL_DECODE: complete_.fetch_add(1, std::memory_order_relaxed); break;
    case codecs::Status::STRUCTURE_ONLY: partial_.fetch_add(1, std::memory_order_relaxed); break;
    case codecs::Status::CODEC_UNAVAILABLE: unavailable_.fetch_add(1, std::memory_order_relaxed); break;
    case codecs::Status::DECODE_FAILED: failed_.fetch_add(1, std::memory_order_relaxed); break;
    }
    if (observer_.nativeResult) observer_.nativeResult(observer_.context, path, value);
    return value;
}

// Only matching, single-image proofs from the same bounded decoding
// profile are interchangeable. Unsupported families, animated timelines,
// repairs and large-profile retries always take their own verification path.
struct RasterVerification {
    using R = ValidationRoute;
    using Buffer = std::vector<std::uint8_t>;
    using Memo = admission::RasterMemo;

    static bool Extra(R route) noexcept {
        return route==R::bmp || route==R::gif || route==R::psd || route==R::psb;
    }
    static bool Match(Memo* memo,const Buffer& bytes,R& route,unsigned width,unsigned height,
                      codecs::Result& result) noexcept {
        if (!memo || memo->width_!=width || memo->height_!=height) return false;
        // The generic extra-image API derives the family from the bytes.
        if (memo->route_!=route && !(route==R::excluded && Extra(memo->route_))) return false;
        if (!memo->Equal(bytes)) return false;
        result=memo->proof_;
        route=memo->route_;
        return true;
    }
    static void Remember(Memo* memo,Buffer&& bytes,R route,unsigned width,unsigned height,
                         const codecs::Result& result) noexcept {
        if (!memo || !(Extra(route) || route==R::webp || route==R::tiff ||
            (route==R::png && result.format==codecs::Format::PNG))) return;
        if (!HasCompletePixelEvidence(result) || result.coverage.expected_frames!=1 ||
            result.coverage.poster_present || result.coverage.supplied_bytes!=bytes.size()) return;
        if (memo->Save(std::move(bytes))) {
            memo->proof_=result;
            memo->route_=route;
            memo->width_=width;
            memo->height_=height;
        }
    }
};

NativeValidation ImageValidation::Validate(const std::wstring& path, ValidationFamily family,
                                          unsigned expectedWidth, unsigned expectedHeight,
                                          std::optional<WebpExpectation> expectedWebp,
                                          admission::RasterMemo* repeated) noexcept {
    requests_.fetch_add(1, std::memory_order_relaxed);
    NativeValidation value; value.family = family;
    auto& result = value.evidence;
    NativeLease lease(active_);
    try {
        if (family == ValidationFamily::excluded) {
            Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT, "Family retains its original product verifier");
            return Finish(path, value);
        }
        if (!lease.Acquire(maximumActive_)) {
            Diagnostic(result, codecs::Reason::RESOURCE_UNAVAILABLE, "Native admission busy; original fallback remains available");
            return Finish(path, value);
        }
        value.admitted = true;
        admitted_.fetch_add(1, std::memory_order_relaxed);
        core::ReadOnlyInput input;
        core::IoError error = core::IoError::none;
        if (!input.Open({path, {}}, error)) {
            Diagnostic(result, codecs::Reason::RESOURCE_UNAVAILABLE, "Read-only native validation input unavailable");
            return Finish(path, value);
        }
        result.coverage.supplied_bytes = input.Size();
        if (!input.Size() || input.Size() > InputLimit) {
            Diagnostic(result, codecs::Reason::LIMIT_EXCEEDED, "Outside product native input admission limit");
            return Finish(path, value);
        }
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(input.Size()));
        if (!input.Read({0, input.Size()}, std::as_writable_bytes(std::span(bytes)), error)) {
            Diagnostic(result, codecs::Reason::RESOURCE_UNAVAILABLE, "Read-only native validation input changed or could not be read");
            return Finish(path, value);
        }
        inputBytesRead_.fetch_add(bytes.size(), std::memory_order_relaxed);
        auto route = DefaultRoute(family);
        if (expectedWebp ? (route!=ValidationRoute::webp || expectedWebp->animated || expectedWebp->frames)
                         : route==ValidationRoute::webp) repeated=nullptr;
        if (RasterVerification::Match(repeated,bytes,route,expectedWidth,expectedHeight,result))
            return Finish(path,value);
        if (family == ValidationFamily::tiff) {
            auto options = TiffProfile();
            options.decode_pixels = false;
            const auto indexed = codecs::tiff_pages::validate_all(bytes,options);
            result = indexed.summary;
            if (indexed.directory_graph_complete) {
                // Carving reports the first IFD's stored dimensions. The
                // raster result has already applied orientation, including
                // the width/height exchange for orientations 5 through 8.
                if (indexed.pages.empty() ||
                    (expectedWidth && expectedWidth != indexed.pages.front().source_width) ||
                    (expectedHeight && expectedHeight != indexed.pages.front().source_height)) {
                    Diagnostic(result,codecs::Reason::UNSUPPORTED_VARIANT,
                               "TIFF source dimensions differ from the recovered first IFD");
                    return Finish(path,value);
                }
                const auto admission = TiffStorageBudget(bytes,indexed);
                if (admission == codecs::Reason::NONE) {
                    options.decode_pixels = true;
                    result = codecs::tiff_pages::validate_all(bytes,options).summary;
                } else Diagnostic(result,admission,"TIFF padded storage exceeds the qualified product work profile");
            }
        } else if (family == ValidationFamily::psd || family == ValidationFamily::psb) {
            auto options = PsdProfile();
            const auto decoded = DecodePsdDocument(bytes, options);
            result = PsdEvidence(decoded);
            if ((family == ValidationFamily::psd && decoded.merged.format != codecs::psd::Format::PSD) ||
                (family == ValidationFamily::psb && decoded.merged.format != codecs::psd::Format::PSB))
                Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT, "PSD/PSB identity differs from the recovered family");
        } else {
            auto options = RasterProfile();
            if (expectedWebp) {
                const auto decoded = codecs::decode_webp(bytes, options);
                result = decoded.evidence;
                if (result.complete() && (decoded.info.animated != expectedWebp->animated ||
                    (decoded.info.animated ? decoded.info.frames.size() : 0u) != expectedWebp->frames))
                    Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT,
                               "Native WebP timeline differs from the recovered container");
            } else {
                result = codecs::validate(bytes, options);
            }
            if (!Matches(family, result.format))
                Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT, "Native image identity differs from the recovered family");
        }
        if (family != ValidationFamily::tiff && result.complete() &&
                                ((expectedWidth && result.width != expectedWidth) ||
                                 (expectedHeight && result.height != expectedHeight)))
            Diagnostic(result, codecs::Reason::UNSUPPORTED_VARIANT, "Native dimensions differ from the recovered container");
        RasterVerification::Remember(repeated,std::move(bytes),route,expectedWidth,expectedHeight,result);
    } catch (const std::bad_alloc&) {
        Diagnostic(result, codecs::Reason::RESOURCE_UNAVAILABLE, "Native validation allocation unavailable");
    } catch (const std::exception&) {
        Diagnostic(result, codecs::Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "Native validation boundary could not complete");
    } catch (...) {
        Diagnostic(result, codecs::Reason::UPSTREAM_REJECTION_UNCLASSIFIED, "Unclassified native validation failure");
    }
    // Reject contradictory complete claims without discarding partial evidence,
    // changing the original verifier, or declaring a recovery input malformed.
    if (result.complete() && !HasCompletePixelEvidence(result))
        Diagnostic(result, codecs::Reason::UPSTREAM_REJECTION_UNCLASSIFIED,
                   "Native complete pixel evidence is inconsistent");
    return Finish(path, value);
}

namespace {
using R=ValidationRoute;
using Bytes=std::span<const std::uint8_t>;

bool tagAt(Bytes bytes,std::size_t offset,std::string_view name) noexcept {
    return offset<=bytes.size() && name.size()<=bytes.size()-offset &&
           std::equal(name.begin(),name.end(),bytes.begin()+offset);
}

// Older recoveries include a simple VP8/VP8L still followed by metadata
// without VP8X. Check every chunk, length, pad and duplicate. Decode only
// the one image, using a private RIFF envelope. Never rewrite the export.
bool LegacyStill(std::vector<std::uint8_t>& data) noexcept {
    auto le=[&](std::size_t pos) {
        return data[pos] | unsigned(data[pos+1])<<8 | unsigned(data[pos+2])<<16 | unsigned(data[pos+3])<<24;
    };
    if (data.size()<30 || !tagAt(data,0,"RIFF") || le(4)!=data.size()-8 || !tagAt(data,8,"WEBP") ||
        (!tagAt(data,12,"VP8 ") && !tagAt(data,12,"VP8L"))) return false;
    bool exif=false,xmp=false;
    std::size_t end=0;
    for (std::size_t pos=12;pos<data.size();) {
        if (data.size()-pos<8) return false;
        const auto n=le(pos+4);
        if (!n || n>data.size()-pos-8) return false;
        if (pos!=12) {
            if (!exif && tagAt(data,pos,"EXIF")) exif=true;
            else if (!xmp && tagAt(data,pos,"XMP ")) xmp=true;
            else return false;
        }
        pos+=8+n;
        if (n%2 && (pos==data.size() || data[pos++]!=0)) return false;
        if (!end) end=pos;
    }
    if (!exif && !xmp) return false;
    data.resize(end);
    for (unsigned i=0;i<4;++i) data[4+i]=static_cast<std::uint8_t>((end-8)>>(8*i));
    return true;
}

bool HasBoundedProfile(R route) noexcept {
    switch (route) {
    case R::png: case R::apng: case R::webp: case R::tiff:
    case R::excluded: case R::bmp: case R::gif: case R::psd: case R::psb: return true;
    default: return false;
    }
}

// Only a static PNG with a newly appended IEND can contain a final
// opaque chunk from the surrounding file. Check the complete PNG prefix
// separately, leaving the on-disk candidate and its failure untouched.
bool BeforeOpaqueTail(std::vector<std::uint8_t>& data, const MediaRequest& request) {
    if (request.pngReview!=MediaRequest::PngReview::appendedEnd ||
        data.size()<45 || !tagAt(data,data.size()-8,"IEND")) return false;
    const auto end=data.size()-12;
    bool afterData=false;
    for (std::size_t p=8;p+12<=end;) {
        const auto n=recovery::wide(data,p);
        if (n>end-p-12) return false;
        const auto next=p+12+n;
        if (next==end && afterData && (!(data[p+4]&32) || (data[p+6]&32)) &&
            !tagAt(data,p+4,"IDAT") && !tagAt(data,p+4,"PLTE") &&
            !tagAt(data,p+4,"IHDR") && !tagAt(data,p+4,"IEND")) {
            data.erase(data.begin()+p,data.begin()+end);
            codecs::Options options;
            options.decode_pixels=false;
            const auto check=codecs::validate(data,options);
            return check.status==codecs::Status::STRUCTURE_ONLY &&
                check.reason==codecs::Reason::STRUCTURE_REQUESTED &&
                check.format==codecs::Format::PNG && check.width==request.width &&
                check.height==request.height && check.coverage.container_bytes==data.size();
        }
        afterData=tagAt(data,p+4,"IDAT");
        p=next;
    }
    return false;
}

// Only use the small charge with the corresponding enforced frame limit.
// One MiB of compressed input, one MiB per BGRA frame, <= 8 MiB of
// retained animation and <= 16 MiB compositing. The 96 MiB allowance also
// covers expanded scanlines (16-bit RGBA), palettes and temporary copies.
bool SmallPng(const MediaRequest& request, std::uint64_t size) noexcept {
    return request.route==R::png && size<=codecs::MiB && request.width && request.height &&
        std::uint64_t(request.width)*request.height<=codecs::MiB/4;
}

// Common static photographs above the 8 MiB primary frame cap need
// neither a failed first decode nor an exclusive 768 MiB reservation.
// The decoder still enforces this limit; APNG keeps the old work bounds.
bool MediumPng(const MediaRequest& request, std::uint64_t size) noexcept {
    const auto pixels=std::uint64_t(request.width)*request.height;
    return request.route==R::png && !request.animated && !request.frames &&
        size<=ImageValidation::InputLimit && pixels>ImageValidation::RasterLimit/4 &&
        pixels<=8*codecs::MiB;
}

void CheckRaster(MediaProof& proof,const MediaRequest& request,
                 std::vector<std::uint8_t>& bytes,bool bounded) {
    using namespace codecs;
    auto& result=proof.evidence;
    auto& route=proof.route;
    const auto mismatch=[&]() {
        Diagnostic(result,Reason::UNSUPPORTED_VARIANT,"Recovered image identity or geometry changed");
    };
    auto options=bounded ? RasterProfile() : Options{};
    if (bounded && SmallPng(request,bytes.size())) options.limits.frame_bytes=MiB;
    if (bounded && MediumPng(request,bytes.size())) {
        options.limits.frame_bytes=32*MiB;
        options.limits.composited_bytes=32*MiB;
    }
    switch (route) {
    case R::jpeg: {
        // Abbreviated MJPEG may omit the Annex K tables. Only a complete
        // SOF0 inspection with zero DHTs supplies the first SOS position.
        const auto sos=request.sos;
        const auto tables=request.defaultTables;
        const auto length=bytes.size();
        if (sos<2 || sos>=length || bytes[sos]!=255 || tables.size()!=420 ||
            tables.size()>Limits{}.input_bytes-length) return mismatch();
        auto at=static_cast<std::size_t>(sos);
        while (at<length && bytes[at]==255) ++at;
        if (at==length || bytes[at]!=218) return mismatch();
        bytes.insert(bytes.begin()+static_cast<std::ptrdiff_t>(sos),tables.begin(),tables.end());
        const auto decoded=decode_jpeg(bytes);
        result=decoded.evidence;
        auto& c=result.coverage;
        c.supplied_bytes=length;
        if (result.complete()) {
            if (decoded.scans!=request.scans || !c.container_extent_known || c.container_bytes!=bytes.size() ||
                result.format!=Format::JPEG || c.expected_frames!=1 ||
                result.decoded_pixel_bytes!=decoded.pixels.size() ||
                std::uint64_t(result.width)*result.height*4!=decoded.pixels.size()) return mismatch();
            c.container_bytes=length;
        }
        break;
    }
    case R::tiff: {
        auto index=bounded ? TiffProfile() : tiff_pages::Options{};
        index.decode_pixels=false;
        const auto graph=tiff_pages::validate_all(bytes,index);
        result=graph.summary;
        if (!graph.directory_graph_complete) return;
        if (graph.pages.empty() ||
            (request.width && request.width!=graph.pages.front().source_width) ||
            (request.height && request.height!=graph.pages.front().source_height)) return mismatch();
        const auto limit=TiffStorageBudget(bytes,graph,index.limits.decoded_work_bytes);
        if (limit!=Reason::NONE) return Diagnostic(result,limit,"TIFF padded or repeated storage limit");
        index.decode_pixels=true;
        result=tiff_pages::validate_all(bytes,index).summary;
        return;
    }
    case R::webp: {
        auto decoded=decode_webp(bytes,options);
        if (!bounded && decoded.evidence.status==Status::CODEC_UNAVAILABLE &&
            decoded.evidence.reason==Reason::UNSUPPORTED_VARIANT && !request.animated && !request.frames) {
            const auto length=bytes.size();
            if (LegacyStill(bytes)) {
                decoded=decode_webp(bytes);
                auto& c=decoded.evidence.coverage;
                c.supplied_bytes=length;
                if (c.container_extent_known && c.container_bytes==bytes.size()) c.container_bytes=length;
            }
        }
        result=decoded.evidence;
        if (result.complete() && (decoded.info.animated!=request.animated ||
            (request.animated ? decoded.info.frames.size() : 0u)!=request.frames)) return mismatch();
        break;
    }
    case R::png: case R::apng: {
        result=validate(bytes,options);
        if (result.format==Format::APNG) route=R::apng;
        else if (result.format!=Format::PNG || route==R::apng) return mismatch();
        break;
    }
    case R::heic: case R::heif: case R::avif: {
        result=media::DecodeIso(bytes).evidence;
        if (request.detectIso && result.format==Format::AVIF) route=R::avif;
        if (result.complete() && result.format!=(route==R::avif ? Format::AVIF : Format::HEIF))
            return mismatch();
        break;
    }
    case R::excluded: case R::bmp: case R::gif: case R::psd: case R::psb:
    case R::jp2: case R::j2k: case R::jxl: {
        if (tagAt(bytes,0,"BM") || tagAt(bytes,0,"GIF")) {
            result=validate(bytes,options);
            if (result.format==Format::GIF) route=R::gif;
            else if (result.format==Format::BMP) route=R::bmp;
            else return mismatch();
        } else if (tagAt(bytes,0,"8BPS")) {
            const auto document=DecodePsdDocument(bytes,bounded ? PsdProfile() : psd::Options{});
            result=PsdEvidence(document);
            if (document.merged.format==psd::Format::PSD) route=R::psd;
            else if (document.merged.format==psd::Format::PSB) route=R::psb;
            else return mismatch();
        } else {
            if (bounded) return mismatch();
            const auto still=media::DecodeStill(bytes);
            result=still.evidence;
            switch (still.kind) {
            case media::Kind::jp2: route=R::jp2;break;
            case media::Kind::j2k: route=R::j2k;break;
            case media::Kind::jxl: route=R::jxl;break;
            default: return mismatch();
            }
        }
        if (request.route!=R::excluded && request.route!=route) return mismatch();
        break;
    }
    default: return mismatch();
    }
    if (result.complete() && ((request.width && result.width!=request.width) ||
                              (request.height && result.height!=request.height))) mismatch();
}
}

JpegDamage InspectJpegDamage(const std::wstring& path, std::uint64_t size,
                             unsigned width, unsigned height, bool checkRows) noexcept {
    try {
        admission::Permit lease;
        const auto pixels=std::uint64_t(width)*height;
        if (!width || !height || pixels>recovery::pixelLimit || !size || size>recovery::fileLimit)
            return {};
        // The marker/entropy diagnostic has no frame allocation. If the
        // prefix is re-decoded, charge a full JPEG of the original geometry.
        // Only recovery::Baseline::scan can re-decode a cropped prefix.
        const auto cost=checkRows ? admission::JpegCost(size,pixels*4,true) :
            admission::Charge{8*codecs::MiB+2*size,size+pixels*4};
        if (!lease.Wait(admission::Decoders(),cost)) return {};
        recovery::Buffer bytes;
        if (recovery::read(path,size,bytes)) return recovery::jpeg(bytes,width,height,checkRows);
    } catch (...) {}
    return {};
}

bool CheckPngDamage(const std::wstring& path, std::uint64_t size, unsigned width, unsigned height,
                    unsigned frames, std::uint64_t crcOffset, std::uint32_t previousCrc) noexcept {
    try {
        admission::Permit lease;
        if (!width || !height || std::uint64_t(width)*height>recovery::pixelLimit ||
            !lease.Wait(admission::Decoders(),admission::DecodeLimit)) return false;
        recovery::Buffer bytes;
        return recovery::read(path,size,bytes) && crcOffset<size &&
            recovery::png(bytes,width,height,frames,static_cast<std::size_t>(crcOffset),previousCrc);
    } catch (...) { return false; }
}

MediaProof VerifyMedia(const std::wstring& path,MediaRequest request) noexcept {
    using namespace codecs;
    MediaProof proof;
    proof.route=request.route;
    auto& result=proof.evidence;
    try {
        core::ReadOnlyFileReader file;
        core::IoError error{};
        if (!file.Open({path,{}},error)) {
            Diagnostic(result,Reason::RESOURCE_UNAVAILABLE,"Cannot open read-only recovered image");
            return proof;
        }
        const auto length=file.Size();
        result.coverage.supplied_bytes=length;
        if (!length || (request.bytes && request.bytes!=length)) {
            Diagnostic(result,Reason::INVALID_REQUEST,"Recovered file length changed");
            return proof;
        }
        if (request.route==R::camera_raw || request.route==R::dng) {
            const auto index=IndexCamera(file);
            result.status=index.status;
            result.reason=index.reason;
            result.inspection=Inspection::DIRECTORY_INDEX;
            result.coverage.untraversed_image_graph=true;
            if (index.Indexed()) {
                if ((request.route==R::dng)!=(index.family=="DNG"))
                    Diagnostic(result,Reason::UNSUPPORTED_VARIANT,"Camera identity mismatch");
                else proof.previews=DecodeCameraPreview(file,index).decoded;
            }
            return proof;
        }
        if (request.route==R::jpeg && request.defaultTables.empty()) {
            // Use dimensions from the independent marker walk to size
            // the reservation. Enforce the same cap inside the decoder.
            Options options;
            if (request.width && request.height &&
                request.width<=options.limits.frame_bytes/4/request.height)
                options.limits.frame_bytes=std::uint64_t(request.width)*request.height*4;
            unsigned scans=0;
            result=JpegVerification::Read(file,options,scans,nullptr,request.sameInput);
            if (result.complete() && ((request.width && result.width!=request.width) ||
                (request.height && result.height!=request.height) ||
                (request.scans && scans!=request.scans)))
                Diagnostic(result,Reason::INVALID_REQUEST,"JPEG marker and pixel evidence disagree");
        } else {
            if (length>Limits{}.input_bytes) {
                Diagnostic(result,Reason::LIMIT_EXCEEDED,"Recovery input limit");
                return proof;
            }
            // A busy first-pass validator must not serialize every recovered
            // image behind a whole-pool request. Use its exact small profile
            // in the full verifier as well. Never keep a reservation or a
            // buffer while waiting for the larger profile.
            const bool initialProfile=length<=ImageValidation::InputLimit && HasBoundedProfile(request.route);
            bool bounded=initialProfile;
            for (;;) {
                admission::Permit lease;
                auto cost=bounded ? admission::Primary : admission::DecodeLimit;
                // The full verifier knows the input length before admission.
                // Small PNGs use the tighter profile enforced by CheckRaster.
                // Keep the full work charge and retry budget failures unbounded
                // by this first-pass profile, under the exclusive permit.
                if (bounded && SmallPng(request,length)) cost.bytes=96*MiB;
                else if (bounded && MediumPng(request,length)) cost={320*MiB,128*MiB};
                else if (bounded) cost.bytes-=ImageValidation::InputLimit-length;
                if (!lease.Wait(admission::Decoders(),cost)) {
                    Diagnostic(result,Reason::RESOURCE_UNAVAILABLE,"Recovered image admission busy");
                    return proof;
                }
                std::vector<std::uint8_t> bytes(static_cast<std::size_t>(length));
                const auto read=file.ReadAt(0,bytes);
                if (read.bytes!=length || read.error!=core::IoError::none || file.Size()!=length) {
                    Diagnostic(result,Reason::RESOURCE_UNAVAILABLE,"Incomplete read of recovered image");
                    return proof;
                }
                // Only count actual successful re-reads for a larger profile.
                // A direct full read or a new repair candidate is not a retry.
                if (initialProfile && !bounded && admission::activeMetrics) {
                    ++admission::activeMetrics->profileReads;
                    admission::activeMetrics->profileBytes+=read.bytes;
                }
                auto* repeated=bounded && !MediumPng(request,length) && !request.animated && !request.frames &&
                    !request.scans && !request.detectIso && !request.sos && request.defaultTables.empty()
                    ? request.repeated : nullptr;
                if (RasterVerification::Match(repeated,bytes,proof.route,request.width,request.height,result)) break;
                CheckRaster(proof,request,bytes,bounded);
                RasterVerification::Remember(repeated,std::move(bytes),proof.route,
                                             request.width,request.height,result);
                // Both PNG profiles use the same parser, DEFLATE stream
                // and pixel checks. A larger reservation can only resolve a
                // budget/facility failure. Keep other compatibility paths.
                const bool png=request.route==R::png || request.route==R::apng;
                // Corrupt BMP/GIF syntax and invalid WebP feature flags
                // cannot be repaired by allocating another profile.
                const bool definitive=(png && result.reason!=Reason::LIMIT_EXCEEDED &&
                    result.reason!=Reason::RESOURCE_UNAVAILABLE) ||
                    ((request.route==R::gif || request.route==R::bmp || request.route==R::webp ||
                      (request.route==R::excluded && (proof.route==R::gif || proof.route==R::bmp))) &&
                     result.reason==Reason::MALFORMED_STRUCTURE && result.status==Status::DECODE_FAILED);
                if (!bounded || result.complete() || definitive) {
                    // Keep the closed candidate and the same permit. No
                    // status, digest or frame count is upgraded by review.
                    if (request.pngReview!=MediaRequest::PngReview::none &&
                        request.route==R::png && result.format==Format::PNG && !result.complete() &&
                        request.width && request.height && request.width==result.width &&
                        request.height==result.height && length<=recovery::fileLimit &&
                        std::uint64_t(request.width)*request.height<=recovery::pixelLimit &&
                        (result.decode_attempted || (!bounded && result.reason==Reason::LIMIT_EXCEEDED) ||
                         BeforeOpaqueTail(bytes,request))) {
                        try {
                            proof.pngPrefixSamples=cpv::damaged_png_samples(bytes,
                                request.pngReview==MediaRequest::PngReview::appendedEnd);
                        } catch (...) {
                            proof.pngPrefixSamples=0;
                        }
                    }
                    break;
                }
                proof=MediaProof{};
                proof.route=request.route;
                result.coverage.supplied_bytes=length;
                bounded=false;
            }
        }
        if (result.complete() && (!HasCompletePixelEvidence(result) || result.coverage.supplied_bytes!=length))
            Diagnostic(result,Reason::UPSTREAM_REJECTION_UNCLASSIFIED,"Inconsistent recovery coverage");
    } catch (...) {
        Diagnostic(result,Reason::RESOURCE_UNAVAILABLE,"Recovered image verification unavailable");
    }
    return proof;
}

ValidationStatistics ImageValidation::Statistics() const noexcept {
    return {requests_.load(std::memory_order_relaxed), admitted_.load(std::memory_order_relaxed),
        complete_.load(std::memory_order_relaxed), partial_.load(std::memory_order_relaxed),
        unavailable_.load(std::memory_order_relaxed), failed_.load(std::memory_order_relaxed),
        fallbacks_.load(std::memory_order_relaxed), inputBytesRead_.load(std::memory_order_relaxed),
        maximumActive_.load(std::memory_order_relaxed)};
}
}
