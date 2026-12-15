// Actual frozen MFC database / native database contract runner.
// GPL-2.0-or-later. Files are confined to the caller-created test directory.
#ifdef P34_DB_LEGACY
#include "stdafx.h"
#include "DbSigs.h"
// Preserve real CString/CFile behavior. Only the GUI notification destination
// is replaced so old-format upgrade notices cannot block a console oracle.
class DatabaseTestApplication final : public CWinApp {
public:
    int DoMessageBox(LPCTSTR, UINT, UINT) override { return IDOK; }
};
DatabaseTestApplication gP34DatabaseApplication;
#else
#include "../source/native_forensic/SignatureDatabase.h"
#endif

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

namespace {
namespace fs = std::filesystem;
using Bytes = std::vector<std::uint8_t>;
#ifdef P34_DB_LEGACY
using Database = CDbSigs;
using Row = CompSig;
using Source = teSource;
CString Text(std::wstring_view value) { return CString(value.data(), static_cast<int>(value.size())); }
#else
namespace db = jpegsnoop::forensic;
using Database = db::SignatureDatabase;
using Row = db::CompSig;
using Source = db::teSource;
std::wstring_view Text(std::wstring_view value) { return value; }
#endif

void Require(bool value, const char* message) { if (!value) throw std::runtime_error(message); }
void Pass(const char* name) { std::cout << "PASS " << name << '\n'; }

#ifdef P34_DB_LEGACY
std::wstring WidePath(const fs::path& path) {
#ifdef _WIN32
    return path.wstring();
#else
    const auto value = path.string();
    return {value.begin(), value.end()};
#endif
}
#endif

Bytes ReadFile(const fs::path& path, std::size_t limit = 4 * 1024 * 1024) {
    std::ifstream file(path, std::ios::binary);
    Require(static_cast<bool>(file), "open fixture");
    const auto size = fs::file_size(path);
    Require(size <= limit, "fixture byte bound");
    Bytes value(static_cast<std::size_t>(size));
    file.read(reinterpret_cast<char*>(value.data()), static_cast<std::streamsize>(value.size()));
    Require(static_cast<bool>(file), "read fixture");
    return value;
}
void WriteFile(const fs::path& path, std::span<const std::uint8_t> bytes) {
    std::ofstream file(path, std::ios::binary | std::ios::trunc);
    file.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    file.close();
    Require(static_cast<bool>(file), "write owned fixture");
}

std::wstring Wide(const auto& value) {
#ifdef P34_DB_LEGACY
    return {value.GetString(), static_cast<std::size_t>(value.GetLength())};
#else
    return value;
#endif
}

class Records {
public:
    static void Le(Bytes& out, std::uint64_t value, unsigned count) {
        for (unsigned i = 0; i < count; ++i) out.push_back(static_cast<std::uint8_t>(value >> (8 * i)));
    }
    static void String(Bytes& out, std::wstring_view value) {
        Bytes units;
        for (const auto unit : value) {
            const auto code = static_cast<std::uint32_t>(unit);
            Require(code <= 0x10ffff, "UTF-16 record scalar or unit");
            if (code <= 65535) Le(units, code, 2);
            else {
                const auto scalar = code - 0x10000;
                Le(units, 0xd800 + (scalar >> 10), 2);
                Le(units, 0xdc00 + (scalar & 1023), 2);
            }
        }
        Le(out, units.size() / 2, 4);
        out.insert(out.end(), units.begin(), units.end());
    }
    void Add(std::string_view key, std::span<const std::uint8_t> raw) {
        Require(key.size() < 128 && raw.size() < 1000000, "record bounds");
        Le(data_, key.size(), 4); data_.insert(data_.end(), key.begin(), key.end());
        Le(data_, raw.size(), 4); data_.insert(data_.end(), raw.begin(), raw.end()); ++count_;
    }
    void Numbers(std::string_view key, std::initializer_list<std::uint64_t> values) {
        Bytes raw;
        for (const auto value : values) Le(raw, value, 8);
        Add(key, raw);
    }
    void TextValue(std::string_view key, std::wstring_view value) {
        Bytes raw; String(raw, value); Add(key, raw);
    }
    void Entry(std::string_view key, const Row& row) {
        Bytes raw;
        Le(raw, row.bValid, 4); Le(raw, static_cast<unsigned>(row.eEditor), 4);
        for (const auto& text : {Wide(row.strXMake), Wide(row.strXModel), Wide(row.strUmQual),
             Wide(row.strCSig), Wide(row.strCSigRot), Wide(row.strXSubsamp), Wide(row.strMSwTrim), Wide(row.strMSwDisp)})
            String(raw, text);
        Add(key, raw);
    }
    void Write(const fs::path& path) const {
        Bytes raw{'P','3','4','S','I','G','0','1'};
        Le(raw, count_, 4); raw.insert(raw.end(), data_.begin(), data_.end());
        WriteFile(path, raw);
    }
private:
    Bytes data_;
    unsigned count_ = 0;
};

struct Submission {
    std::wstring make = L"fixture make", model = L"fixture model", quality = L"Q90-local";
    std::wstring signature = L"013BA18D5561625796E986FDBC09F846";
    std::wstring rotated = L"01AC57E12793DFA7C46C704625C5AF0F";
    std::wstring subsampling = L"1x1", software = L"P123F Local Test";
    unsigned source = 2;
};

class Model {
public:
    explicit Model(const fs::path& folder) : folder_(folder) {
        fs::create_directories(folder_);
#ifdef P34_DB_LEGACY
        database.SetDbDir(Text(WidePath(folder_)));
        database.SetFirstRun(true);
#endif
    }
    fs::path File() const { return folder_ / "JPEGsnoop_db.dat"; }
    fs::path Backup() const { return folder_ / "JPEGsnoop_db.dat.bak"; }
    void Load() {
#ifdef P34_DB_LEGACY
        database.DatabaseExtraLoad();
#else
        Require(database.Load(Persistence()).ok(), "native valid load");
#endif
    }
    void Store() {
#ifdef P34_DB_LEGACY
        database.DatabaseExtraStore();
#else
        Require(database.Store(Persistence()).ok(), "native valid store");
#endif
    }
    void Clean() {
        database.DatabaseExtraClean();
#ifndef P34_DB_LEGACY
        // Native mutations have no hidden path: the owning frontend performs
        // the original clear-and-persist action through its explicit host.
        Store();
#endif
    }
    bool Submit(const Submission& value) {
#ifdef P34_DB_LEGACY
        const auto before = database.GetNumSigsExtra();
        database.DatabaseExtraAdd(Text(value.make), Text(value.model), Text(value.quality),
            Text(value.signature), Text(value.rotated), Text(value.subsampling),
            static_cast<Source>(value.source), Text(value.software));
        return database.GetNumSigsExtra() == before + 1;
#else
        return database.Submit({value.make, value.model, value.quality, value.signature,
            value.rotated, value.subsampling, static_cast<Source>(value.source), value.software},
            Persistence()).ok();
#endif
    }
    void Dump(std::string_view prefix, Records& output) {
        const std::string key(prefix);
        output.Numbers(key + "_counts", {database.GetNumSigsExtra(), database.GetDBNumEntries()});
        for (unsigned i = 0; i < database.GetNumSigsExtra(); ++i) {
            Row query{};
            Require(database.GetDBEntry(database.GetNumSigsInternal() + i, &query), "user query");
            output.Entry(key + "_query_" + std::to_string(i), query);
            output.Entry(key + "_extra_" + std::to_string(i), database.DatabaseExtraGet(i));
            output.Numbers(key + "_user_" + std::to_string(i), {
                database.IsDBEntryUser(database.GetNumSigsInternal() + i)});
        }
    }
    Database database;
private:
    fs::path folder_;
#ifndef P34_DB_LEGACY
    db::SignaturePersistence Persistence() {
        db::SignaturePersistence host;
        host.read = [this](std::size_t bound) {
            if (!fs::exists(File())) return db::SignatureRead{db::SignatureReadStatus::missing, {}};
            auto bytes = ReadFile(File());
            if (bytes.size() > bound) bytes.resize(bound);
            return db::SignatureRead{db::SignatureReadStatus::found, std::move(bytes)};
        };
        host.commit = [this](std::span<const std::uint8_t> bytes) {
            WriteFile(File(), bytes); return true;
        };
        host.backup = [this] {
            return fs::copy_file(File(), Backup(), fs::copy_options::overwrite_existing);
        };
        return host;
    }
#endif
};

void Common(const fs::path& fixtures, const fs::path& out) {
    Require(!fs::exists(out), "output must be absent");
    fs::create_directories(out);
    Records records;
    Model table(out / "table");
    const auto count = table.database.GetNumSigsInternal();
    Require(count == 3347, "qualified table count");
    records.Numbers("builtin_counts", {count, table.database.GetNumSigsExtra(),
        table.database.GetDBNumEntries(), table.database.GetIjgNum()});
    Bytes matches;
    for (unsigned i = 0; i < count; ++i) {
        Row row{};
        Require(table.database.GetDBEntry(i, &row), "table row");
        records.Entry("table_" + std::to_string(i), row);
        matches.push_back(table.database.SearchSignatureExactInternal(row.strXMake, row.strXModel, row.strCSig) ? 1 : 0);
        matches.push_back(table.database.SearchSignatureExactInternal(row.strXMake, row.strXModel, row.strCSigRot) ? 1 : 0);
        Require(!table.database.IsDBEntryUser(i), "internal row classification");
    }
    records.Add("all_normal_rotated_lookups", matches);
    for (unsigned i = 0; i < table.database.GetIjgNum(); ++i)
        records.TextValue("ijg_" + std::to_string(i), table.database.GetIjgEntry(i));
    records.Numbers("exception_queries", {
        table.database.LookupExcMmNoMkr(Text(L"Apple"), Text(L"iPhone 14 Pro")),
        table.database.LookupExcMmNoMkr(Text(L"apple"), Text(L"iPhone")),
        table.database.LookupExcMmNoMkr(Text(L"???"), Text(L"Treo 650")),
        table.database.LookupExcMmNoMkr(Text(L"???"), Text(L"Other")),
        table.database.LookupExcMmNoMkr(Text(L"MOTOROLA"), Text(L"anything")),
        table.database.LookupExcMmNoMkr(Text(L""), Text(L"iPhone")),
        table.database.LookupExcMmIsEdit(Text(L"Noritsu"), Text(L"anything")),
        table.database.LookupExcMmIsEdit(Text(L"Mercury Peripherals Inc."), Text(L"DigitalCam Pro")),
        table.database.LookupExcMmIsEdit(Text(L"Mercury Peripherals Inc."), Text(L"DigitalCam Pro 2")),
        table.database.SearchCom(Text(L"prefix Photoshop suffix")),
        table.database.SearchCom(Text(L"photoshop")), table.database.SearchCom(Text(L""))});
    const std::wstring nulComment(L"prefix\0Photoshop", 16);
    records.Numbers("embedded_nul_comment", {table.database.SearchCom(Text(nulComment))});

    for (const auto* name : {"empty03", "v01_ansi", "v02_ansi", "v03_ansi", "v01_unicode",
        "low_byte_unicode", "low_byte_count", "newline_terminated", "trim_normal", "trim_rotated",
        "trim_then_upgrade", "trailing_bytes", "multiple_sections"}) {
        Model model(out / name);
        fs::copy_file(fixtures / (std::string(name) + ".dat"), model.File());
        model.Load();
        model.Dump(name, records);
        records.Add(std::string(name) + "_loaded_file", ReadFile(model.File()));
        const bool backup = fs::exists(model.Backup());
        records.Numbers(std::string(name) + "_backup_exists", {backup});
        if (backup) records.Add(std::string(name) + "_backup", ReadFile(model.Backup()));
        model.Store();
        records.Add(std::string(name) + "_stored_file", ReadFile(model.File()));
    }
    Model immediate(out / "db001");
    immediate.Load(); // missing source creates the exact empty 03 database
    records.Add("missing_created", ReadFile(immediate.File()));
    Submission software;
    Require(immediate.Submit(software), "DB001 immediate add");
    immediate.Dump("db001_added", records);
    records.Add("db001_added_file", ReadFile(immediate.File()));
    immediate.Load();
    immediate.Dump("db001_restarted", records);
    records.Add("db001_restarted_file", ReadFile(immediate.File()));
    immediate.database.SetEntryValid(0, false);
    immediate.Store();
    records.Add("db001_deleted_file", ReadFile(immediate.File()));
    immediate.Load();
    immediate.Dump("db001_deleted", records);

    Model origins(out / "source_mapping");
    Submission camera;
    camera.source = 1; camera.make = L"P34 Camera"; camera.model = L"Model 1";
    Require(origins.Submit(camera), "camera source");
    Submission unknown;
    unknown.source = 0; unknown.make = L"P34 Unknown"; unknown.model = L"Model 2";
    Require(origins.Submit(unknown), "unset source");
    origins.Dump("source_mapping", records);
    records.Add("source_mapping_file", ReadFile(origins.File()));

    Model unicode(out / "unicode_submission");
    Submission wide;
    wide.software = L"\u0416\U0001f5bc";
    Require(unicode.Submit(wide), "full UTF-16 immediate add");
    unicode.Dump("unicode_added", records);
    records.Add("unicode_added_file", ReadFile(unicode.File()));
    unicode.Load();
    unicode.Dump("unicode_restarted", records);
    records.Add("unicode_restarted_file", ReadFile(unicode.File()));
    unicode.Store();
    records.Add("unicode_rewritten_file", ReadFile(unicode.File()));

    Model maximum(out / "maximum");
    for (unsigned i = 0; i < 300; ++i) {
        Submission entry;
        entry.source = 1;
        entry.make = L"P34 Limit";
        entry.model = std::to_wstring(i);
        entry.quality = L"q";
        entry.signature = L"normal";
        entry.rotated = L"rotated";
        entry.subsampling = L"1x1";
        Require(maximum.Submit(entry), "300 valid rows");
    }
    const auto before = ReadFile(maximum.File());
    records.Numbers("maximum_300", {maximum.database.GetNumSigsExtra(), maximum.Submit(software),
                                   maximum.database.GetNumSigsExtra()});
    Require(ReadFile(maximum.File()) == before, "rejected add did not write");
    records.Add("maximum_300_file", before);
    maximum.Clean();
    records.Numbers("clean_count", {maximum.database.GetNumSigsExtra()});
    records.Add("clean_file", ReadFile(maximum.File()));
    records.Write(out / "records.bin");
    Pass("signature_database_common");
}

#ifndef P34_DB_LEGACY
db::SignatureSubmission SubmitValue() {
    const Submission value;
    return {value.make, value.model, value.quality, value.signature, value.rotated,
            value.subsampling, static_cast<Source>(value.source), value.software};
}

void NativeOnly(const fs::path& fixtures) {
    const auto valid = ReadFile(fixtures / "db001_expected.dat");
    Database database;
    Require(database.LoadLegacy(valid).ok(), "baseline native load");
    Require(database.GetNumSigsExtra() == 1, "one baseline user");
    for (std::size_t length = 0; length < valid.size(); ++length) {
        const auto result = database.LoadLegacy(std::span<const std::uint8_t>(valid).first(length));
        Require(!result.ok() && database.GetNumSigsExtra() == 1, "prefix rejected without replacement");
    }
    Pass("all_db001_prefixes_bounded_and_transactional");
    const auto lowText = database.LoadLegacy(ReadFile(fixtures / "low_byte_unicode.dat"));
    Require(lowText.ok() && lowText.ignoredHighTextBytes && !lowText.needsRewrite,
            "intentional low-byte WCHAR semantics");
    const auto lowCount = database.LoadLegacy(ReadFile(fixtures / "low_byte_count.dat"));
    Require(lowCount.ok() && lowCount.ignoredHighCountBytes && lowCount.entries == 1,
            "intentional byte-zero count semantics");
    const auto trailing = database.LoadLegacy(ReadFile(fixtures / "trailing_bytes.dat"));
    Require(trailing.ok() && trailing.trailingBytes == 5, "legacy trailing bytes");
    Pass("reported_legacy_encoding_and_count_quirks");

    const auto ansi = ReadFile(fixtures / "nonascii_sbcs.dat");
    Require(database.LoadLegacy(ansi).status == db::SignatureStatus::unsupported_ansi,
            "no invented default ANSI codepage");
    unsigned decoded = 0;
    const auto mapped = database.LoadLegacy(ansi, [&](std::uint8_t value) {
        ++decoded; Require(value == 0xe9, "exact ANSI byte"); return std::wstring(L"X");
    });
    Require(mapped.ok() && decoded == 1 && database.DatabaseExtraGet(0).strXMake == L"P34 X",
            "explicit byte decoder used");
    Pass("explicit_nonascii_sbcs_boundary");

    const auto unknownVersion = database.LoadLegacy(ReadFile(fixtures / "unsupported_version.dat"));
    Require(unknownVersion.status == db::SignatureStatus::unsupported_version, "version classified");
    Require(database.LoadLegacy(ReadFile(fixtures / "invalid_editor.dat")).status ==
            db::SignatureStatus::invalid_editor, "invalid enum rejected");
    Require(database.LoadLegacy(ReadFile(fixtures / "too_many_sections.dat")).status ==
            db::SignatureStatus::entry_limit, "multiple sections limited to 300 accepted entries");
    Bytes oversized(Database::MaximumFileBytes + 1);
    Require(database.LoadLegacy(oversized).status == db::SignatureStatus::byte_limit,
            "byte limit enforced before parsing");
    Require(database.GetNumSigsExtra() == 1, "invalid sources preserve current table");
    Pass("malformed_editor_version_and_resource_limits");

    Bytes persisted;
    std::vector<unsigned> actions;
    db::SignaturePersistence store;
    store.commit = [&](std::span<const std::uint8_t> value) {
        persisted.assign(value.begin(), value.end()); actions.push_back(1); return true;
    };
    Database add;
    Require(add.Submit(SubmitValue(), store).ok() && persisted == valid, "DB001 exact immediate write");
    const Database& readOnly = add;
    Row untouched;
    untouched.strXMake = L"sentinel";
    Require(!readOnly.GetDBEntry(readOnly.GetDBNumEntries(), &untouched) &&
        untouched.strXMake == L"sentinel" && !readOnly.GetDBEntry(0, nullptr), "safe invalid queries");
    Require(!add.SetEntryValid(99, false) && !readOnly.GetIjgEntry(99), "safe invalid indices");
    Require(readOnly.DatabaseExtraGet(99).bValid == false, "invalid extra defaults");
    Pass("immediate_persistence_and_const_query_bounds");

    const auto source = ReadFile(fixtures / "trim_then_upgrade.dat");
    Bytes current(source), backup;
    actions.clear();
    store.read = [&](std::size_t bound) {
        Require(bound == Database::MaximumFileBytes + 1, "bounded persistence request");
        return db::SignatureRead{db::SignatureReadStatus::found, current};
    };
    store.commit = [&](std::span<const std::uint8_t> value) {
        actions.push_back(1); current.assign(value.begin(), value.end()); return true;
    };
    store.backup = [&] { actions.push_back(2); backup = current; return true; };
    const auto upgraded = add.Load(store);
    Require(upgraded.ok() && upgraded.trimmed == 1 && upgraded.writes == 2 && upgraded.backupTaken &&
        actions == std::vector<unsigned>{1, 2, 1} && backup == current && current != source,
        "original valid trim-before-backup order");
    Pass("legacy_upgrade_trim_backup_order");

    unsigned writes = 0;
    store.read = [&](std::size_t) { return db::SignatureRead{db::SignatureReadStatus::found, Bytes{1,2,3}}; };
    store.commit = [&](std::span<const std::uint8_t>) { ++writes; return true; };
    Require(!add.Load(store).ok() && writes == 0, "malformed input never rewrites");
    store.read = [](std::size_t) { return db::SignatureRead{db::SignatureReadStatus::failed, {}}; };
    Require(add.Load(store).status == db::SignatureStatus::read_failed && writes == 0, "read failure never rewrites");
    db::SignaturePersistence absent;
    Require(add.Load(absent).status == db::SignatureStatus::storage_unavailable &&
        add.Store(absent).status == db::SignatureStatus::storage_unavailable, "absent host boundary");
    store.commit = [](std::span<const std::uint8_t>) { return false; };
    Database failedWrite;
    Require(failedWrite.Submit(SubmitValue(), store).status == db::SignatureStatus::write_failed &&
        failedWrite.GetNumSigsExtra() == 1, "failed commit retains old immediate-add memory behavior");
    Pass("explicit_io_failures_and_no_malformed_rewrite");

    Database full;
    store.commit = [](std::span<const std::uint8_t>) { return true; };
    for (unsigned i = 0; i < 300; ++i) {
        const auto result = full.Submit(SubmitValue(), store);
        Require(result.ok() && result.lossyOnLegacyRead == (i >= 255), "count warning at 256");
    }
    Require(full.Submit(SubmitValue(), store).status == db::SignatureStatus::entry_limit,
            "301 rejected");
    const auto encoded = full.EncodeLegacy();
    Require(encoded.result.ok() && encoded.result.entries == 300 && encoded.result.lossyOnLegacyRead,
            "full legacy output retained with explicit count warning");
    const auto reload = full.LoadLegacy(encoded.bytes);
    Require(!reload.ok() && reload.ignoredHighCountBytes && full.GetNumSigsExtra() == 300,
            "no silent 300 to 44 truncation of current native state");
    Database tooLong;
    auto huge = SubmitValue(); huge.userSoftware.assign(70000, L'a');
    writes = 0;
    store.commit = [&](std::span<const std::uint8_t>) { ++writes; return true; };
    Require(tooLong.Submit(huge, store).status == db::SignatureStatus::byte_limit && writes == 0,
            "writer bound rejects before destination callback");
    Pass("legacy_writer_limits_without_partial_publication");

    store.commit = [](std::span<const std::uint8_t>) -> bool { throw std::runtime_error("host commit"); };
    bool propagated = false;
    try { add.Submit(SubmitValue(), store); }
    catch (const std::runtime_error& error) { propagated = std::string_view(error.what()) == "host commit"; }
    Require(propagated, "host exception visible");
    const Database immutable;
    std::atomic<bool> matched{true};
    std::array<std::thread, 4> threads;
    for (auto& worker : threads) worker = std::thread([&] {
        for (unsigned i = 0; i < 100; ++i) {
            if (!immutable.SearchSignatureExactInternal(L"???", L"Treo 680",
                    L"013BA18D5561625796E986FDBC09F846")) matched = false;
        }
    });
    for (auto& worker : threads) worker.join();
    Require(matched, "immutable parallel queries");
    Pass("borrowed_host_exceptions_and_parallel_const_queries");
    Pass("native_signature_database");
}
#endif
} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
#ifdef P34_DB_LEGACY
        Require(AfxWinInit(GetModuleHandleW(nullptr), nullptr, GetCommandLineW(), 0) != FALSE, "AfxWinInit");
#endif
        if (argc == 3) { Common(fs::path(argv[1]), fs::path(argv[2])); return 0; }
#ifndef P34_DB_LEGACY
        if (argc == 2) { NativeOnly(fs::path(argv[1])); return 0; }
#endif
        return 2;
    } catch (const std::exception& error) {
        std::cerr << "FAIL " << error.what() << '\n';
        return 1;
    }
}
