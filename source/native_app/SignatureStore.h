// Native filesystem binding for the qualified signature codec. GPL-2.0-or-later.
#pragma once
#include "../native_forensic/SignatureDatabase.h"
#include <functional>
#include <span>
#include <string>
#include <string_view>

namespace jpegsnoop::app {
class SignatureStore final {
public:
    explicit SignatureStore(std::wstring directory = {});
    void SetDirectory(std::wstring directory);
    const std::wstring& Path() const noexcept { return path_; }
    const std::wstring& BackupPath() const noexcept { return backup_; }
    forensic::SignaturePersistence Services() const;
    // Synchronous management transaction. The dialog remains open while
    // the replacement file is published and read back.
    bool ApplySelection(forensic::SignatureDatabase& database,
                        std::span<const std::uint32_t> retained) const;
    // Call while no analysis/batch worker borrows the database. The first-run
    // flag is captured from EULA state before the normal startup EULA dialog.
    forensic::SignatureResult Load(forensic::SignatureDatabase& database, bool firstRun,
        const std::function<void(std::wstring_view)>& notice = {}) const;
private:
    std::wstring path_, backup_;
};
} // namespace jpegsnoop::app
