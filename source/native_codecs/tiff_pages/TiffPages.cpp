// JPEGSnoop native TIFF page graph qualification, P5.2. GPL-2.0-or-later.
#include "TiffPages.h"
#include "SelectedTiff.h"

#include <algorithm>
#include <limits>
#include <map>
#include <new>
#include <stdexcept>
#include <utility>

namespace jpegsnoop::codecs::tiff_pages {
namespace {

using Bytes = std::span<const std::uint8_t>;
struct Failure { Status status; Reason reason; const char* text; };
[[noreturn]] void malformed(const char* text) {
    throw Failure{Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE, text};
}
[[noreturn]] void excluded(Reason reason, const char* text) {
    throw Failure{Status::CODEC_UNAVAILABLE, reason, text};
}
void diagnostic(codecs::Result& result, const char* text) noexcept {
    result.diagnostic.fill(0);
    for (std::size_t i = 0; text[i] && i + 1 < result.diagnostic.size(); ++i)
        result.diagnostic[i] = text[i];
}
void fail(codecs::Result& result, Status status, Reason reason,
          const char* text) noexcept {
    result.status = status;
    result.reason = reason;
    diagnostic(result, text);
}

struct Reader {
    Bytes bytes;
    bool little = true;
    bool big = false;
    std::uint64_t header = 8, count_bytes = 2, entry_bytes = 12, field_bytes = 4;

    void range(std::uint64_t start, std::uint64_t count) const {
        if (start > bytes.size() || count > bytes.size() - start)
            malformed("TIFF referenced range exceeds supplied bytes");
    }
    std::uint64_t integer(std::uint64_t start, unsigned count) const {
        range(start, count);
        std::uint64_t value = 0;
        for (unsigned i = 0; i < count; ++i) {
            const auto at = static_cast<std::size_t>(start + (little ? count - i - 1 : i));
            value = (value << 8) | bytes[at];
        }
        return value;
    }
    void ifd_range(std::uint64_t offset) const {
        // Preserve the imported decoder's compatible word-alignment policy;
        // strict BigTIFF eight-byte conformance is not claimed by this API.
        if (offset < header || (offset & 1u)) malformed("invalid TIFF IFD offset");
        range(offset, count_bytes);
    }
};

unsigned type_bytes(unsigned type, bool big) noexcept {
    switch (type) {
    case 1: case 2: case 6: case 7: return 1;
    case 3: case 8: return 2;
    case 4: case 9: case 11: case 13: return 4;
    case 5: case 10: case 12: return 8;
    case 16: case 17: case 18: return big ? 8 : 0;
    default: return 0;
    }
}
struct Entry {
    unsigned type = 0;
    std::uint64_t count = 0, data = 0;
};
struct Node {
    std::uint64_t offset = 0, next = 0;
    std::vector<std::uint64_t> edges;
    std::uint8_t color = 1; // DFS gray; black means all outgoing edges examined.
};

bool scalar(const Reader& r, const Entry& e, std::uint64_t& value) {
    if (e.count != 1 || (e.type != 3 && e.type != 4 && !(r.big && e.type == 16)))
        return false;
    value = r.integer(e.data, type_bytes(e.type, r.big));
    return true;
}
bool admitted_compression(std::uint64_t value) noexcept {
    switch (value) {
    case 1: case 2: case 3: case 4: case 5: case 7: case 8: case 32773: case 32946:
        return true;
    default: return false;
    }
}
bool metadata_ifd_tag(unsigned tag) noexcept {
    return tag == 34665 || tag == 34853 || tag == 40965;
}

Node read_node(const Reader& r, std::uint64_t offset, Result& result,
               const Limits& limits, std::uint64_t& work) {
    r.ifd_range(offset);
    const auto count = r.integer(offset, static_cast<unsigned>(r.count_bytes));
    if (!count) malformed("TIFF IFD has no entries");
    if (count > limits.entries_per_directory ||
        count > limits.total_entries - result.entries_examined)
        excluded(Reason::LIMIT_EXCEEDED, "TIFF directory entry budget exceeded");
    const auto first = offset + r.count_bytes;
    r.range(first, count * r.entry_bytes + r.field_bytes);
    result.entries_examined += static_cast<std::uint32_t>(count);
    std::map<unsigned, Entry> entries;
    for (std::uint64_t i = 0; i < count; ++i) {
        const auto at = first + i * r.entry_bytes;
        const auto tag = static_cast<unsigned>(r.integer(at, 2));
        Entry e;
        e.type = static_cast<unsigned>(r.integer(at + 2, 2));
        e.count = r.integer(at + 4, r.big ? 8u : 4u);
        const auto field = at + (r.big ? 12u : 8u);
        e.data = field;
        const auto unit = type_bytes(e.type, r.big);
        if (unit) {
            if (e.count > (std::numeric_limits<std::uint64_t>::max)() / unit)
                malformed("TIFF field byte count overflow");
            const auto length = e.count * unit;
            if (length > r.field_bytes)
                e.data = r.integer(field, static_cast<unsigned>(r.field_bytes));
            r.range(e.data, length);
        }
        if (!entries.emplace(tag, e).second) malformed("duplicate TIFF field tag");
        if ((tag == 34377 || tag == 37724) && e.count)
            result.private_image_data_present = true;
        if ((e.type == 13 || e.type == 18) && tag != 330 && !metadata_ifd_tag(tag) && e.count)
            result.private_image_data_present = true;
    }

    Node node;
    node.offset = offset;
    node.next = r.integer(first + count * r.entry_bytes, static_cast<unsigned>(r.field_bytes));
    if (const auto it = entries.find(330); it != entries.end()) {
        const auto& e = it->second;
        if (e.type != 4 && e.type != 13 && !(r.big && (e.type == 16 || e.type == 18)))
            excluded(Reason::UNSUPPORTED_VARIANT, "unqualified SubIFD offset representation");
        if (e.count > limits.edges - result.edges_examined)
            excluded(Reason::LIMIT_EXCEEDED, "TIFF image graph edge budget exceeded");
        const auto unit = type_bytes(e.type, r.big);
        for (std::uint64_t i = 0; i < e.count; ++i) {
            const auto child = r.integer(e.data + i * unit, unit);
            if (!child) excluded(Reason::UNSUPPORTED_VARIANT, "null SubIFD slot is not qualified");
            node.edges.push_back(child);
        }
        result.edges_examined += static_cast<std::uint32_t>(e.count);
    }
    if (node.next) {
        if (result.edges_examined == limits.edges)
            excluded(Reason::LIMIT_EXCEEDED, "TIFF image graph edge budget exceeded");
        node.edges.push_back(node.next);
        ++result.edges_examined;
    }

    Page page;
    page.ifd_offset = offset;
    std::uint64_t width = 0, height = 0;
    const auto wi = entries.find(256), hi = entries.find(257);
    if (wi == entries.end() || hi == entries.end() ||
        !scalar(r, wi->second, width) || !scalar(r, hi->second, height)) {
        page.status = Status::CODEC_UNAVAILABLE;
        page.reason = Reason::UNSUPPORTED_VARIANT;
    } else {
        if (!width || !height) malformed("TIFF image dimensions must be nonzero");
        if (width > (std::numeric_limits<std::uint32_t>::max)() ||
            height > (std::numeric_limits<std::uint32_t>::max)() ||
            width > limits.raster_bytes / 4 / height)
            excluded(Reason::LIMIT_EXCEEDED, "TIFF page raster limit exceeded");
        const auto bytes = width * height * 4;
        if (bytes > limits.decoded_work_bytes - work)
            excluded(Reason::LIMIT_EXCEEDED, "TIFF aggregate raster work limit exceeded");
        work += bytes;
        page.source_width = static_cast<std::uint32_t>(width);
        page.source_height = static_cast<std::uint32_t>(height);
    }
    std::uint64_t compression = 1;
    if (const auto it = entries.find(259); it != entries.end()) {
        if (!scalar(r, it->second, compression)) compression = 0;
    }
    if (!admitted_compression(compression)) {
        page.status = Status::CODEC_UNAVAILABLE;
        page.reason = Reason::UNSUPPORTED_VARIANT;
    }
    result.pages.push_back(page);
    return node;
}

void index(const Reader& reader, std::uint64_t first, Result& result,
           const Limits& limits) {
    std::vector<Node> nodes;
    std::map<std::uint64_t, std::size_t> positions;
    struct Cursor { std::size_t node, edge; };
    std::vector<Cursor> stack;
    std::uint64_t work = 0;
    auto add = [&](std::uint64_t offset) {
        if (nodes.size() == limits.directories)
            excluded(Reason::LIMIT_EXCEEDED, "TIFF image directory budget exceeded");
        const auto id = nodes.size();
        nodes.push_back(read_node(reader, offset, result, limits, work));
        positions.emplace(offset, id);
        stack.push_back({id, 0});
    };
    add(first);
    while (!stack.empty()) {
        auto& cursor = stack.back();
        if (cursor.edge == nodes[cursor.node].edges.size()) {
            nodes[cursor.node].color = 2;
            stack.pop_back();
            continue;
        }
        const auto child = nodes[cursor.node].edges[cursor.edge++];
        const auto it = positions.find(child);
        if (it == positions.end()) {
            add(child);
        } else if (nodes[it->second].color == 1) {
            malformed("cycle in TIFF image directory graph");
        } else {
            ++result.shared_references;
        }
    }
    // A directory can be reached through a SubIFD before its main-chain link.
    // Classify it after indexing so traversal order cannot change its role.
    for (auto current = first; current; ) {
        const auto id = positions.at(current);
        result.pages[id].main_chain = true;
        ++result.main_chain_pages;
        current = nodes[id].next;
    }
    result.subifd_only_pages = static_cast<std::uint32_t>(nodes.size()) - result.main_chain_pages;
    result.directory_graph_complete = true;
    result.summary.coverage.expected_frames = static_cast<std::uint32_t>(nodes.size());
    result.summary.coverage.frame_count_known = true;
    result.summary.coverage.untraversed_image_graph = result.private_image_data_present;
}

void hash_byte(std::uint64_t& value, std::uint8_t byte) noexcept {
    value = (value ^ byte) * 1099511628211ull;
}
void hash_image(std::uint64_t& value, const cpv::Image& image) noexcept {
    for (const auto number : {image.width, image.height})
        for (unsigned shift = 0; shift < 32; shift += 8)
            hash_byte(value, static_cast<std::uint8_t>(number >> shift));
    for (const auto byte : image.pixels) hash_byte(value, byte);
}
void decode(Bytes bytes, Result& result, const Limits& limits) {
    auto& summary = result.summary;
    bool failure_seen = false;
    for (auto& page : result.pages) {
        if (page.status == Status::CODEC_UNAVAILABLE) {
            if (!failure_seen) {
                fail(summary, page.status, page.reason, "TIFF page profile is not qualified");
                failure_seen = true;
            }
            continue;
        }
        page.decode_attempted = true;
        summary.decode_attempted = true;
        try {
            const auto image = cpv::decode_tiff_selected(bytes, page.ifd_offset);
            const auto expected = static_cast<std::uint64_t>(page.source_width) * page.source_height * 4;
            const bool dimensions_match =
                (image.width == page.source_width && image.height == page.source_height) ||
                (image.width == page.source_height && image.height == page.source_width);
            if (!image.width || !image.height || !dimensions_match ||
                image.pixels.size() != expected || expected > limits.raster_bytes)
                throw std::runtime_error("unexpected TIFF raster output");
            page.width = image.width;
            page.height = image.height;
            page.decoded_pixel_bytes = image.pixels.size();
            hash_image(page.digest, image);
            hash_image(summary.rectangle_digest, image);
            summary.canvas_digest = summary.rectangle_digest;
            summary.decoded_pixel_bytes += image.pixels.size();
            summary.composited_pixel_bytes = summary.decoded_pixel_bytes;
            ++summary.coverage.decoded_frames;
            ++summary.coverage.composited_frames;
            if (&page == result.pages.data()) {
                summary.width = image.width;
                summary.height = image.height;
            }
            page.status = Status::FULL_DECODE;
            page.reason = Reason::NONE;
        } catch (const std::bad_alloc&) {
            page.status = Status::CODEC_UNAVAILABLE;
            page.reason = Reason::RESOURCE_UNAVAILABLE;
            fail(summary, page.status, page.reason, "TIFF raster allocation unavailable");
            return;
        } catch (...) {
            // Upstream runtime_error deliberately combines malformed entropy,
            // valid unsupported features, and internal limits. Never turn it
            // into an invalid recovery-candidate verdict by guessing.
            page.status = Status::CODEC_UNAVAILABLE;
            page.reason = Reason::UPSTREAM_REJECTION_UNCLASSIFIED;
            if (!failure_seen) {
                fail(summary, page.status, page.reason, "TIFF native rejection is not classified");
                failure_seen = true;
            }
        }
    }
    if (failure_seen) return;
    if (result.private_image_data_present) {
        fail(summary, Status::STRUCTURE_ONLY, Reason::PARTIAL_IMAGE_COVERAGE,
             "public TIFF IFDs decoded; private image payloads remain unvalidated");
    } else {
        fail(summary, Status::FULL_DECODE, Reason::NONE, "all indexed TIFF image directories decoded");
    }
}

bool valid_limits(const Limits& l) noexcept {
    const Limits maximum;
    return l.input_bytes && l.input_bytes <= maximum.input_bytes &&
        l.raster_bytes && l.raster_bytes <= maximum.raster_bytes &&
        l.decoded_work_bytes && l.decoded_work_bytes <= maximum.decoded_work_bytes &&
        l.directories && l.directories <= maximum.directories &&
        l.entries_per_directory && l.entries_per_directory <= maximum.entries_per_directory &&
        l.total_entries && l.total_entries <= maximum.total_entries &&
        l.edges && l.edges <= maximum.edges;
}

} // namespace

Result validate_all(Bytes bytes, const Options& options) noexcept {
    Result result;
    result.summary.coverage.supplied_bytes = bytes.size();
    try {
        if (!valid_limits(options.limits))
            excluded(Reason::INVALID_REQUEST, "TIFF limits may only narrow the qualified profile");
        if (bytes.size() > options.limits.input_bytes)
            excluded(Reason::LIMIT_EXCEEDED, "TIFF input limit exceeded");
        if (bytes.size() < 2 || !((bytes[0] == 'I' && bytes[1] == 'I') ||
                                 (bytes[0] == 'M' && bytes[1] == 'M')))
            excluded(Reason::UNKNOWN_FORMAT, "not an admitted TIFF signature");
        result.summary.format = Format::TIFF;
        result.summary.coverage.untraversed_image_graph = true;
        Reader r{bytes, bytes[0] == 'I'};
        const auto magic = r.integer(2, 2);
        if (magic != 42 && magic != 43)
            excluded(Reason::UNSUPPORTED_VARIANT, "unqualified TIFF version");
        if (magic == 43) {
            if (r.integer(4, 2) != 8 || r.integer(6, 2) != 0)
                excluded(Reason::UNSUPPORTED_VARIANT, "unqualified BigTIFF offset format");
            r.big = true;
            r.header = 16; r.count_bytes = 8; r.entry_bytes = 20; r.field_bytes = 8;
        }
        const auto first = r.integer(r.big ? 8u : 4u, static_cast<unsigned>(r.field_bytes));
        result.summary.inspection = Inspection::HEADER;
        if (!first) malformed("standalone TIFF has no first image directory");
        index(r, first, result, options.limits);
        result.summary.inspection = Inspection::DIRECTORY_INDEX;
        if (!options.decode_pixels) {
            for (auto& page : result.pages) {
                if (page.status == Status::STRUCTURE_ONLY) page.reason = Reason::STRUCTURE_REQUESTED;
            }
            fail(result.summary, Status::STRUCTURE_ONLY, Reason::STRUCTURE_REQUESTED,
                 "TIFF image directory graph indexed without pixel decoding");
        } else {
            decode(bytes, result, options.limits);
        }
    } catch (const Failure& e) {
        fail(result.summary, e.status, e.reason, e.text);
    } catch (const std::bad_alloc&) {
        fail(result.summary, Status::CODEC_UNAVAILABLE, Reason::RESOURCE_UNAVAILABLE,
             "TIFF graph allocation unavailable");
    } catch (...) {
        fail(result.summary, Status::CODEC_UNAVAILABLE, Reason::UPSTREAM_REJECTION_UNCLASSIFIED,
             "TIFF validation failure is not classified");
    }
    return result;
}

} // namespace jpegsnoop::codecs::tiff_pages
