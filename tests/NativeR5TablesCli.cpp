// Test-only wire adapter for the unchanged R5 table oracles. GPL-2.0-or-later.
// Calls the actual native production database and DICOM lookup implementations.
#include "../source/native_forensic/SignatureDatabase.h"
#include "../source/native_forensic/DicomDecoder.h"
#include "../source/native_forensic/CpuFeatures.h"
#include "../source/native_core/AnalysisLog.h"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace f = jpegsnoop::forensic;
namespace c = jpegsnoop::core;

namespace {
void require(bool value, const char* message) {
    if (!value) throw std::runtime_error(message);
}
class Wire {
public:
    explicit Wire(const std::filesystem::path& path) : stream_(path, std::ios::binary) {
        require(stream_.is_open(), "cannot open table output");
        stream_.exceptions(std::ios::badbit | std::ios::failbit);
    }
    void Number(std::uint32_t value) {
        const char bytes[]{static_cast<char>(value), static_cast<char>(value >> 8),
            static_cast<char>(value >> 16), static_cast<char>(value >> 24)};
        stream_.write(bytes, 4);
    }
    void String(std::wstring_view value) {
        // The frozen Windows oracle serializes UTF-16 code units. Do not use
        // sizeof(wchar_t), which would silently change that wire on Linux.
        if constexpr (sizeof(wchar_t) == 2) {
            Number(static_cast<std::uint32_t>(value.size()));
            stream_.write(reinterpret_cast<const char*>(value.data()), static_cast<std::streamsize>(value.size() * 2));
            return;
        }
        std::vector<std::uint16_t> units;
        for (wchar_t ch : value) {
            auto cp = static_cast<std::uint32_t>(ch);
            if constexpr (sizeof(wchar_t) == 2) units.push_back(static_cast<std::uint16_t>(cp));
            else if (cp <= 0xffff) units.push_back(static_cast<std::uint16_t>(cp));
            else {
                require(cp <= 0x10ffff, "invalid native string scalar");
                cp -= 0x10000;
                units.push_back(static_cast<std::uint16_t>(0xd800 + (cp >> 10)));
                units.push_back(static_cast<std::uint16_t>(0xdc00 + (cp & 1023)));
            }
        }
        Number(static_cast<std::uint32_t>(units.size()));
        for (auto unit : units) {
            const char bytes[]{static_cast<char>(unit), static_cast<char>(unit >> 8)};
            stream_.write(bytes, 2);
        }
    }
    void Close() { stream_.close(); }
private:
    std::ofstream stream_;
};

void Signature(const std::filesystem::path& path) {
    const f::SignatureDatabase db;
    require(db.GetNumSigsInternal() == 3347, "unexpected built-in signature count");
    Wire wire(path);
    wire.Number(db.GetNumSigsInternal());
    for (unsigned i = 0; i < db.GetNumSigsInternal(); ++i) {
        f::CompSig row;
        require(db.GetDBEntry(i, &row), "missing signature row");
        wire.Number(static_cast<unsigned>(row.eEditor));
        for (const auto* text : {&row.strXMake, &row.strXModel, &row.strUmQual, &row.strCSig,
                 &row.strCSigRot, &row.strXSubsamp, &row.strMSwTrim, &row.strMSwDisp})
            wire.String(*text);
        const unsigned found = (db.SearchSignatureExactInternal(row.strXMake, row.strXModel, row.strCSig) ? 1 : 0) |
            (db.SearchSignatureExactInternal(row.strXMake, row.strXModel, row.strCSigRot) ? 2 : 0);
        require(found == 3, "signature orientation lookup changed");
        wire.Number(found);
    }
    wire.Close();
}

struct DicomOwner {
    f::SignatureDatabase signatures;
    f::DecodeOptions options;
    f::AnalysisState state;
    c::NativeWindow window;
    c::AnalysisLog log;
    f::DecodeHost host;
    f::DecodeContext context{options, state, window, log, signatures, host};
    f::DicomDecoder decoder{context, &window, &log};
};

void Dicom(const std::filesystem::path& path) {
    DicomOwner owner;
    require(f::kDicomTagCount == 3730 && f::kDicomSpecialCount == 38, "unexpected DICOM table counts");
    Wire wire(path);
    wire.Number(f::kDicomTagCount);
    for (unsigned i = 0; i < f::kDicomTagCount; ++i) {
        const auto& row = f::asDicomTags[i];
        unsigned index = 0xffffffff;
        require(owner.decoder.FindTag(row.nTagGroup, row.nTagElement, index) && index <= i,
            "DICOM key lookup changed");
        wire.Number(row.nTagGroup); wire.Number(row.nTagElement); wire.Number(row.eTagType);
        wire.String(row.strTagName); wire.Number(index);
    }
    wire.Number(f::kDicomSpecialCount);
    for (unsigned i = 0; i < f::kDicomSpecialCount; ++i) {
        const auto& row = f::asTagSpecial[i];
        std::wstring description;
        require(owner.decoder.LookupEnum(row.nTagGroup, row.nTagElement, row.strVal, description),
            "DICOM UID lookup changed");
        wire.Number(row.nTagGroup); wire.Number(row.nTagElement);
        wire.String(row.strVal); wire.String(row.strDefinition); wire.String(description);
    }
    wire.Close();
}

void DicomMissing() {
    DicomOwner owner;
    for (unsigned group : {0u, 0xffffu, 0x10000u}) {
        unsigned index = 0xdeadbeef;
        require(!owner.decoder.FindTag(group, 0x10000u, index) && index == 0xdeadbeef,
            "out-of-range DICOM lookup changed caller output");
    }
    unsigned absent = 0xdeadbeef;
    require(!owner.decoder.FindTag(0xffffu, 0xffffu, absent) && absent == 0xdeadbeef,
        "missing DICOM key changed caller output");
    std::wstring description = L"unchanged";
    require(!owner.decoder.LookupEnum(2, 0x10, L"unknown.uid", description) && description == L"unchanged",
        "missing DICOM UID changed caller output");
}

void DicomTime(const std::filesystem::path& path) {
    DicomOwner owner;
    std::uint64_t checksum = 0;
    const auto start = std::chrono::steady_clock::now();
    for (unsigned repeat = 0; repeat < 100; ++repeat) {
        for (unsigned i = 0; i < f::kDicomTagCount; ++i) {
            const auto& tag = f::asDicomTags[i];
            unsigned index = 0xffffffff;
            require(owner.decoder.FindTag(tag.nTagGroup, tag.nTagElement, index) && index == i,
                "timed DICOM lookup changed original index");
            checksum += index;
        }
    }
    const auto end = std::chrono::steady_clock::now();
    std::ofstream stream(path, std::ios::binary);
    stream << std::fixed << std::setprecision(12)
        << std::chrono::duration<double>(end - start).count() << ' ' << checksum << '\n';
    stream.close();
    require(!stream.fail(), "cannot write DICOM timing output");
}

int Execute(std::string_view mode, const std::filesystem::path& destination) {
    if (mode == "--signature-db") Signature(destination);
    else if (mode == "--dicom-tables") Dicom(destination);
    else if (mode == "--dicom-missing") DicomMissing();
    else if (mode == "--dicom-time") DicomTime(destination);
    else if (mode == "--capabilities")
        std::cout << "{\"avx2\":" << (f::CanUseAvx2() ? "true" : "false") << "}\n";
    else throw std::runtime_error("unknown native R5 table probe mode");
    return 0;
}
} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    try {
        require(argc == 3, "mode and output path required");
        const std::wstring wide = argv[1];
        return Execute(std::string(wide.begin(), wide.end()), argv[2]);
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
#else
int main(int argc, char** argv) {
    try {
        require(argc == 3, "mode and output path required");
        return Execute(argv[1], argv[2]);
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
#endif
