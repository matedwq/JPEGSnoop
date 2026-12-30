// New application owners versus the already-qualified forensic session.
// GPL-2.0-or-later. Complete typed logs/rasters; no hashes or masked pixels.
#define P34_NATIVE 1
#include "P34ForensicDriver.inl"
#include "../source/native_app/BatchCatalog.h"
#include "../source/native_app/CommandLine.h"
#include "../source/native_app/Document.h"
#include "../source/native_app/NativePaths.h"
#include "../source/native_app/SignatureStore.h"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iterator>

namespace {
namespace app = jpegsnoop::app;
namespace forensic = jpegsnoop::forensic;
void Require(bool okay, const char* message) { if (!okay) throw std::runtime_error(message); }
std::vector<std::uint8_t> Read(const std::filesystem::path& path) {
    std::ifstream file(path, std::ios::binary);
    Require(file.good(), "cannot read probe file");
    return {std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>()};
}
template<class Owner> p34::Bytes Observe(Owner& owner, unsigned mode) {
    p34::Bytes out;
    out.U32(owner.IsAnalyzed());
    out.U32(owner.Decoder().GetDecodeStatus());
    out.U32(owner.Decoder().GetPosEmbedStart()); out.U32(owner.Decoder().GetPosEmbedEnd());
    auto& log = owner.Log();
    out.U32(static_cast<std::uint32_t>(log.Count()));
    for (std::size_t i = 0; i < log.Count(); ++i) {
        const auto* line = log.Get(i);
        out.U32(line->color); out.Text(line->text);
    }
    p34::ImageRecords(out, owner.Image(), mode);
    return out;
}
void ParserCases() {
    app::Configuration c;
    const std::wstring_view arguments[]{L"-i", L"-input.jpg", L"/o", L"/output.txt",
        L"-offset_pos", L"-37", L"-histo_y", L"-done"};
    const auto parsed = app::ParseCommandLine(arguments, c);
    Require(parsed.diagnostics.empty() && !c.bGuiMode && !c.bInteractive &&
        c.strCmdLineOpenFname == L"-input.jpg" && c.strCmdLineOutputFname == L"/output.txt" &&
        c.eCmdLineOffset == app::OffsetMode::position && c.nCmdLineOffsetPos == 37 &&
        c.bHistoEn && c.bDumpHistoY && c.bCmdLineDoneMsg, "original pending argument rules");
    app::Configuration drag;
    const std::wstring_view bare[]{L"image with spaces.jpg"};
    const auto dropped = app::ParseCommandLine(bare, drag);
    Require(drag.bGuiMode && drag.bInteractive && dropped.guiOpenPath == bare[0], "bare path GUI rule");
    app::Configuration invalid;
    const std::wstring_view bad[]{L"-SCAN", L"-i", L"ignored.jpg"};
    const auto rejected = app::ParseCommandLine(bad, invalid);
    Require(rejected.diagnostics.size() == 1 && invalid.bCmdLineHelp &&
        !invalid.bCmdLineOpenEn && !invalid.bGuiMode, "case-sensitive error terminal state");
    app::Configuration pending;
    const std::wstring_view missing[]{L"-i"};
    app::ParseCommandLine(missing, pending);
    Require(!pending.bGuiMode && !pending.bCmdLineOpenEn && !pending.bCmdLineHelp,
            "trailing pending argument retains original behavior");
}
void SignatureCases(const std::filesystem::path& root) {
    std::filesystem::create_directory(root);
    const auto bytes = root.string();
    const std::wstring directory(bytes.begin(), bytes.end());
#ifdef _WIN32
    app::SignatureStore store(root.wstring());
#else
    app::SignatureStore store(directory);
#endif
    forensic::SignatureDatabase database;
    Require(store.Load(database, true).createdMissing, "first-run database creation");
    Require(Read(app::FilePath(store.Path())) == database.EncodeLegacy().bytes, "exact original DB serialization");
    forensic::SignatureSubmission submission;
    submission.exifMake = L"Fixture"; submission.exifModel = L"Native owner";
    submission.signature = L"0123456789ABCDEF"; submission.rotatedSignature = L"FEDCBA9876543210";
    submission.quality = L"test"; submission.subsampling = L"2x2";
    submission.userSource = forensic::ENUM_SOURCE_CAM;
    Require(database.Submit(submission, store.Services()).ok(), "filesystem submit");
    forensic::SignatureDatabase reloaded;
    Require(store.Load(reloaded, false).ok() && reloaded.GetNumSigsExtra() == 1,
            "filesystem reload preserves entry");
    Require(Read(app::FilePath(store.Path())) == database.EncodeLegacy().bytes, "submit bytes unchanged");
    const std::uint32_t keep[]{0}, invalidIndex[]{1};
    const auto original = database.EncodeLegacy().bytes;
    Require(store.ApplySelection(reloaded, keep) && reloaded.GetNumSigsExtra() == 1 &&
            Read(app::FilePath(store.Path())) == original, "unchanged selection immediately readable");
    Require(!store.ApplySelection(reloaded, invalidIndex) && reloaded.EncodeLegacy().bytes == original &&
            Read(app::FilePath(store.Path())) == original, "invalid selection changed database");
    Require(!app::SignatureStore().ApplySelection(reloaded, {}) && reloaded.EncodeLegacy().bytes == original,
            "failed publication changed live selection");
    Require(store.ApplySelection(reloaded, {}) && reloaded.GetNumSigsExtra() == 0 &&
            Read(app::FilePath(store.Path())) == forensic::SignatureDatabase().EncodeLegacy().bytes,
            "empty selection immediately readable");
    const std::vector<std::uint8_t> invalid{0x42,0x41,0x44,0,0};
    {
        std::ofstream file(app::FilePath(store.Path()), std::ios::binary | std::ios::trunc);
        file.write(reinterpret_cast<const char*>(invalid.data()), static_cast<std::streamsize>(invalid.size()));
    }
    const auto repaired = store.Load(reloaded, false);
    Require(repaired.ok() && repaired.backupTaken && reloaded.GetNumSigsExtra() == 0,
            "corrupt-header original startup policy");
    Require(Read(app::FilePath(store.BackupPath())) == invalid, "original corrupt DB retained in backup");
    for (const auto& entry : std::filesystem::directory_iterator(root))
        Require(entry.path().filename().string().find(".writing.") == std::string::npos, "transaction temporary leaked");
}
int Probe(const std::filesystem::path& root) {
    ParserCases();
    SignatureCases(root / "signature_store");
    forensic::SignatureDatabase signatures;
    constexpr unsigned mode = 257;
    for (const auto& name : {"image.jpg", "empty.bin", "garbage.bin"}) {
        app::Configuration config;
        p34::Configure(config, mode);
        const auto options = app::DecodeOptionsFrom(config);
        forensic::DecodeHost host;
        forensic::AnalysisSession reference(options, signatures, host);
        app::Document candidate(config, signatures, host);
#ifdef _WIN32
        const auto path = (root / name).wstring();
#else
        const auto narrow = (root / name).string();
        const std::wstring path(narrow.begin(), narrow.end());
#endif
        Require(reference.Analyze(path) && candidate.AnalyzeConfigured(path), "owner could not open fixture");
        Require(!reference.IsOpen() && !candidate.IsOpen(), "owner leaked input lifetime");
        Require(Observe(reference, mode).value == Observe(candidate, mode).value,
                "typed report or complete raster differs from qualified owner");
    }
    app::Configuration config;
    config.bInteractive = false;
    config.bDecodeScanImg = false;
    app::Document document(config, signatures);
#ifdef _WIN32
    const auto source = (root / "sequence.bin").wstring();
    const auto destination = (root / "candidate.export.jpg").wstring();
#else
    const auto src = (root / "sequence.bin").string(), dst = (root / "candidate.export.jpg").string();
    const std::wstring source(src.begin(), src.end()), destination(dst.begin(), dst.end());
#endif
    const auto original = Read(app::FilePath(source)), jpeg = Read(root / "image.jpg");
    Require(document.AnalyzeConfigured(source), "sequence open failed");
    app::JpegExportOptions all; all.all = true;
    std::vector<std::wstring> outputs;
    Require(document.ExtractJpeg(destination, all, &outputs) && outputs.size() == 2, "embedded sequence count");
    const auto first = outputs;
    for (const auto& output : outputs) Require(Read(app::FilePath(output)) == jpeg, "legacy source span bytes");
    outputs.clear();
    Require(document.ExtractJpeg(destination, all, &outputs) && outputs.size() == 2 && outputs != first,
            "collision-safe repeated extraction");
    for (const auto& output : first) Require(Read(app::FilePath(output)) == jpeg, "prior export overwritten");
    all.maximumBytes = 1;
    outputs.clear();
    Require(document.ExtractJpeg(destination, all, &outputs) && outputs.empty() && document.SkippedExports() == 2,
            "size-excluded sequence changes search or exports");
    Require(Read(app::FilePath(source)) == original, "input mutation");
    app::BatchCatalog catalog;
#ifdef _WIN32
    const auto catalogPath = (root / "catalog").wstring();
#else
    const auto cat = (root / "catalog").string(); const std::wstring catalogPath(cat.begin(), cat.end());
#endif
    catalog.Enumerate(catalogPath, catalogPath, true, false);
    Require(catalog.Count() == 2 && catalog.Errors().empty(), "legacy JPEG enumeration and empty filtering");
    catalog.Enumerate(catalogPath, catalogPath, true, true);
    Require(catalog.Count() == 3 && catalog.Errors().empty(), "extensionless all-format enumeration");
    std::puts("Native application owner comparison passed: exact logs, rasters, exports, catalogue, parser, signature bytes");
    return 0;
}
}
#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    try { return argc == 2 ? Probe(argv[1]) : 2; }
    catch (const std::exception& error) { std::fprintf(stderr, "%s\n", error.what()); return 1; }
}
#else
int main(int argc, char** argv) {
    try { return argc == 2 ? Probe(argv[1]) : 2; }
    catch (const std::exception& error) { std::fprintf(stderr, "%s\n", error.what()); return 1; }
}
#endif
