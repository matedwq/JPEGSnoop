// JPEGsnoop native signature database. GPL-2.0-or-later.
// Derived from DbSigs, Copyright (C) 2017 Calvin Hass.
#pragma once

#include "Definitions.h"
#include <cstddef>
#include <cstdint>
#include <functional>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace jpegsnoop::forensic {

struct CompExcMm {
    const wchar_t* strXMake;
    const wchar_t* strXModel;
};

struct CompSigIndex {
    teEditor eEditor;
    unsigned short fields[8];
};
static_assert(sizeof(CompSigIndex) == 20, "Compact signature row layout");

struct CompSig {
    bool bValid = false;
    teEditor eEditor = ENUM_EDITOR_UNSET;
    std::wstring strXMake, strXModel, strUmQual, strCSig, strCSigRot;
    std::wstring strXSubsamp, strMSwTrim, strMSwDisp;
};

struct SignatureSubmission {
    std::wstring exifMake, exifModel, quality, signature, rotatedSignature, subsampling;
    teSource userSource = ENUM_SOURCE_UNSET;
    std::wstring userSoftware;
};

enum class SignatureStatus {
    ok, storage_unavailable, read_failed, write_failed, backup_failed,
    invalid_header, unsupported_version, truncated, invalid_section,
    invalid_editor, unsupported_ansi, invalid_text, byte_limit, entry_limit
};

enum class SignatureReadStatus { found, missing, failed };
struct SignatureRead {
    SignatureReadStatus status = SignatureReadStatus::failed;
    std::vector<std::uint8_t> bytes;
};

// Legacy SBCS CString += char used the host code page one byte at a time.
// ASCII needs no callback. A non-ASCII SBCS byte requires an explicit host
// decoder rather than silently choosing a new encoding. UTF-16 legacy import
// directly widens each low byte, including values above ASCII, like DbSigs.
using SignatureAnsiDecoder = std::function<std::wstring(std::uint8_t)>;

struct SignaturePersistence {
    // read must honor the supplied byte bound, reporting failed on I/O errors.
    std::function<SignatureRead(std::size_t)> read;
    // commit receives a fully encoded file. The host owns its path and atomic
    // replacement policy; this core never opens or truncates a destination.
    std::function<bool(std::span<const std::uint8_t>)> commit;
    std::function<bool()> backup;
    SignatureAnsiDecoder decodeAnsiByte;
};

struct SignatureResult {
    SignatureStatus status = SignatureStatus::ok;
    unsigned version = 0;
    unsigned entries = 0;
    unsigned trimmed = 0;
    std::size_t consumed = 0;
    std::size_t trailingBytes = 0;
    bool unicode = false;
    bool ignoredHighTextBytes = false;
    bool ignoredHighCountBytes = false;
    bool lossyOnLegacyRead = false;
    bool needsRewrite = false;
    bool createdMissing = false;
    bool backupTaken = false;
    unsigned writes = 0;
    bool ok() const noexcept { return status == SignatureStatus::ok; }
};

struct SignatureEncoding {
    SignatureResult result;
    std::vector<std::uint8_t> bytes;
};

// Querying a const, fully loaded instance is independent of the frontend and
// may be shared by analysis workers. Load/Submit/management mutations belong
// to its owner while no worker borrows it; this is not a global singleton.
class SignatureDatabase final {
public:
    static constexpr unsigned MaximumExtraEntries = 300;
    static constexpr std::size_t MaximumFileBytes = 131072;
    SignatureDatabase();

    unsigned GetNumSigsInternal() const noexcept;
    unsigned GetNumSigsExtra() const noexcept;
    unsigned GetDBNumEntries() const noexcept;
    bool GetDBEntry(unsigned index, CompSig* entry) const;
    unsigned IsDBEntryUser(unsigned index) const noexcept;
    unsigned DatabaseExtraGetNum() const noexcept;
    CompSig DatabaseExtraGet(unsigned index) const;
    bool SetEntryValid(unsigned index, bool valid) noexcept;
    void DatabaseExtraClean() noexcept;

    bool SearchSignatureExactInternal(std::wstring_view make, std::wstring_view model,
                                      std::wstring_view signature) const;
    bool SearchCom(std::wstring_view comment) const;
    bool LookupExcMmNoMkr(std::wstring_view make, std::wstring_view model) const;
    bool LookupExcMmIsEdit(std::wstring_view make, std::wstring_view model) const;
    unsigned GetIjgNum() const noexcept;
    const wchar_t* GetIjgEntry(unsigned index) const noexcept;

    // Valid old versions 01/02/03 preserve low-byte WCHAR reads and the count
    // reader's byte-zero/advance-four behavior. Flags expose those quirks.
    // Malformed/bounded failures do not replace the current entries or write.
    SignatureResult LoadLegacy(std::span<const std::uint8_t> bytes,
                               const SignatureAnsiDecoder& decodeAnsiByte = {});
    // Exact old 03 UTF-16LE strings + LE32 count, no BOM. Marked entries are
    // omitted. More than 255 valid rows still serialize (old limit is 300), but
    // lossyOnLegacyRead explicitly exposes the old count reader incompatibility.
    SignatureEncoding EncodeLegacy() const;
    SignatureResult Load(const SignaturePersistence& persistence);
    SignatureResult Store(const SignaturePersistence& persistence) const;
    // Like the old immediate-add path, a persistence failure retains the new
    // in-memory entry and returns that failure explicitly to the frontend.
    SignatureResult Submit(const SignatureSubmission& submission,
                           const SignaturePersistence& persistence);

private:
    std::vector<CompSig> extra_;
    unsigned internalCount_ = 0;
    static const CompSigIndex m_sSigList[];
    static const CompExcMm m_sExcMmNoMkrList[];
    static const CompExcMm m_sExcMmIsEditList[];
    static const wchar_t* const m_sSwIjgList[];
    static const wchar_t* const m_sXComSwList[];
};

} // namespace jpegsnoop::forensic
