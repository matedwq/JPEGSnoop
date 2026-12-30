// N1.2. Invoke the actual document owner and private candidate verification.
#include "../source/native_app/Batch.h"
#include "../source/native_app/Document.h"
#include "../source/native_app/NativePaths.h"
#include "P51Report.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <vector>

namespace {
namespace fs = std::filesystem;
namespace app = jpegsnoop::app;
namespace nc = jpegsnoop::codecs;
namespace core = jpegsnoop::core;
namespace forensic = jpegsnoop::forensic;
using Proof = modernjpeg::PixelProof;
using Validation = app::ImageValidation;

void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

std::vector<std::uint8_t> bytes(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    require(in.good(), "missing file");
    return {std::istreambuf_iterator<char>(in), {}};
}

void inputBoundary() {
    struct Reader final : core::RandomAccessReader {
        std::uint64_t length = 100;
        unsigned reads = 0;
        bool fail = false;
        std::uint64_t Size() const noexcept override { return length; }
        core::ReadResult ReadAt(std::uint64_t offset, std::span<std::uint8_t> dest) override {
            require(!offset && dest.size() >= 2, "read range");
            ++reads;
            if (reads == 1) {
                dest[0] = 255; dest[1] = 216;
                return {2, core::IoError::none};
            }
            if (fail) throw std::runtime_error("read failed");
            return {dest.size()-1, core::IoError::none};
        }
    } reader;
    nc::Options options;
    options.limits.input_bytes = 99;
    const auto limit = Validation::DecodeJpeg(reader, options);
    require(!reader.reads && limit.evidence.reason == nc::Reason::LIMIT_EXCEEDED, "read before admission");
    for (bool fail : {false, true}) {
        reader.reads = 0;
        reader.fail = fail;
        const auto result = Validation::DecodeJpeg(reader, {});
        require(reader.reads == 2 && result.pixels.empty() && !result.evidence.decode_attempted &&
                result.evidence.reason == nc::Reason::RESOURCE_UNAVAILABLE, "failed input released raster");
    }
}

void documents(const fs::path& root) {
    app::Configuration config;
    config.bInteractive = true;
    config.bDecodeScanImg = true;
    forensic::SignatureDatabase signatures;
    app::Document document(config, signatures);
    std::vector<fs::path> files;
    for (const auto& f : fs::directory_iterator(root))
        if (f.path().extension() == ".jpg") files.push_back(f.path());
    require(!files.empty(), "no document tests");
    std::sort(files.begin(), files.end());
    std::ofstream results(root / "documents.jsonl", std::ios::binary);
    for (const auto& file : files) {
        const auto name = file.stem().string();
        const auto path = file.wstring();
        const auto raw = bytes(file);
        const auto expected = nc::decode_jpeg(raw);
        app::Configuration referenceConfig;
        referenceConfig.bInteractive = true;
        referenceConfig.bDecodeScanImg = true;
        app::Document reference(referenceConfig, signatures);
        require(reference.Analyze(path) && !reference.HasDisplayRaster(), "reference analysis");
        document.ResetGuiDocument();
        require(!document.HasDisplayRaster(), "retained previous display");
        require(document.Analyze(path, true) && !document.IsOpen(), "interactive input lifetime");
        auto& log = document.Log();
        auto& history = reference.Log();
        require(log.Count() && log.Count() == history.Count(), "analysis log size");
        for (std::size_t i = 0; i < log.Count(); ++i)
            require(log.Get(i)->text == history.Get(i)->text && log.Get(i)->color == history.Get(i)->color,
                    "interactive preview changed report");
        const auto preview = document.Preview();
        const auto original = reference.Image().GetPreviewSnapshot();
        const bool display = document.HasDisplayRaster();
        if (name.starts_with("scan-")) {
            require(!display && preview.imageReady && original.imageReady && preview.imageIsJpeg &&
                    std::ranges::equal(preview.image.pixels, original.image.pixels), "forensic view changed");
        } else if (name.starts_with("bad-")) {
            require(!expected.evidence.complete() && !display && !preview.imageReady, "incomplete preview");
        } else {
            require(display && expected.evidence.complete() && !original.imageReady &&
                    preview.imageReady && preview.image.Valid() && !preview.imageIsJpeg &&
                    !preview.histogramsEnabled && !preview.mcuGrid, "display-only ownership");
            require(preview.validWidth == expected.evidence.width && preview.validHeight == expected.evidence.height &&
                    preview.imageBase.right == preview.image.header.width &&
                    preview.imageBase.bottom == preview.image.header.height, "wrong geometry");
            const auto stride = std::size_t(preview.validWidth)*4;
            for (std::size_t y = 0; y < preview.validHeight; ++y) {
                const auto* first = expected.pixels.data() + y*stride;
                require(std::equal(first, first + stride,
                        preview.image.pixels.data() + (preview.validHeight-y-1)*stride), "DIB order");
            }
            document.Image().SetPreviewZoom(false, false, true, forensic::PRV_ZOOM_100);
            require(document.Preview().zoom == 1.0f &&
                    document.Preview().image.pixels.data() == preview.image.pixels.data(), "display zoom");
            auto dib = file;
            dib += ".dib";
            std::ofstream pixels(dib, std::ios::binary);
            pixels.write(reinterpret_cast<const char*>(preview.image.pixels.data()),
                         static_cast<std::streamsize>(preview.image.pixels.size()));
            pixels.close();
            require(pixels.good(), "DIB write");
        }
        require(raw == bytes(file), "preview wrote input");
        results << "{\"name\":"; p51::quoted(results, name);
        results << ",\"display\":" << std::boolalpha << display << ",\"result\":";
        p51::report(results, expected.evidence);
        results << "}\n";
    }
    results.close();
    require(results.good(), "write document evidence");
    const auto path = (root / "view-progressive.jpg").wstring();
    document.ResetGuiDocument();
    config.bDecodeScanImg = false;
    require(document.Analyze(path, true) && !document.HasDisplayRaster(), "image option ignored");
    config.bDecodeScanImg = true;
    config.bInteractive = false;
    require(document.Analyze(path, true) && !document.HasDisplayRaster(), "batch preview");
    config.bInteractive = true;
    config.nPosStart = 1;
    require(document.Analyze(path, true) && !document.HasDisplayRaster(), "offset preview");
    config.nPosStart = 0;
    require(document.Analyze(path, true) && document.HasDisplayRaster(), "reopen");
    require(!document.Analyze((root / "absent").wstring(), true) && !document.HasDisplayRaster(), "stale display");
    document.Reset();
    require(document.Open(path, 0, fs::file_size(path)), "bounded open");
    document.AnalyzeOpenInput(0, true);
    require(!document.HasDisplayRaster(), "subview bypass");
    document.Reset();
    require(document.Open(path), "overlay open");
    std::uint8_t b = 255;
    require(document.Window().OverlayInstall(0, &b, 1, 0, 0, 0, 0, 0, 0, 0, 0), "overlay install");
    document.AnalyzeOpenInput(0, true);
    require(!document.HasDisplayRaster(), "overlay bypass");
}

void repair(const fs::path& root) {
    std::ofstream report(root / "repair.jsonl", std::ios::binary);
    for (const auto* name : {"missing_dht", "missing_eoi", "missing_both", "broken", "progressive", "cmyk", "ycck"}) {
        const auto source = root / "damaged" / (std::string(name) + ".jpg");
        const auto stem = (root / "copies" / name).wstring();
        const auto data = bytes(source);
        const bool damage = std::string_view(name) == "broken";
        modernjpeg::RepairResult result;
        const auto verify = Validation::VerifyJpegCandidate;
        require(modernjpeg::RepairExistingJpeg(source.wstring(), stem, result, nullptr, 0, 0, {}, verify),
                "repair I/O");
        const auto file = app::FilePath(result.outputPath);
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
        if (std::string_view(name)=="missing_dht")
            require(result.before.decoder=="NATIVE_MJPEG_OK" && result.before.decoderAcceptedAllRows &&
                    result.before.decodedRows==result.before.height && !result.before.huffmanTables,
                    "abbreviated original was not fully checked");
        require(result.after.decoderAcceptedAllRows!=damage && (result.after.decoder=="NATIVE_OK")!=damage,
                "private copy scanlines");
#endif
        require(result.after.structureComplete && result.pixels == (damage ? Proof::failed : Proof::complete) &&
                result.status == (damage ? "UNVERIFIED" : "REPAIRED") && fs::is_regular_file(file), "repair verdict");
        const auto repaired = bytes(file);
        const auto decoded = nc::decode_jpeg(repaired);
        require(decoded.evidence.complete() != damage && bytes(source) == data, "repair coverage");
        require(verify(result.outputPath, result.after) == result.pixels, "published verification");
        for (int i = 0; i < 5; ++i) {
            auto mismatch = result.after;
            if (!i) ++mismatch.width;
            if (i == 1) ++mismatch.height;
            if (i == 2) ++mismatch.bytes;
            if (i == 3) ++mismatch.scans;
            if (i == 4) mismatch.hasEndMarker = false;
            require(verify(result.outputPath, mismatch) == Proof::failed, "stale inspection");
        }
        modernjpeg::RepairResult other;
        require(modernjpeg::RepairExistingJpeg(source.wstring(), stem, other, &result.before,
                repaired.size() - 1, 0, {}, verify) && other.status == "SKIPPED_SIZE_LIMIT" &&
                other.pixels == Proof::not_requested && other.outputPath.empty(), "size limit");
        require(modernjpeg::RepairExistingJpeg(source.wstring(), stem, other, &result.before,
                repaired.size(), repaired.size(), {}, verify) && other.status == result.status &&
                other.pixels == result.pixels && other.outputPath != result.outputPath &&
                bytes(app::FilePath(other.outputPath)) == repaired && bytes(file) == repaired, "exclusive publication");
        report << "{\"name\":"; p51::quoted(report, name);
        report << ",\"method\":"; p51::quoted(report, result.method);
        report << ",\"status\":"; p51::quoted(report, result.status);
        report << ",\"path\":"; p51::quoted(report, file.filename().string());
        report << ",\"second\":"; p51::quoted(report, app::FilePath(other.outputPath).filename().string());
        report << ",\"result\":"; p51::report(report, decoded.evidence);
        report << "}\n";
    }
    report.close();
    require(report.good(), "repair report");
}

#ifdef _WIN32
void batch(const fs::path& root, bool standalone) {
    app::Configuration config;
    config.bGuiMode = config.bInteractive = false;
    config.bEulaAccepted = true;
    forensic::SignatureDatabase signatures;
    app::BatchRequest request;
    request.inputDirectory = (root / "historical").wstring();
    request.extractDirectory = (root / "work" / "EXTRACTED").wstring();
    request.logDirectory = (root / "work" / "logs").wstring();
    request.formats = L"JPG";
    request.autoRepair = !standalone;
    request.repairExisting = standalone;
    std::atomic<unsigned> observed{0};
    app::BatchObserver observer;
    observer.context = &observed;
    observer.jpegCandidate = [](void* context, const modernjpeg::RepairResult& r) noexcept {
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
        constexpr auto backend = "NATIVE_OK";
#else
        constexpr auto backend = "WIC_OK";
#endif
        if (r.pixels == Proof::complete && r.after.decoderAcceptedAllRows && r.after.decoder == backend &&
            r.after.structureComplete && r.status == "REPAIRED" && !r.outputPath.empty())
            ++*static_cast<std::atomic<unsigned>*>(context);
    };
    const auto result = app::RunBatch(request, config, signatures, nullptr, observer);
    require(result.Succeeded() && result.inputFiles == 4 && result.completedFiles == 4 &&
            !result.errors && observed == (standalone ? 3u : 4u), "actual Batch native repair proof");
    std::cout << observed.load() << '\n';
}
#endif

int run(const fs::path& root) {
    inputBoundary();
    documents(root / "documents");
    repair(root);
    return 0;
}
}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
#ifdef _WIN32
        if (argc == 3) {
            const std::wstring_view mode(argv[2]);
            require(mode == L"on" || mode == L"standalone", "unknown repair mode");
            batch(fs::absolute(argv[1]), mode == L"standalone");
            return 0;
        }
#endif
        require(argc == 2, "expected a test root");
        return run(fs::absolute(argv[1]));
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
