// P5.2 graph/coverage contract and independent raster controls.
#include "P52TiffFixtures.h"
#include "P52TiffReport.h"
#include "../source/native_codecs/tiff_pages/SelectedTiff.h"

#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>

using namespace jpegsnoop::codecs;
namespace tp = jpegsnoop::codecs::tiff_pages;
using p52::Spec;

namespace {
void require(bool condition, const char* text) {
    if (!condition) throw std::runtime_error(text);
}
struct Case { const char* name; tp::Result result; };
std::vector<Case> cases;
std::uint64_t exact_pixels = 0;

tp::Result test(const char* label, const p52::Bytes& bytes,
                       Status status, Reason reason, const tp::Options& options = {}) {
    const auto before = bytes;
    auto result = tp::validate_all(bytes, options);
    if (result.summary.status != status || result.summary.reason != reason) {
        std::cerr << label << ": "; p52::report(std::cerr, result); std::cerr << '\n';
        throw std::runtime_error("unexpected status or reason");
    }
    require(before == bytes, "validation must not mutate input");
    cases.push_back({label, std::move(result)});
    return cases.back().result;
}
void complete(const char* label, const p52::Built& built, const std::vector<Spec>& specs,
              const std::vector<unsigned>& order, unsigned main_pages, unsigned aliases = 0) {
    const auto& r = test(label, built.bytes, Status::FULL_DECODE, Reason::NONE);
    require(r.directory_graph_complete && !r.private_image_data_present, "complete public graph");
    require(r.pages.size() == order.size() && r.main_chain_pages == main_pages &&
            r.subifd_only_pages == order.size() - main_pages && r.shared_references == aliases,
            "exact directory counts");
    require(r.summary.coverage.expected_frames == order.size() &&
            r.summary.coverage.decoded_frames == order.size(), "every page must decode");
    for (std::size_t i = 0; i < order.size(); ++i) {
        const auto source = order[i];
        const auto& page = r.pages[i];
        const auto image = cpv::decode_tiff_selected(built.bytes, built.ifds.at(source));
        const auto want = p52::expected(specs.at(source));
        require(page.ifd_offset == built.ifds.at(source), "deterministic DFS page order");
        require(image.pixels == want, "all independently specified pixel bytes must match");
        require(page.digest == p52::digest(image.width, image.height, want), "per-page raster digest");
        require(page.status == Status::FULL_DECODE && page.reason == Reason::NONE && page.decode_attempted,
                "per-page decode evidence");
        exact_pixels += want.size() / 4;
    }
    // The two-line selected-entry adaptation also preserves the original
    // first-page function exactly, including the native pixel byte contract.
    const auto original = cpv::decode_tiff(built.bytes);
    const auto selected = cpv::decode_tiff_selected(built.bytes, built.ifds.front());
    require(original.width == selected.width && original.height == selected.height &&
            original.pixels == selected.pixels, "first-page native parity");
}
} // namespace

int main() {
    try {
        std::vector<Spec> chain(4);
        for (unsigned i = 0; i < chain.size(); ++i) {
            chain[i].compression = std::array<unsigned,4>{1,32773,5,8}[i];
            chain[i].next = i + 1 < chain.size() ? static_cast<int>(i + 1) : -1;
            chain[i].raw[0] = static_cast<std::uint8_t>(250 - i);
        }
        std::vector<p52::Built> prefix_fixtures;
        for (bool big : {false, true}) for (bool little : {true, false}) {
            auto b = p52::build(chain, big, little);
            complete(big ? (little ? "bigtiff-II-mixed-chain" : "bigtiff-MM-mixed-chain") :
                           (little ? "classic-II-mixed-chain" : "classic-MM-mixed-chain"),
                     b, chain, {0,1,2,3}, 4);
            prefix_fixtures.push_back(std::move(b));
        }
        auto tree = chain;
        tree[0].next = 3; tree[0].children = {1};
        tree[1].next = -1; tree[1].children = {2}; tree[2].next = -1;
        complete("nested-subifd-tree", p52::build(tree), tree, {0,1,2,3}, 2);
        auto subchain = tree; subchain[1].children.clear(); subchain[1].next = 2;
        complete("subifd-next-chain", p52::build(subchain, true, false), subchain, {0,1,2,3}, 2);
        auto shared = std::vector<Spec>(3);
        shared[0].next = 2; shared[0].children = {1,2}; shared[1].next = 2;
        complete("shared-acyclic-ifd", p52::build(shared), shared, {0,1,2}, 2, 2);
        for (unsigned type : {4u,13u,16u,18u}) {
            auto graph = std::vector<Spec>(2); graph[0].children = {1}; graph[0].subifd_type = type;
            const auto label = type == 4 ? "bigtiff-subifd-LONG" : type == 13 ? "bigtiff-subifd-IFD" :
                               type == 16 ? "bigtiff-subifd-LONG8" : "bigtiff-subifd-IFD8";
            complete(label, p52::build(graph, true, false), graph, {0,1}, 1);
        }
        auto orient = std::vector<Spec>(8);
        for (unsigned i = 0; i < orient.size(); ++i) {
            orient[i].orientation = i + 1;
            orient[i].next = i + 1 < orient.size() ? static_cast<int>(i + 1) : -1;
        }
        complete("all-eight-orientations", p52::build(orient), orient, {0,1,2,3,4,5,6,7}, 8);
        auto jpeg = std::vector<Spec>(2);
        jpeg[0].next = 1;
        jpeg[1].gray = true; jpeg[1].width = jpeg[1].height = 1;
        jpeg[1].compression = 7; jpeg[1].raw = {128};
        complete("second-page-baseline-JPEG", p52::build(jpeg), jpeg, {0,1}, 2);
        auto alternate_zip = std::vector<Spec>(2); alternate_zip[0].next = 1;
        alternate_zip[1].compression = 32946;
        complete("second-page-DEFLATE-alias", p52::build(alternate_zip, true), alternate_zip, {0,1}, 2);

        auto alias_specs = std::vector<Spec>(2);
        for (auto& s : alias_specs) { s.gray = true; s.width = 8; s.height = 1; s.raw.assign(8, 0); }
        alias_specs[0].next = 1;
        auto alias = p52::build(alias_specs);
        for (std::size_t i = 0; i < alias_specs.size(); ++i) {
            p52::set(alias.bytes, alias.value_fields[i].at(273), 0, 4);
            alias_specs[i].raw.assign(alias.bytes.begin(), alias.bytes.begin() + 8);
        }
        complete("raster-aliases-original-header", alias, alias_specs, {0,1}, 2);

        auto bad_entropy_specs = chain;
        bad_entropy_specs[1].compression = 8; bad_entropy_specs[1].override_payload = {0};
        auto bad_entropy = p52::build(bad_entropy_specs);
        const auto& entropy = test("late-entropy-failure", bad_entropy.bytes,
            Status::CODEC_UNAVAILABLE, Reason::UPSTREAM_REJECTION_UNCLASSIFIED);
        require(entropy.directory_graph_complete && entropy.summary.coverage.expected_frames == 4 &&
                entropy.summary.coverage.decoded_frames == 3 && entropy.pages[1].decode_attempted &&
                entropy.pages[2].status == Status::FULL_DECODE && entropy.pages[3].status == Status::FULL_DECODE,
                "late failure must remain explicit while later pages are checked");
        auto unsupported_specs = chain; unsupported_specs[1].compression = 34712;
        const auto& unsupported = test("late-unsupported-compression", p52::build(unsupported_specs).bytes,
            Status::CODEC_UNAVAILABLE, Reason::UNSUPPORTED_VARIANT);
        require(unsupported.summary.coverage.decoded_frames == 3 && !unsupported.pages[1].decode_attempted,
                "unsupported valid codec is not malformed");
        auto private_specs = chain; private_specs[0].private_data = true;
        const auto& private_result = test("private-Photoshop-image-payload", p52::build(private_specs).bytes,
            Status::STRUCTURE_ONLY, Reason::PARTIAL_IMAGE_COVERAGE);
        require(private_result.summary.coverage.decoded_frames == 4 &&
                private_result.summary.coverage.untraversed_image_graph, "private image graph remains explicit");
        private_specs[0].private_data = false; private_specs[0].unknown_ifd = true;
        test("unknown-typed-IFD-pointer", p52::build(private_specs).bytes,
             Status::STRUCTURE_ONLY, Reason::PARTIAL_IMAGE_COVERAGE);

        tp::Options options; options.decode_pixels = false;
        const auto& structure = test("structure-only-complete-graph", p52::build(tree).bytes,
            Status::STRUCTURE_ONLY, Reason::STRUCTURE_REQUESTED, options);
        require(structure.directory_graph_complete && !structure.summary.decode_attempted &&
                structure.summary.coverage.expected_frames == 4, "structural indexing without raster decode");

        auto cycle = p52::build(chain);
        p52::set(cycle.bytes, cycle.next_fields.back(), cycle.ifds.front(), 4);
        test("main-chain-cycle", cycle.bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        auto cross = tree; cross[2].children = {0};
        test("SubIFD-cycle", p52::build(cross).bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        auto pointer = p52::build(tree, true);
        p52::set(pointer.bytes, pointer.value_fields[0].at(330), pointer.bytes.size() + 100, 8);
        test("SubIFD-outside-input", pointer.bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        auto field = p52::build(chain);
        p52::set(field.bytes, field.value_fields[2].at(258), field.bytes.size() + 20, 4);
        test("late-field-outside-input", field.bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        auto duplicate = p52::build(chain);
        p52::set(duplicate.bytes, duplicate.entry_fields[2].at(274), 256, 2);
        test("late-duplicate-tag", duplicate.bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        auto empty = p52::build(chain, true, false);
        p52::set(empty.bytes, empty.ifds[3], 0, 8, false);
        test("empty-IFD", empty.bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        auto zero = p52::build(chain);
        p52::set(zero.bytes, zero.value_fields[1].at(256), 0, 4);
        test("zero-page-width", zero.bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        auto nofirst = p52::build(chain);
        p52::set(nofirst.bytes, 4, 0, 4);
        test("missing-first-IFD", nofirst.bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        auto nullsub = p52::build(tree);
        p52::set(nullsub.bytes, nullsub.value_fields[0].at(330), 0, 4);
        test("unqualified-null-SubIFD", nullsub.bytes, Status::CODEC_UNAVAILABLE, Reason::UNSUPPORTED_VARIANT);
        auto sub_type = p52::build(tree);
        p52::set(sub_type.bytes, sub_type.entry_fields[0].at(330) + 2, 3, 2);
        test("unqualified-SubIFD-type", sub_type.bytes, Status::CODEC_UNAVAILABLE, Reason::UNSUPPORTED_VARIANT);
        auto missing = p52::build(chain);
        p52::set(missing.bytes, missing.entry_fields[2].at(256), 254, 2);
        const auto& no_dimensions = test("unqualified-nonraster-IFD", missing.bytes,
            Status::CODEC_UNAVAILABLE, Reason::UNSUPPORTED_VARIANT);
        require(no_dimensions.summary.coverage.expected_frames == 4 && no_dimensions.summary.coverage.decoded_frames == 3,
                "unqualified directory cannot disappear from coverage");
        auto future = p52::build(chain, true);
        p52::set(future.bytes, 4, 16, 2);
        test("future-BigTIFF-offset-size", future.bytes, Status::CODEC_UNAVAILABLE, Reason::UNSUPPORTED_VARIANT);
        test("not-TIFF", {1,2,3,4}, Status::CODEC_UNAVAILABLE, Reason::UNKNOWN_FORMAT);
        test("truncated-TIFF-header", {'I','I',42}, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);
        const auto canonical = p52::build(chain);
        options = {}; options.limits.input_bytes = canonical.bytes.size() - 1;
        test("input-budget", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED, options);
        options = {}; options.limits.raster_bytes = 15;
        test("page-raster-budget", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED, options);
        options = {}; options.limits.decoded_work_bytes = 63;
        test("aggregate-raster-budget", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED, options);
        options = {}; options.limits.directories = 3;
        test("directory-budget", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED, options);
        options = {}; options.limits.entries_per_directory = 9;
        test("entries-per-IFD-budget", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED, options);
        options = {}; options.limits.total_entries = 39;
        test("aggregate-entry-budget", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED, options);
        options = {}; options.limits.edges = 2;
        test("edge-budget", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED, options);
        options = {}; ++options.limits.input_bytes;
        test("cannot-expand-qualified-cap", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::INVALID_REQUEST, options);
        options = {}; options.limits.directories = 0;
        test("zero-budget-invalid", canonical.bytes, Status::CODEC_UNAVAILABLE, Reason::INVALID_REQUEST, options);
        auto enormous = p52::build(chain, true);
        p52::set(enormous.bytes, enormous.value_fields[1].at(256), 0xffffffffu, 4);
        test("declared-enormous-raster", enormous.bytes, Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED);
        auto overflow = p52::build(tree, true);
        p52::set(overflow.bytes, overflow.entry_fields[0].at(330) + 4, 0xffffffffffffffffull, 8);
        test("field-size-overflow", overflow.bytes, Status::DECODE_FAILED, Reason::MALFORMED_STRUCTURE);

        // Exercise the real hard graph boundary, including a depth that would
        // be unsafe for a recursive directory walker. No large raster needed.
        auto maximum = std::vector<Spec>(4096);
        std::vector<unsigned> maximum_order;
        for (unsigned i = 0; i < maximum.size(); ++i) {
            auto& s = maximum[i]; s.gray = true; s.width = s.height = 1;
            s.raw = {static_cast<std::uint8_t>(i)};
            s.next = i + 1 < maximum.size() ? static_cast<int>(i + 1) : -1;
            maximum_order.push_back(i);
        }
        complete("max-main-chain-4096", p52::build(maximum), maximum, maximum_order, 4096);
        for (unsigned i = 0; i < maximum.size(); ++i) {
            maximum[i].next = -1;
            if (i + 1 < maximum.size()) maximum[i].children = {i + 1};
        }
        complete("max-SubIFD-depth-4096", p52::build(maximum), maximum, maximum_order, 1);
        maximum.back().children = {4096};
        Spec extra; extra.gray = true; extra.width = extra.height = 1; extra.raw = {7};
        maximum.push_back(extra);
        test("directory-hard-cap-4097", p52::build(maximum).bytes,
             Status::CODEC_UNAVAILABLE, Reason::LIMIT_EXCEEDED);

        std::uint64_t prefixes = 0;
        for (const auto& fixture : prefix_fixtures) {
            for (std::size_t n = 0; n < fixture.bytes.size(); ++n) {
                const auto r = tp::validate_all(std::span<const std::uint8_t>(fixture.bytes).first(n));
                require(!r.complete(), "truncated required data cannot qualify FULL_DECODE");
                ++prefixes;
            }
        }
        std::cout << "{\"status\":\"PASS\",\"independent_pixels\":" << exact_pixels
                  << ",\"truncated_prefixes\":" << prefixes << ",\"prefix_fixture_sizes\":[";
        for (std::size_t i = 0; i < prefix_fixtures.size(); ++i) {
            if (i) std::cout << ',';
            std::cout << prefix_fixtures[i].bytes.size();
        }
        std::cout << "],\"cases\":[";
        for (std::size_t i = 0; i < cases.size(); ++i) {
            if (i) std::cout << ',';
            std::cout << "{\"name\":"; p51::quoted(std::cout, cases[i].name);
            std::cout << ",\"result\":"; p52::report(std::cout, cases[i].result); std::cout << '}';
        }
        std::cout << "]}\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "P52 TIFF qualification failure: " << error.what() << '\n';
        return 1;
    }
}
