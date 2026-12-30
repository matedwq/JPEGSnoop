// Filesystem ownership replaces CFile/CopyFile call sites, not the DB encoding.
// GPL-2.0-or-later.
#include "SignatureStore.h"
#include "NativePaths.h"
#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <utility>

namespace jpegsnoop::app {
namespace {
bool CommitDatabase(const std::wstring& wanted, std::span<const std::uint8_t> bytes) {
    if (wanted.empty()) return false;
    const auto path = safeexport::detail::NativePath(wanted);
    // A complete encoding is published with one replacement; a failed write
    // cannot truncate the user's previous signature database.
    static std::atomic<std::uint64_t> serial{0};
    std::wstring temporary;
    safeexport::detail::File file(nullptr, &std::fclose);
    for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
        temporary = path + L".writing." + std::to_wstring(ThreadIdentifier()) + L"." +
                    std::to_wstring(serial.fetch_add(1));
        int error = 0;
        file = safeexport::detail::OpenNew(temporary, error);
        if (file) break;
        if (error != EEXIST) return false;
    }
    if (!file) return false;
    safeexport::detail::TemporaryCleanup cleanup{temporary};
    cleanup.owned = true;
    bool okay = bytes.empty() || std::fwrite(bytes.data(), 1, bytes.size(), file.get()) == bytes.size();
    if (okay) okay = std::fflush(file.get()) == 0;
    if (std::fclose(file.release())) okay = false;
    if (!okay) return false;
#ifdef _WIN32
    okay = MoveFileExW(temporary.c_str(), path.c_str(),
                      MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != FALSE;
#else
    std::error_code error;
    std::filesystem::rename(FilePath(temporary), FilePath(path), error);
    okay = !error;
#endif
    if (okay) cleanup.owned = false;
    return okay;
}
}

SignatureStore::SignatureStore(std::wstring directory) { SetDirectory(std::move(directory)); }
void SignatureStore::SetDirectory(std::wstring directory) {
    if (directory.empty()) { path_.clear(); backup_.clear(); return; }
#ifdef _WIN32
    path_ = std::move(directory) + L"\\JPEGsnoop_db.dat";
#else
    path_ = std::move(directory) + L"/JPEGsnoop_db.dat";
#endif
    backup_ = path_ + L".bak";
}

forensic::SignaturePersistence SignatureStore::Services() const {
    if (path_.empty()) return {};
    forensic::SignaturePersistence services;
    services.read = [path = path_](std::size_t maximum) {
        forensic::SignatureRead result;
        errno = 0;
        auto file = safeexport::detail::OpenRead(safeexport::detail::NativePath(path));
        if (!file) {
            result.status = errno == ENOENT ? forensic::SignatureReadStatus::missing :
                                             forensic::SignatureReadStatus::failed;
            return result;
        }
        result.bytes.resize(maximum);
        const auto read = std::fread(result.bytes.data(), 1, maximum, file.get());
        if (std::ferror(file.get())) { result.bytes.clear(); return result; }
        result.bytes.resize(read);
        result.status = forensic::SignatureReadStatus::found;
        return result;
    };
    services.commit = [path = path_](std::span<const std::uint8_t> bytes) { return CommitDatabase(path, bytes); };
    services.backup = [path = path_, backup = backup_] {
#ifdef _WIN32
        return CopyFileW(safeexport::detail::NativePath(path).c_str(),
                         safeexport::detail::NativePath(backup).c_str(), FALSE) != FALSE;
#else
        std::error_code error;
        return std::filesystem::copy_file(FilePath(path), FilePath(backup),
            std::filesystem::copy_options::overwrite_existing, error) && !error;
#endif
    };
    services.decodeAnsiByte = [](std::uint8_t byte) {
        const char value[]{static_cast<char>(byte), 0};
        return Wide(value);
    };
    return services;
}

bool SignatureStore::ApplySelection(forensic::SignatureDatabase& database,
                                    std::span<const std::uint32_t> retained) const {
    auto selected = database;
    for (unsigned i = 0; i < selected.DatabaseExtraGetNum(); ++i)
        selected.SetEntryValid(i, false);
    for (const auto index : retained)
        if (!selected.SetEntryValid(index, true)) return false;
    const auto services = Services();
    if (!selected.Store(services).ok()) return false;
    // Preserve the original store-then-reload semantics of the legacy codec.
    database = std::move(selected);
    return database.Load(services).ok();
}

forensic::SignatureResult SignatureStore::Load(forensic::SignatureDatabase& database, bool firstRun,
        const std::function<void(std::wstring_view)>& notice) const {
    const auto services = Services();
    auto result = database.Load(services);
    if (result.createdMissing && !firstRun && notice) {
        notice(forensic::Format(L"Couldn't find User Signature Database\n\n[%s]\n\nCreating default database", path_));
    }
    // The original owner backed up an unrecognized header and created the
    // default DB. Valid-but-truncated/unsupported content remains an explicit
    // core error; it must never be reported as a successful load.
    if (result.status == forensic::SignatureStatus::invalid_header) {
        if (notice) notice(forensic::Format(L"WARNING: User Signature Database corrupt\n[%s]\nProceeding with defaults.", path_));
        if (!services.backup || !services.backup()) {
            result.status = forensic::SignatureStatus::backup_failed;
            return result;
        }
        database.DatabaseExtraClean();
        auto stored = database.Store(services);
        stored.backupTaken = true;
        if (stored.ok() && notice) notice(forensic::Format(
            L"Created default User Signature Database. Backup of old DB in [%s]", backup_));
        return stored;
    }
    return result;
}
} // namespace jpegsnoop::app
