// Test-only wire adapter for the unchanged R5 table oracles. GPL-2.0-or-later.
// Calls the actual native production database and DICOM lookup implementations.
#include "../source/native_forensic/SignatureDatabase.h"
#include "../source/native_forensic/DicomDecoder.h"
#include "../source/native_forensic/CpuFeatures.h"
#include "../source/native_core/AnalysisLog.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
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
    explicit Wire(const std::filesystem::path& path) {
#ifdef _WIN32
        // The frozen table oracle times FILE/fwrite serialization as well as
        // lookups. Preserve that test-only transport, including empty writes.
        require(_wfopen_s(&file_, path.c_str(), L"wb") == 0 && file_, "cannot open table output");
#else
        stream_.open(path, std::ios::binary);
        require(stream_.is_open(), "cannot open table output");
        stream_.exceptions(std::ios::badbit | std::ios::failbit);
#endif
    }
    Wire(const Wire&) = delete;
    Wire& operator=(const Wire&) = delete;
    ~Wire() {
#ifdef _WIN32
        if (file_) std::fclose(file_);
#endif
    }
    void Number(std::uint32_t value) {
        const char bytes[]{static_cast<char>(value), static_cast<char>(value >> 8),
            static_cast<char>(value >> 16), static_cast<char>(value >> 24)};
        Write(bytes, 4, 1);
    }
    void String(std::wstring_view value) {
        // The frozen Windows oracle serializes UTF-16 code units. Do not use
        // sizeof(wchar_t), which would silently change that wire on Linux.
        if constexpr (sizeof(wchar_t) == 2) {
            Number(static_cast<std::uint32_t>(value.size()));
            Write(value.data(), 2, value.size());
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
            Write(bytes, 2, 1);
        }
    }
    void Close() {
#ifdef _WIN32
        require(file_ != nullptr, "table output already closed");
        auto* file = file_;
        file_ = nullptr;
        require(std::fclose(file) == 0, "cannot close table output");
#else
        stream_.close();
#endif
    }
private:
    void Write(const void* data, std::size_t size, std::size_t count) {
#ifdef _WIN32
        require(std::fwrite(data, size, count, file_) == count, "cannot write table output");
#else
        stream_.write(static_cast<const char*>(data), static_cast<std::streamsize>(size * count));
#endif
    }
#ifdef _WIN32
    std::FILE* file_ = nullptr;
#else
    std::ofstream stream_;
#endif
};

void Signature(const std::filesystem::path& path) {
    const f::SignatureDatabase db;
    const unsigned count = db.GetNumSigsInternal();
    require(count == 3347, "unexpected built-in signature count");
    Wire wire(path);
    wire.Number(count);
    for (unsigned i = 0; i < count; ++i) {
        f::CompSig row;
        require(db.GetDBEntry(i, &row), "missing signature row");
        wire.Number(static_cast<unsigned>(row.eEditor));
        for (const auto* text : {&row.strXMake, &row.strXModel, &row.strUmQual, &row.strCSig,
                 &row.strCSigRot, &row.strXSubsamp, &row.strMSwTrim, &row.strMSwDisp})
            wire.String(*text);
        const bool normal = db.SearchSignatureExactInternal(row.strXMake, row.strXModel, row.strCSig);
        const bool rotated = db.SearchSignatureExactInternal(row.strXMake, row.strXModel, row.strCSigRot);
        const unsigned found = (normal ? 1 : 0) | (rotated ? 2 : 0);
        wire.Number(found);
        require(found == 3, "signature orientation lookup changed");
    }
    wire.Close();
}

void SignatureBoundaries() {
    const f::SignatureDatabase db;
    f::CompSig row;
    require(db.GetDBEntry(0, &row) && row.strXMake == L"10.0M 3X digital camera" &&
        row.strXModel == L"DigitalCam" && row.strCSig == L"01ABDC51F42E1B9894AD6BA6180AEC08",
        "signature boundary fixture changed");
    using Query = std::array<std::wstring_view, 3>;
    const Query original{row.strXMake, row.strXModel, row.strCSig};
    unsigned checks = 0;
    const auto check = [&](const Query& query, bool expected) {
        require(db.SearchSignatureExactInternal(query[0], query[1], query[2]) == expected,
            "bounded signature lookup changed");
        ++checks;
    };
    check(original, true);
    for (unsigned field = 0; field < original.size(); ++field) {
        const auto text = original[field];
        // Allocate exactly the visible code units: an unbounded comparison
        // would read beyond this allocation at its missing terminator.
        auto bounded = std::make_unique<wchar_t[]>(text.size());
        std::copy(text.begin(), text.end(), bounded.get());
        auto query = original;
        query[field] = std::wstring_view(bounded.get(), text.size());
        check(query, true);
        query[field] = std::wstring_view(bounded.get(), text.size() - 1);
        check(query, false);
        auto longer = std::wstring(text) + L'!';
        query[field] = longer;
        check(query, false);
        auto embedded = std::wstring(text);
        embedded.push_back(L'\0'); embedded.push_back(L'X');
        query[field] = embedded;
        check(query, true);
        query[field] = {};
        check(query, false);
        query[field] = std::wstring_view(L"!", 0);
        check(query, false);
    }
    check(Query{}, false);
    f::CompSig emptyFields;
    require(db.GetDBEntry(3328, &emptyFields) && emptyFields.strXMake.empty() &&
        emptyFields.strXModel.empty() && emptyFields.strCSig == L"01BBB1709AC9C1F89220D955A31A8F34",
        "empty signature field fixture changed");
    check({std::wstring_view{}, std::wstring_view{}, emptyFields.strCSig}, true);
    check({std::wstring_view(L"!", 0), std::wstring_view(L"!", 0), emptyFields.strCSig}, true);
    std::cout << "{\"status\":\"PASS_SIGNATURE_BOUNDARIES\",\"cases\":" << checks << "}\n";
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

int DicomTime(const std::filesystem::path& path) {
    DicomOwner owner;
    std::uint64_t checksum = 0;
    const auto start = std::chrono::steady_clock::now();
    for (unsigned repeat = 0; repeat < 100; ++repeat) {
        for (unsigned i = 0; i < f::kDicomTagCount; ++i) {
            const auto& tag = f::asDicomTags[i];
            unsigned index = 0xffffffff;
            if (!owner.decoder.FindTag(tag.nTagGroup, tag.nTagElement, index) || index != i) return 147;
            checksum += index;
        }
    }
    const auto end = std::chrono::steady_clock::now();
    std::ofstream stream(path, std::ios::binary);
    stream << std::fixed << std::setprecision(12)
        << std::chrono::duration<double>(end - start).count() << ' ' << checksum << '\n';
    stream.close();
    require(!stream.fail(), "cannot write DICOM timing output");
    return 0;
}

// Experiment-only input adapter; both roles receive these identical bytes.
// The independent expected answers remain outside this process.
void DicomNeighbors(const std::filesystem::path& path) {
    DicomOwner owner;
    std::ifstream input(path, std::ios::binary);
    require(input.is_open(), "cannot open DICOM experiment queries");
    std::uint64_t count = 0;
    require(static_cast<bool>(input >> count) && count > 0 && count <= 20000,
        "invalid DICOM experiment query count");
    for (std::uint64_t i = 0; i < count; ++i) {
        std::uint64_t group = 0, element = 0;
        require(static_cast<bool>(input >> group >> element) &&
            group <= 0xffffffffULL && element <= 0xffffffffULL,
            "invalid DICOM experiment query");
        unsigned index = 0xdeadbeef;
        const bool found = owner.decoder.FindTag(static_cast<unsigned>(group),
            static_cast<unsigned>(element), index);
        std::cout << group << ' ' << element << ' ' << (found ? 1 : 0) << ' ' << index << '\n';
    }
    input >> std::ws;
    require(input.eof() && !input.bad(), "unexpected DICOM experiment query tail");
    require(static_cast<bool>(std::cout), "cannot write DICOM experiment answers");
}

int Execute(std::string_view mode, const std::filesystem::path& destination) {
    if (mode == "--signature-db") Signature(destination);
    else if (mode == "--signature-boundaries") SignatureBoundaries();
    else if (mode == "--dicom-tables") Dicom(destination);
    else if (mode == "--dicom-missing") DicomMissing();
    else if (mode == "--dicom-time") return DicomTime(destination);
    else if (mode == "--dicom-neighbors") DicomNeighbors(destination);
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
