// Exercise the production file dispatcher, independent full BGRA fixtures,
// bounded structure-only requests and native BMP expanders.
#include "../source/native_app/ImageValidation.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_app/ValidationEvidence.h"
#include "../source/native_codecs/IndexedBmp.h"
#include "../source/native_codecs/RleBmp.h"
#include "../source/native_codecs/BitfieldBmp.h"
#include "../source/native_codecs/Os2Bmp.h"
#include "../source/native_codecs/upstream/bmp.hpp"
#include "P51Report.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <vector>

namespace {
namespace fs = std::filesystem;
namespace app = jpegsnoop::app;
namespace nc = jpegsnoop::codecs;
using Bytes = std::vector<std::uint8_t>;

void check(bool condition, const char* why) {
    if (!condition) throw std::runtime_error(why);
}

Bytes read(const fs::path& file) {
    std::ifstream input(file, std::ios::binary);
    check(input.good(), "missing input");
    return Bytes(std::istreambuf_iterator<char>(input), {});
}

void pixels(const Bytes& file, const Bytes& expected, const nc::Result& r) {
    const auto word = [&](std::size_t p) {
        return unsigned(file.at(p)) + 256u * file.at(p + 1);
    };
    const auto dword = [&](std::size_t p) {
        return word(p) + 65536u * word(p + 2);
    };
    const auto header = dword(14);
    const auto offset = dword(10);
    const bool core = header == 12;
    const bool compact = core || header == 16;
    const unsigned depth = word(core ? 24 : 28);
    const auto declared = compact ? 0u : dword(46);
    const auto compression = compact ? 0u : dword(30);
    const auto data = std::span<const std::uint8_t>(file);
    check(expected.size() == std::uint64_t(r.width) * r.height * 4, "wrong reference raster length");
    Bytes output(expected.size(), 0xc9);
    check(offset < data.size(), "invalid pixel offset");
    const auto rows = data.subspan(offset);
    const bool topDown = !core && dword(22) >= 0x80000000u;
    const bool huffman = header == 64 && depth == 1 && compression == 3;
    if (huffman || (compact && (depth == 24 || depth == 32))) {
        check(!topDown && (!huffman || (offset >= 86 && dword(34) == rows.size())), "OS/2 layout");
        const auto colors = huffman ? data.subspan(78, 8) : data.first(0);
        nc::detail::Os2Bmp os2{colors, rows, depth};
        check(os2.decode(r.width, r.height, output) && output == expected, "OS/2 or CORE BGRA");
        check(!os2.decode(r.width, r.height, std::span(output).first(output.size() - 1)),
              "short OS/2 output accepted");
        for (std::size_t n = rows.size() <= 2048 ? 0 : rows.size() - 1; n < rows.size(); ++n) {
            os2.data = rows.first(n);
            check(!os2.decode(r.width, r.height, output), "short OS/2 source accepted");
        }
        return;
    }
    if (!compression && (depth == 24 || depth == 32)) {
        const auto image = cpv::decode_bmp(data);
        check(image.width == r.width && image.height == r.height && image.pixels == expected,
              "BI_RGB BGRA mismatch");
        return;
    }
    if (depth == 16 || depth == 32) {
        std::array<std::uint32_t, 4> masks{0x7c00u, 0x3e0u, 31u, 0u};
        if (compression) {
            check(compression == 3 || compression == 6, "unexpected compression");
            for (unsigned i = 0; i < 3; ++i) masks[i] = dword(54 + i * 4);
            if (compression == 6 || header >= 56) masks[3] = dword(66);
        }
        nc::detail::BitfieldBmp direct;
        check(direct.prepare(depth, masks, compression == 6, rows, topDown), "valid masks rejected");
        check(direct.decode(r.width, r.height, output) && output == expected, "direct BGRA mismatch");
        check(!direct.decode(r.width, r.height, std::span(output).first(output.size() - 1)),
              "short destination accepted");
        check(direct.prepare(depth, masks, compression == 6, rows.first(rows.size() - 1), topDown) &&
              !direct.decode(r.width, r.height, output), "short source accepted");
        masks[1] = masks[0];
        check(!direct.prepare(depth, masks, compression == 6, rows, topDown) &&
              !direct.decode(r.width, r.height, output), "stale layout after overlapping masks");
        return;
    }
    const bool rle24 = header == 64 && depth == 24 && compression == 4;
    check(depth == 1 || depth == 4 || depth == 8 || rle24, "unexpected fixture depth");
    const auto count = rle24 ? 0u : (declared ? declared : 1u << depth);
    const unsigned step = core ? 3 : 4;
    check(count <= 256 && 14ull + header + step * count <= offset, "invalid test table");
    const auto palette = data.subspan(14 + header, step * count);
    if (compression) {
        check(!topDown && dword(34) == rows.size() &&
              ((depth == 4 && compression == 2) || (depth == 8 && compression == 1) || rle24),
              "wrong RLE format");
        const nc::detail::RleBmp compressed{palette, rows, depth};
        const auto end = compressed.decode(r.width, r.height, output);
        check(end.covered && end.consumed == rows.size() && output == expected, "RLE BGRA or extent");
        check(!compressed.decode(r.width, r.height, std::span(output).first(output.size() - 1)).consumed,
              "short RLE destination accepted");
        // Test the compressed commands directly, bypassing the outer file-size
        // check that otherwise rejects these prefixes before the RLE reader.
        for (std::size_t n = rows.size() <= 2048 ? 0 : rows.size() - 1; n < rows.size(); ++n) {
            const nc::detail::RleBmp truncated{palette, rows.first(n), depth};
            check(!truncated.decode(r.width, r.height, output).consumed, "short RLE source accepted");
        }
        return;
    }
    const nc::detail::IndexedBmp parsed{palette, rows, depth, step, topDown};
    check(parsed.decode(r.width, r.height, output) && output == expected, "BGRA pixel mismatch");
    output.pop_back();
    check(!parsed.decode(r.width, r.height, output), "short output accepted");
}

void limits(const Bytes& bytes, const nc::Result& r) {
    nc::Options exact;
    exact.limits.input_bytes = bytes.size();
    exact.limits.frame_bytes = exact.limits.composited_bytes = r.decoded_pixel_bytes;
    check(nc::validate(bytes, exact).complete(), "exact budget rejected");
    for (unsigned i = 0; i < 3; ++i) {
        auto lower = exact;
        if (i == 0) --lower.limits.input_bytes;
        if (i == 1) --lower.limits.frame_bytes;
        if (i == 2) --lower.limits.composited_bytes;
        const auto result = nc::validate(bytes, lower);
        check(!result.decode_attempted && result.status == nc::Status::CODEC_UNAVAILABLE &&
              result.reason == nc::Reason::LIMIT_EXCEEDED, "reduced budget ignored");
    }
}

void probe(const fs::path& path, app::ImageValidation& service, std::ostream& log) {
    const auto file = read(path);
    unsigned calls = 0;
    const auto observed = service.Verify(app::Wide(path.c_str()), app::ValidationFamily::bmp, [&] {
        ++calls;
        return "ORIGINAL";
    });
    const auto& result = observed.native.evidence;
    const bool complete = result.complete();
    check(observed.native.admitted && result.format == nc::Format::BMP, "wrong route");
    check(calls == (complete ? 0u : 1u) && observed.usedFallback == !complete &&
          observed.status == (complete ? "DECODE_OK" : "ORIGINAL"), "fallback count or outcome");
    check(observed.SelectedVerifier() == (complete ? app::VerifierPath::native :
          app::RouteInfo(observed.route).original), "wrong verifier");
    nc::Options structure;
    structure.decode_pixels = false;
    const auto header = nc::validate(file, structure);
    check(!header.decode_attempted && !header.complete() && !header.decoded_pixel_bytes,
          "structural request decoded pixels");
    auto oracle = path;
    oracle.replace_extension(".bgra");
    std::size_t prefixes = 0;
    if (fs::exists(oracle)) {
        check(complete && app::HasCompletePixelEvidence(result), "valid BMP was deferred");
        check(header.status == nc::Status::STRUCTURE_ONLY && header.reason == nc::Reason::STRUCTURE_REQUESTED,
              "header not recognized");
        pixels(file, read(oracle), result);
        limits(file, result);
        // Exhaust every truncated prefix of the small fixtures.
        if (file.size() <= 2048) {
            for (; prefixes < file.size(); ++prefixes)
                check(!nc::validate(std::span<const std::uint8_t>(file).first(prefixes)).complete(),
                      "incomplete pixel or palette bytes accepted");
        }
    }
    check(file == read(path), "input modified");
    log << "{\"name\":";
    p51::quoted(log, path.stem().string());
    log << ",\"fallback_calls\":" << calls << ",\"prefixes\":" << prefixes << ",\"result\":";
    p51::report(log, result);
    log << "}\n";
}

int run(const fs::path& root) {
    std::vector<fs::path> files;
    for (const auto& file : fs::directory_iterator(root))
        if (file.path().extension() == ".bmp") files.push_back(file.path());
    check(!files.empty(), "empty fixture set");
    std::sort(files.begin(),files.end());
    app::ImageValidation service;
    std::ofstream log(root.parent_path() / "results.jsonl", std::ios::binary);
    for (const auto& path : files) {
        try { probe(path, service, log); }
        catch (...) { std::cerr << "fixture " << path << '\n'; throw; }
    }
    log.close();
    check(log.good(), "result write failure");
    return 0;
}
}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
        check(argc == 2, "expected a fixture directory");
        return run(fs::absolute(argv[1]));
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
