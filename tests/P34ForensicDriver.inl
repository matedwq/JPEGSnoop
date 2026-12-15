// Shared observer of actual legacy and native forensic implementations.
// GPL-2.0-or-later. No parser, format-string or pixel calculation lives here.
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

#ifdef P34_NATIVE
#include "../source/native_forensic/JpegDecoder.h"
#include "../source/native_forensic/ScanDecoder.h"
#include "../source/native_forensic/SignatureDatabase.h"
#include "../source/native_forensic/TiffExport.h"
#include "../source/native_forensic/AnalysisSession.h"
#include "../source/native_core/RandomAccess.h"
#else
#include "JfifDecode.h"
#include "ImgDecode.h"
#include "WindowBuf.h"
#include "DocLog.h"
#include "DbSigs.h"
#include "FileTiff.h"
#include "JPEGsnoopCore.h"
#endif

namespace p34 {
struct Bytes {
    std::vector<std::uint8_t> value;
    void U16(std::uint32_t n) { value.push_back(static_cast<std::uint8_t>(n)); value.push_back(static_cast<std::uint8_t>(n >> 8)); }
    void U32(std::uint32_t n) { U16(n); U16(n >> 16); }
    void Raw(const void* data, std::size_t size) {
        if (size > UINT32_MAX) throw std::length_error("probe record too large");
        U32(static_cast<std::uint32_t>(size));
        if (size) {
            const auto* begin = static_cast<const std::uint8_t*>(data);
            value.insert(value.end(), begin, begin + size);
        }
    }
    void Text(std::wstring_view text) {
        Bytes units;
        for (wchar_t ch : text) {
            const auto n = static_cast<std::uint32_t>(ch);
            if (n <= 0xffff) units.U16(n);
            else if (n <= 0x10ffff) {
                units.U16(0xd800 + ((n - 0x10000) >> 10));
                units.U16(0xdc00 + ((n - 0x10000) & 0x3ff));
            } else throw std::runtime_error("invalid report character");
        }
        Raw(units.value.data(), units.value.size());
    }
    void Save(const wchar_t* path) {
        FILE* raw = nullptr;
#ifdef _WIN32
        if (_wfopen_s(&raw, path, L"wbx") || !raw) throw std::runtime_error("probe output open failed");
#else
        const std::wstring wide(path);
        const std::string narrow(wide.begin(), wide.end());
        raw = std::fopen(narrow.c_str(), "wbx");
        if (!raw) throw std::runtime_error("probe output open failed");
#endif
        std::unique_ptr<FILE, int(*)(FILE*)> file(raw, &std::fclose);
        if (std::fwrite(value.data(), 1, value.size(), file.get()) != value.size())
            throw std::runtime_error("probe output write failed");
        if (std::fclose(file.release()) != 0) throw std::runtime_error("probe output close failed");
    }
};

template<class Options> void Configure(Options& c, unsigned mode) {
    c.bInteractive = false;
    c.bDecodeScanImg = true;
    c.bDecodeScanImgAc = (mode & 1) != 0;
    c.bHistoEn = (mode & 2) != 0;
    c.bDumpHistoY = (mode & 4) != 0;
    c.bOutputDHTexpand = (mode & 8) != 0;
    c.bOutputScanDump = (mode & 16) != 0;
    c.bDecodeMaker = (mode & 32) != 0;
    c.bRelaxedParsing = (mode & 64) != 0;
    c.bExifHideUnknown = (mode & 128) == 0;
    c.bSigSearch = true;
    c.bStatClipEn = false;
    c.bDecodeColorConvert = true;
    c.nErrMaxDecodeScan = 20;
}

template<class Image> void ImageRecords(Bytes& out, Image& image, unsigned mode) {
    unsigned width = 0, height = 0;
    image.GetImageSize(width, height);
    out.U32(width); out.U32(height);
    out.U32(image.IsPreviewReady() ? 1 : 0);
    if (width > 4096 || height > 4096) throw std::runtime_error("probe image budget exceeded");
    // Mode bit 256 identifies fixtures whose three YCC planes exist.
    if ((mode & 256) && image.IsPreviewReady() && width && height) {
        short *y = nullptr, *cb = nullptr, *cr = nullptr;
        image.GetPixMapPtrs(y, cb, cr);
        for (const auto* map : {y, cb, cr}) {
            out.U32(map ? 1 : 0);
            if (map) for (std::uint64_t i = 0; i < std::uint64_t{width} * height; ++i)
                out.U16(static_cast<std::uint16_t>(map[i]));
        }
    } else out.U32(0xffffffff);
    for (unsigned channel = 1; channel <= 8; ++channel) {
        image.SetPreviewMode(channel);
        unsigned char* pixels = nullptr;
        image.GetBitmapPtr(pixels);
        if (!pixels) { out.U32(0); continue; }
        // Both storage contracts have an admitted 40-byte header immediately
        // before pixel bytes. The entire header/raster is observed, no masks.
        const auto* header = pixels - 40;
        std::uint32_t size = 0;
        std::int32_t cols = 0, rows = 0;
        std::memcpy(&size, header, 4);
        std::memcpy(&cols, header + 4, 4);
        std::memcpy(&rows, header + 8, 4);
        if (size != 40 || cols <= 0 || rows <= 0 || cols > 4096 || rows > 4096)
            throw std::runtime_error("invalid observed raster geometry");
        const auto bytes = 40 + static_cast<std::size_t>(cols) * static_cast<std::size_t>(rows) * 4;
        out.Raw(header, bytes);
    }
}
} // namespace p34

int RunTiffProbe(const wchar_t* output, unsigned width, unsigned height, unsigned mode) {
    if (!width || !height || width > 128 || height > 128 || mode > 7) return 175;
    const bool ycc = (mode & 1) != 0, wide = (mode & 2) != 0, gradient = (mode & 4) != 0;
    std::vector<std::uint8_t> pixels;
    if (!gradient) {
        pixels.resize(static_cast<std::size_t>(width) * height * (wide ? 6 : 3));
        for (std::size_t i = 0; i < pixels.size(); ++i)
            pixels[i] = static_cast<std::uint8_t>(i * 73 + (i / 11) * 19 + mode * 31);
    }
#ifdef P34_NATIVE
    jpegsnoop::forensic::TiffEncoder encoder;
    p34::Bytes encoded;
    auto writer = [&encoded](std::span<const std::uint8_t> bytes) {
        encoded.value.insert(encoded.value.end(), bytes.begin(), bytes.end());
        return true;
    };
    if (width == 1 && height == 1 && mode == 0) {
        unsigned calls = 0;
        auto reject = [&calls](std::span<const std::uint8_t>) { ++calls; return false; };
        if (encoder.Encode(reject, false, false, {}, 0, 1) || calls ||
            encoder.Encode(reject, false, false, {}, 65536, 1) || calls ||
            encoder.Encode(reject, false, false, std::span(pixels).first(1), 1, 1) || calls ||
            encoder.Encode({}, false, false, pixels, 1, 1) ||
            encoder.Encode(reject, false, false, pixels, 1, 1) || calls != 1)
            throw std::runtime_error("TIFF invalid request or sink failure contract");
    }
    if (!encoder.Encode(writer, ycc, wide, pixels, width, height)) return 176;
    encoded.Save(output);
#else
    if (::GetFileAttributesW(output) != INVALID_FILE_ATTRIBUTES) return 177;
    FileTiff encoder;
    encoder.WriteFile(output, ycc, wide, pixels.empty() ? nullptr : pixels.data(), width, height);
#endif
    return 0;
}

// Zero length is an application-owner admission case. The actual legacy owner
// intentionally avoids WindowBuf::BufFileSet and ProcessFile for that input.
// Exercise real owners here instead of calling the parser outside its contract.
int RunEmptyAnalysisProbe(const wchar_t* input, const wchar_t* output, unsigned mode, unsigned offset
#ifndef P34_NATIVE
    , CDocLog& log
#endif
) {
    p34::Bytes records;
    records.Raw("P34F0001", 8);
    records.U32(mode); records.U32(offset);
#ifdef P34_NATIVE
    namespace forensic = jpegsnoop::forensic;
    forensic::DecodeOptions options;
    p34::Configure(options, mode);
    forensic::DecodeHost host;
    auto database = std::make_unique<forensic::SignatureDatabase>();
    auto session = std::make_unique<forensic::AnalysisSession>(options, *database, host);
    if (!session->Analyze(input, offset) || session->Size() || session->IsOpen()) return 178;
    auto& decoder = session->Decoder();
    std::wstring hash, rotated, make, model, quality, software;
    forensic::teDbAdd suggest{};
    decoder.GetDecodeSummary(hash, rotated, make, model, quality, software, suggest);
    records.U32(session->IsAnalyzed());
    records.U32(decoder.GetPosEmbedStart()); records.U32(decoder.GetPosEmbedEnd());
    for (const auto* text : {&hash, &rotated, &make, &model, &quality, &software}) records.Text(*text);
    records.U32(static_cast<std::uint32_t>(suggest));
    auto& log = session->Log();
    records.U32(static_cast<std::uint32_t>(log.Count()));
    for (std::size_t i = 0; i < log.Count(); ++i) {
        const auto* line = log.Get(i); records.U32(line->color); records.Text(line->text);
    }
    p34::ImageRecords(records, session->Image(), mode);
#else
    // This actual frozen core owns the same historical invalid array-delete
    // destructor; retain this reference-only object until process exit.
    auto* session = new CJPEGsnoopCore;
    if (!session->AnalyzeFile(input)) return 179;
    CString hash, rotated, make, model, quality, software;
    teDbAdd suggest{};
    session->J_GetDecodeSummary(hash, rotated, make, model, quality, software, suggest);
    records.U32(session->IsAnalyzed());
    records.U32(session->J_GetPosEmbedStart()); records.U32(session->J_GetPosEmbedEnd());
    for (const auto* text : {&hash, &rotated, &make, &model, &quality, &software})
        records.Text({text->GetString(), static_cast<std::size_t>(text->GetLength())});
    records.U32(static_cast<std::uint32_t>(suggest));
    records.U32(log.GetNumLinesLocal());
    for (unsigned i = 0; i < log.GetNumLinesLocal(); ++i) {
        CString text; COLORREF color = 0;
        if (!log.GetLineLogLocal(i, text, color)) return 173;
        records.U32(color); records.Text({text.GetString(), static_cast<std::size_t>(text.GetLength())});
    }
    struct ImageObservation {
        CJPEGsnoopCore& owner;
        void GetImageSize(unsigned& w, unsigned& h) { owner.I_GetImageSize(w, h); }
        bool IsPreviewReady() { return owner.I_IsPreviewReady(); }
        void GetPixMapPtrs(short*& y, short*& cb, short*& cr) { owner.I_GetPixMapPtrs(y, cb, cr); }
        void SetPreviewMode(unsigned mode) { owner.I_SetPreviewMode(mode); }
        void GetBitmapPtr(unsigned char*& pixels) { owner.I_GetBitmapPtr(pixels); }
    } image{*session};
    p34::ImageRecords(records, image, mode);
#endif
    records.Save(output);
    return 0;
}

int RunForensicProbe(const wchar_t* input, const wchar_t* output, unsigned mode, unsigned offset) {
    p34::Bytes records;
    records.Raw("P34F0001", 8);
    records.U32(mode); records.U32(offset);
#ifdef P34_NATIVE
    namespace core = jpegsnoop::core;
    namespace forensic = jpegsnoop::forensic;
    forensic::DecodeOptions options;
    p34::Configure(options, mode);
    forensic::AnalysisState state{offset, input};
    forensic::DecodeHost host;
    host.diagnostic = [](std::wstring_view, unsigned) -> int {
        throw std::runtime_error("unexpected interactive diagnostic in native parser");
    };
    auto database = std::make_unique<forensic::SignatureDatabase>();
    auto buffer = std::make_unique<core::NativeWindow>();
    core::AnalysisLog log;
    forensic::DecodeContext context{options, state, *buffer, log, *database, host};
    auto image = std::make_unique<forensic::ScanDecoder>(context, &log, buffer.get());
    auto decoder = std::make_unique<forensic::JpegDecoder>(context, &log, buffer.get(), image.get());
    core::ReadOnlyFileReader file;
    core::IoError error{};
    if (!file.Open({input, {}}, error)) return 171;
    if (!file.Size()) {
        file.Close();
        return RunEmptyAnalysisProbe(input, output, mode, offset);
    }
    if (!buffer->BufFileSet(&file)) return 171;
    buffer->BufLoadWindow(0);
    decoder->ProcessFile();
    buffer->BufFileUnset();
    file.Close();
    std::wstring hash, rotated, make, model, quality, software;
    forensic::teDbAdd suggest{};
    decoder->GetDecodeSummary(hash, rotated, make, model, quality, software, suggest);
    records.U32(decoder->GetDecodeStatus());
    records.U32(decoder->GetPosEmbedStart()); records.U32(decoder->GetPosEmbedEnd());
    for (const auto* text : {&hash, &rotated, &make, &model, &quality, &software}) records.Text(*text);
    records.U32(static_cast<std::uint32_t>(suggest));
    records.U32(static_cast<std::uint32_t>(log.Count()));
    for (std::size_t i = 0; i < log.Count(); ++i) {
        const auto* line = log.Get(i);
        records.U32(line->color); records.Text(line->text);
    }
#else
    auto* options = theApp.m_pAppConfig;
    p34::Configure(*options, mode);
    options->nPosStart = offset;
    options->strCurFname = input;
    CDocLog log;
    log.SetQuickMode(true);
    struct Scope {
        CDocLog* previousLog;
        CSnoopConfig* previousOptions;
        Scope(CDocLog* l, CSnoopConfig* c) : previousLog(glb_pDocLog), previousOptions(glb_workerConfig) {
            glb_pDocLog = l; glb_workerConfig = c;
        }
        ~Scope() { glb_pDocLog = previousLog; glb_workerConfig = previousOptions; }
    } scope(&log, options);
    // The actual old WindowBuf destructor has a known scalar-delete-of-array
    // bug. Keep only this frozen oracle instance until process exit.
    auto* buffer = new CwindowBuf;
    auto image = std::make_unique<CimgDecode>(&log, buffer);
    auto decoder = std::make_unique<CjfifDecode>(&log, buffer, image.get());
    CFile file;
    if (!file.Open(input, CFile::modeRead | CFile::shareDenyWrite)) return 172;
    if (!file.GetLength()) {
        file.Close();
        return RunEmptyAnalysisProbe(input, output, mode, offset, log);
    }
    buffer->BufFileSet(&file); buffer->BufLoadWindow(0);
    decoder->ProcessFile(&file);
    buffer->BufFileUnset(); file.Close();
    CString hash, rotated, make, model, quality, software;
    teDbAdd suggest{};
    decoder->GetDecodeSummary(hash, rotated, make, model, quality, software, suggest);
    records.U32(decoder->GetDecodeStatus());
    records.U32(decoder->GetPosEmbedStart()); records.U32(decoder->GetPosEmbedEnd());
    for (const auto* text : {&hash, &rotated, &make, &model, &quality, &software})
        records.Text({text->GetString(), static_cast<std::size_t>(text->GetLength())});
    records.U32(static_cast<std::uint32_t>(suggest));
    records.U32(log.GetNumLinesLocal());
    for (unsigned i = 0; i < log.GetNumLinesLocal(); ++i) {
        CString text; COLORREF color = 0;
        if (!log.GetLineLogLocal(i, text, color)) return 173;
        records.U32(color); records.Text({text.GetString(), static_cast<std::size_t>(text.GetLength())});
    }
#endif
    p34::ImageRecords(records, *image, mode);
    records.Save(output);
    return 0;
}
