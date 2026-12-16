// JPEGsnoop native signature database. GPL-2.0-or-later.
// Derived from DbSigs, Copyright (C) 2017 Calvin Hass.
#include "SignatureDatabase.h"

#include <algorithm>
#include <cerrno>
#include <cwchar>
#include <iterator>
#include <limits>
#include <utility>

namespace jpegsnoop::forensic {
#include "SignatureData.inl"

const wchar_t* const SignatureDatabase::m_sSwIjgList[] = {
    L"GIMP", L"IrfanView", L"idImager", L"FastStone Image Viewer", L"NeatImage",
    L"Paint.NET", L"Photomatix", L"XnView", L"*"
};
const wchar_t* const SignatureDatabase::m_sXComSwList[] = {
    L"gd-jpeg", L"Photoshop", L"ACD Systems", L"AppleMark", L"PICResize", L"NeatImage", L"*"
};

namespace {
std::wstring_view CText(std::wstring_view text) noexcept {
    // CString's comparisons against the immutable C strings stop at NUL.
    return text.substr(0, text.find(L'\0'));
}

class LegacyReader {
public:
    LegacyReader(std::span<const std::uint8_t> input, bool utf16,
                 const SignatureAnsiDecoder& decoder)
        : bytes(input), unicode(utf16), decode(decoder) {}

    bool Text(std::wstring& value) {
        value.clear();
        const std::size_t step = unicode ? 2 : 1;
        while (offset <= bytes.size() && step <= bytes.size() - offset) {
            const auto low = bytes[offset];
            if (unicode && bytes[offset + 1]) highText = true;
            offset += step;
            if (low == 0 || low == '\n') return true;
            if (unicode || low < 128) value += static_cast<wchar_t>(low);
            else {
                if (!decode) { error = SignatureStatus::unsupported_ansi; return false; }
                const auto mapped = decode(low);
                if (mapped.size() > 2) { error = SignatureStatus::invalid_text; return false; }
                value += mapped;
            }
        }
        offset = bytes.size();
        error = SignatureStatus::truncated;
        return false;
    }
    bool Count(unsigned& value) {
        if (offset > bytes.size() || 4 > bytes.size() - offset) {
            error = SignatureStatus::truncated;
            return false;
        }
        value = bytes[offset]; // intentional: the original read only byte zero
        highCount = highCount || bytes[offset + 1] || bytes[offset + 2] || bytes[offset + 3];
        offset += 4;
        return true;
    }

    std::span<const std::uint8_t> bytes;
    bool unicode;
    const SignatureAnsiDecoder& decode;
    std::size_t offset = 0;
    bool highText = false;
    bool highCount = false;
    SignatureStatus error = SignatureStatus::ok;
};

class LegacyWriter {
public:
    bool Count(unsigned value) {
        if (output.size() > SignatureDatabase::MaximumFileBytes - 4) return false;
        for (unsigned i = 0; i < 4; ++i)
            output.push_back(static_cast<std::uint8_t>(value >> (i * 8)));
        if (value > 255) lossy = true;
        return true;
    }
    bool Text(std::wstring_view text) {
        for (const auto character : text) {
            const auto code = static_cast<std::uint32_t>(character);
            if (code > 0x10ffff) { invalidText = true; return false; }
            if (code > 0xffff) {
                const auto scalar = code - 0x10000;
                if (!Unit(0xd800 + (scalar >> 10), true) ||
                    !Unit(0xdc00 + (scalar & 0x3ff), true)) return false;
            } else if (!Unit(code, true)) return false;
        }
        return Unit(0, false);
    }
    std::vector<std::uint8_t> output;
    bool lossy = false;
    bool invalidText = false;
private:
    bool Unit(std::uint32_t code, bool content) {
        if (output.size() > SignatureDatabase::MaximumFileBytes - 2) return false;
        output.push_back(static_cast<std::uint8_t>(code));
        output.push_back(static_cast<std::uint8_t>(code >> 8));
        if (content && (code > 255 || code == 0 || code == '\n')) lossy = true;
        return true;
    }
};

bool Editor(std::wstring_view text, teEditor& editor) {
    const std::wstring terminated(CText(text));
    errno = 0;
    wchar_t* end = nullptr;
    const auto value = std::wcstol(terminated.c_str(), &end, 10);
    (void)end; // _tstoi accepted a decimal prefix and returned zero for no digits
    if (errno == ERANGE || value < ENUM_EDITOR_UNSET || value > ENUM_EDITOR_UNSURE)
        return false;
    editor = static_cast<teEditor>(value);
    return true;
}

void Fields(CompSig& destination, const CompSig& source) {
    // GetDBEntry historically transfers data fields without touching bValid.
    destination.eEditor = source.eEditor;
    destination.strXMake = source.strXMake;
    destination.strXModel = source.strXModel;
    destination.strUmQual = source.strUmQual;
    destination.strCSig = source.strCSig;
    destination.strCSigRot = source.strCSigRot;
    destination.strXSubsamp = source.strXSubsamp;
    destination.strMSwTrim = source.strMSwTrim;
    destination.strMSwDisp = source.strMSwDisp;
}
} // namespace

SignatureDatabase::SignatureDatabase()
    : internalCount_(static_cast<unsigned>(std::size(m_sSigList) - 1)) {}

unsigned SignatureDatabase::GetNumSigsInternal() const noexcept { return internalCount_; }
unsigned SignatureDatabase::GetNumSigsExtra() const noexcept { return static_cast<unsigned>(extra_.size()); }
unsigned SignatureDatabase::GetDBNumEntries() const noexcept { return internalCount_ + GetNumSigsExtra(); }
unsigned SignatureDatabase::DatabaseExtraGetNum() const noexcept { return GetNumSigsExtra(); }

bool SignatureDatabase::GetDBEntry(unsigned index, CompSig* entry) const {
    if (!entry || index >= GetDBNumEntries()) return false;
    if (index < internalCount_) {
        const auto& row = m_sSigList[index];
        entry->eEditor = row.eEditor;
        entry->strXMake = kSignatureStrings[row.fields[0]];
        entry->strXModel = kSignatureStrings[row.fields[1]];
        entry->strUmQual = kSignatureStrings[row.fields[2]];
        entry->strCSig = kSignatureStrings[row.fields[3]];
        entry->strCSigRot = kSignatureStrings[row.fields[4]];
        entry->strXSubsamp = kSignatureStrings[row.fields[5]];
        entry->strMSwTrim = kSignatureStrings[row.fields[6]];
        entry->strMSwDisp = kSignatureStrings[row.fields[7]];
    } else Fields(*entry, extra_[index - internalCount_]);
    return true;
}

unsigned SignatureDatabase::IsDBEntryUser(unsigned index) const noexcept {
    return index >= internalCount_ && index < GetDBNumEntries();
}

CompSig SignatureDatabase::DatabaseExtraGet(unsigned index) const {
    return index < extra_.size() ? extra_[index] : CompSig{};
}

bool SignatureDatabase::SetEntryValid(unsigned index, bool valid) noexcept {
    if (index >= extra_.size()) return false;
    extra_[index].bValid = valid;
    return true;
}

void SignatureDatabase::DatabaseExtraClean() noexcept { extra_.clear(); }

bool SignatureDatabase::SearchSignatureExactInternal(std::wstring_view make,
    std::wstring_view model, std::wstring_view signature) const {
    make = CText(make); model = CText(model); signature = CText(signature);
    const auto equalsLiteral = [](std::wstring_view text, const wchar_t* literal) noexcept {
        if (text.empty()) return *literal == L'\0';
        // CText has removed embedded NULs. A successful bounded comparison
        // therefore reaches text.size() in the literal before testing its end.
        return std::wcsncmp(text.data(), literal, text.size()) == 0 &&
               literal[text.size()] == L'\0';
    };
    unsigned lastMake = 0x10000u, lastModel = 0x10000u;
    bool makeMatch = false, modelMatch = false;
    for (unsigned i = 0; i < internalCount_; ++i) {
        const auto& row = m_sSigList[i];
        const unsigned makeIndex = row.fields[0];
        if (makeIndex != lastMake) {
            lastMake = makeIndex;
            makeMatch = equalsLiteral(make, kSignatureStrings[makeIndex]);
        }
        if (!makeMatch) continue;
        const unsigned modelIndex = row.fields[1];
        if (modelIndex != lastModel) {
            lastModel = modelIndex;
            modelMatch = equalsLiteral(model, kSignatureStrings[modelIndex]);
        }
        if (modelMatch && (equalsLiteral(signature, kSignatureStrings[row.fields[3]]) ||
                          equalsLiteral(signature, kSignatureStrings[row.fields[4]]))) return true;
    }
    return false;
}

bool SignatureDatabase::SearchCom(std::wstring_view comment) const {
    comment = CText(comment);
    if (comment.empty()) return false;
    for (std::size_t i = 0; i + 1 < std::size(m_sXComSwList); ++i)
        if (comment.find(m_sXComSwList[i]) != std::wstring_view::npos) return true;
    return false;
}

bool SignatureDatabase::LookupExcMmNoMkr(std::wstring_view make, std::wstring_view model) const {
    make = CText(make); model = CText(model);
    if (make.empty()) return false;
    for (std::size_t i = 0; i + 1 < std::size(m_sExcMmNoMkrList); ++i) {
        const auto& row = m_sExcMmNoMkrList[i];
        if (std::wstring_view(row.strXMake) != make) continue;
        const std::wstring_view pattern(row.strXModel);
        const auto star = pattern.find(L'*');
        const auto prefix = pattern.substr(0, star);
        // The old no-star case also used prefix comparison, not equality.
        if (model.size() >= prefix.size() && model.substr(0, prefix.size()) == prefix) return true;
    }
    return false;
}

bool SignatureDatabase::LookupExcMmIsEdit(std::wstring_view make, std::wstring_view model) const {
    make = CText(make); model = CText(model);
    if (make.empty()) return false;
    for (std::size_t i = 0; i + 1 < std::size(m_sExcMmIsEditList); ++i) {
        const auto& row = m_sExcMmIsEditList[i];
        if (std::wstring_view(row.strXMake) == make &&
            (!*row.strXModel || std::wstring_view(row.strXModel) == model)) return true;
    }
    return false;
}

unsigned SignatureDatabase::GetIjgNum() const noexcept {
    return static_cast<unsigned>(std::size(m_sSwIjgList) - 1);
}
const wchar_t* SignatureDatabase::GetIjgEntry(unsigned index) const noexcept {
    return index < GetIjgNum() ? m_sSwIjgList[index] : nullptr;
}

SignatureResult SignatureDatabase::LoadLegacy(std::span<const std::uint8_t> bytes,
                                               const SignatureAnsiDecoder& decodeAnsiByte) {
    SignatureResult result;
    if (bytes.size() > MaximumFileBytes) { result.status = SignatureStatus::byte_limit; return result; }
    std::wstring magic;
    LegacyReader unicodeProbe(bytes, true, decodeAnsiByte);
    const bool unicode = unicodeProbe.Text(magic) && magic == L"JPEGsnoop";
    if (!unicode) {
        LegacyReader ansiProbe(bytes, false, decodeAnsiByte);
        if (!ansiProbe.Text(magic) || magic != L"JPEGsnoop") {
            result.status = SignatureStatus::invalid_header;
            return result;
        }
    }
    LegacyReader input(bytes, unicode, decodeAnsiByte);
    (void)input.Text(magic);
    const auto finish = [&](SignatureStatus status) {
        result.status = status;
        result.unicode = unicode;
        result.consumed = input.offset;
        result.ignoredHighTextBytes = input.highText;
        result.ignoredHighCountBytes = input.highCount;
        return result;
    };
    std::wstring version;
    if (!input.Text(version)) return finish(input.error);
    if (version == L"01") result.version = 1;
    else if (version == L"02") result.version = 2;
    else if (version == L"03") result.version = 3;
    else return finish(SignatureStatus::unsupported_version);

    std::vector<CompSig> loaded;
    bool complete = false;
    while (!complete) {
        std::wstring section;
        if (!input.Text(section)) return finish(input.error);
        if (section == L"*Z*") { complete = true; break; }
        if (section != L"*DB*") return finish(SignatureStatus::invalid_section);
        unsigned count = 0;
        if (!input.Count(count)) return finish(input.error);
        for (unsigned i = 0; i < count; ++i) {
            CompSig entry;
            std::wstring editor;
            if (!input.Text(entry.strXMake) || !input.Text(entry.strXModel) ||
                !input.Text(editor) || !input.Text(entry.strUmQual) || !input.Text(entry.strCSig))
                return finish(input.error);
            if (!Editor(editor, entry.eEditor)) return finish(SignatureStatus::invalid_editor);
            if (result.version != 1 && !input.Text(entry.strCSigRot)) return finish(input.error);
            if (!input.Text(entry.strXSubsamp) || !input.Text(entry.strMSwTrim) || !input.Text(entry.strMSwDisp))
                return finish(input.error);
            if (SearchSignatureExactInternal(entry.strXMake, entry.strXModel, entry.strCSig)) {
                ++result.trimmed;
                continue;
            }
            if (loaded.size() >= MaximumExtraEntries) return finish(SignatureStatus::entry_limit);
            entry.bValid = true;
            loaded.push_back(std::move(entry));
        }
    }
    result.entries = static_cast<unsigned>(loaded.size());
    result.trailingBytes = bytes.size() - input.offset;
    result.needsRewrite = result.trimmed != 0 || result.version != 3;
    extra_.swap(loaded);
    return finish(SignatureStatus::ok);
}

SignatureEncoding SignatureDatabase::EncodeLegacy() const {
    SignatureEncoding encoded;
    auto& result = encoded.result;
    result.version = 3;
    result.unicode = true;
    for (const auto& entry : extra_) if (entry.bValid) ++result.entries;
    LegacyWriter output;
    const auto fail = [&] {
        result.status = output.invalidText ? SignatureStatus::invalid_text : SignatureStatus::byte_limit;
        return encoded;
    };
    if (!output.Text(L"JPEGsnoop") || !output.Text(L"03") || !output.Text(L"*DB*") ||
        !output.Count(result.entries)) return fail();
    for (const auto& entry : extra_) {
        if (!entry.bValid) continue;
        if (!output.Text(entry.strXMake) || !output.Text(entry.strXModel) ||
            !output.Text(std::to_wstring(static_cast<unsigned>(entry.eEditor))) ||
            !output.Text(entry.strUmQual) || !output.Text(entry.strCSig) ||
            !output.Text(entry.strCSigRot) || !output.Text(entry.strXSubsamp) ||
            !output.Text(entry.strMSwTrim) || !output.Text(entry.strMSwDisp)) return fail();
    }
    if (!output.Text(L"*Z*")) return fail();
    result.consumed = output.output.size();
    result.lossyOnLegacyRead = output.lossy;
    encoded.bytes = std::move(output.output);
    return encoded;
}

SignatureResult SignatureDatabase::Store(const SignaturePersistence& persistence) const {
    auto encoded = EncodeLegacy();
    if (!encoded.result.ok()) return encoded.result;
    if (!persistence.commit) encoded.result.status = SignatureStatus::storage_unavailable;
    else if (!persistence.commit(encoded.bytes)) encoded.result.status = SignatureStatus::write_failed;
    else encoded.result.writes = 1;
    return encoded.result;
}

SignatureResult SignatureDatabase::Load(const SignaturePersistence& persistence) {
    if (!persistence.read) {
        SignatureResult unavailable;
        unavailable.status = SignatureStatus::storage_unavailable;
        return unavailable;
    }
    const auto source = persistence.read(MaximumFileBytes + 1);
    if (source.status == SignatureReadStatus::missing) {
        auto result = Store(persistence);
        result.createdMissing = result.ok();
        return result;
    }
    if (source.status != SignatureReadStatus::found) {
        SignatureResult failed;
        failed.status = SignatureStatus::read_failed;
        return failed;
    }
    auto result = LoadLegacy(source.bytes, persistence.decodeAnsiByte);
    if (!result.ok()) return result;
    const auto rewrite = [&] {
        const auto stored = Store(persistence);
        result.writes += stored.writes;
        result.lossyOnLegacyRead = result.lossyOnLegacyRead || stored.lossyOnLegacyRead;
        if (!stored.ok()) result.status = stored.status;
        return stored.ok();
    };
    // Preserve valid legacy action ordering: trim rewrite precedes old-version
    // backup/upgrade. Missing/failed callbacks are explicit failures, not silent
    // success; malformed input never reaches a writer.
    if (result.trimmed && !rewrite()) return result;
    if (result.version != 3) {
        if (!persistence.backup) { result.status = SignatureStatus::storage_unavailable; return result; }
        if (!persistence.backup()) { result.status = SignatureStatus::backup_failed; return result; }
        result.backupTaken = true;
        if (!rewrite()) return result;
    }
    return result;
}

SignatureResult SignatureDatabase::Submit(const SignatureSubmission& submission,
                                           const SignaturePersistence& persistence) {
    if (extra_.size() >= MaximumExtraEntries) {
        SignatureResult full;
        full.status = SignatureStatus::entry_limit;
        full.entries = GetNumSigsExtra();
        return full;
    }
    CompSig entry;
    entry.bValid = true;
    entry.strXMake = submission.exifMake;
    entry.strXModel = submission.exifModel;
    entry.strUmQual = submission.quality;
    entry.strCSig = submission.signature;
    entry.strCSigRot = submission.rotatedSignature;
    entry.strXSubsamp = submission.subsampling;
    if (submission.userSource == ENUM_SOURCE_CAM) {
        entry.eEditor = ENUM_EDITOR_CAM;
    } else {
        entry.strMSwDisp = submission.userSoftware;
        if (submission.userSource == ENUM_SOURCE_SW) {
            entry.eEditor = ENUM_EDITOR_SW;
            entry.strXMake.clear();
            entry.strXModel.clear();
        } else entry.eEditor = ENUM_EDITOR_UNSURE;
    }
    extra_.push_back(std::move(entry));
    return Store(persistence);
}

} // namespace jpegsnoop::forensic
