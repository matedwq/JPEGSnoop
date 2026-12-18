#pragma once

// Exact, bounded-memory scratch storage for recovery graph traversal.  The
// temporary format is private to this process; it is never an input format.
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <unordered_map>
#include <vector>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#else
#include <sys/types.h>
#endif

#ifndef JPEGSNOOP_TRAVERSAL_RAM_BYTES
// Per-container working-memory target, not a limit on the number of entries.
// Vector growth and transactional migration/rehash can temporarily use a small
// constant multiple of this target; their memory use never grows with the graph.
#define JPEGSNOOP_TRAVERSAL_RAM_BYTES (64u * 1024u)
#endif

namespace RecoveryTraversal {

struct StorageMetrics {
    std::uint64_t readBytes = 0;
    std::uint64_t writeBytes = 0;
    std::uint64_t rehashes = 0;
};

struct StorageActivity {
    const char* stage;
    std::uint64_t done, total;
    StorageMetrics metrics;
};
using StorageProgress = void (*)(void*, const StorageActivity&);

class TraversalIoError : public std::runtime_error {
public:
    explicit TraversalIoError(const char* message) : std::runtime_error(message) {}
};

namespace detail {
inline void AddMetric(std::uint64_t& counter, std::uint64_t amount) {
    const std::uint64_t maximum = (std::numeric_limits<std::uint64_t>::max)();
    counter = amount > maximum - counter ? maximum : counter + amount;
}

struct Observer {
    StorageProgress callback = nullptr;
    void* context = nullptr;
    std::chrono::steady_clock::time_point last;
    void Notify(const char* stage, std::uint64_t done, std::uint64_t total,
        const StorageMetrics& metrics) noexcept {
        if (!callback) return;
        const auto now = std::chrono::steady_clock::now();
        if (done && done != total && now - last < std::chrono::seconds(1)) return;
        last = now;
        try { callback(context, {stage, done, total, metrics}); }
        catch (...) {} // Reporting must never change traversal or exports.
    }
};

#ifdef JPEGSNOOP_TRAVERSAL_TESTING
inline long long& FaultCountdown() { static long long value = -1; return value; }
inline std::uint64_t& LiveFiles() { static std::uint64_t value = 0; return value; }
inline void FaultPoint() {
    long long& value = FaultCountdown();
    if (value == 0) { value = -1; throw TraversalIoError("Injected traversal scratch I/O failure"); }
    if (value > 0) --value;
}
#else
inline void FaultPoint() {}
#endif

inline std::uint64_t CheckedBytes(std::uint64_t index, std::size_t width) {
    const std::uint64_t maximum = static_cast<std::uint64_t>((std::numeric_limits<std::int64_t>::max)());
    if (!width || index > maximum / width)
        throw TraversalIoError("Traversal scratch file offset overflow");
    return index * width;
}

class TemporaryFile {
    std::FILE* file_ = nullptr;
    StorageMetrics* metrics_;
    TemporaryFile(const TemporaryFile&) = delete;
    TemporaryFile& operator=(const TemporaryFile&) = delete;
public:
    explicit TemporaryFile(StorageMetrics* metrics = nullptr) : metrics_(metrics) {
        FaultPoint();
#ifdef _WIN32
        const DWORD required = GetTempPathW(0, nullptr);
        if (!required) throw TraversalIoError("Cannot locate traversal scratch directory");
        std::vector<wchar_t> path(required + 1u);
        const DWORD copied = GetTempPathW(static_cast<DWORD>(path.size()), path.data());
        if (!copied || copied >= path.size())
            throw TraversalIoError("Cannot read traversal scratch directory");
        std::wstring directory(path.data(), copied);
        if (directory.size() + 96 >= MAX_PATH && directory.compare(0, 4, L"\\\\?\\") != 0) {
            const DWORD fullRequired = GetFullPathNameW(directory.c_str(), 0, nullptr, nullptr);
            if (!fullRequired) throw TraversalIoError("Cannot resolve traversal scratch directory");
            std::vector<wchar_t> full(fullRequired + 1u);
            const DWORD fullCopied = GetFullPathNameW(directory.c_str(), static_cast<DWORD>(full.size()), full.data(), nullptr);
            if (!fullCopied || fullCopied >= full.size())
                throw TraversalIoError("Cannot resolve traversal scratch directory");
            directory.assign(full.data(), fullCopied);
            if (directory.compare(0, 2, L"\\\\") == 0) directory = L"\\\\?\\UNC\\" + directory.substr(2);
            else directory = L"\\\\?\\" + directory;
        }
        static std::atomic<unsigned long long> serial(0);
        HANDLE handle = INVALID_HANDLE_VALUE;
        for (unsigned attempt = 0; attempt < 256; ++attempt) {
            const std::wstring name = directory + L"jpegsnoop-traversal-" +
                std::to_wstring(GetCurrentProcessId()) + L"-" +
                std::to_wstring(serial.fetch_add(1)) + L".tmp";
            handle = CreateFileW(name.c_str(), GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_DELETE, nullptr, CREATE_NEW,
                FILE_ATTRIBUTE_TEMPORARY | FILE_FLAG_DELETE_ON_CLOSE | FILE_FLAG_RANDOM_ACCESS, nullptr);
            if (handle != INVALID_HANDLE_VALUE) break;
            if (GetLastError() != ERROR_FILE_EXISTS && GetLastError() != ERROR_ALREADY_EXISTS)
                throw TraversalIoError("Cannot create traversal scratch file");
        }
        if (handle == INVALID_HANDLE_VALUE) throw TraversalIoError("Cannot name traversal scratch file");
        const int fd = _open_osfhandle(reinterpret_cast<intptr_t>(handle), _O_BINARY | _O_RDWR);
        if (fd < 0) { CloseHandle(handle); throw TraversalIoError("Cannot open traversal scratch stream"); }
        file_ = _fdopen(fd, "w+b");
        if (!file_) { _close(fd); throw TraversalIoError("Cannot create traversal scratch stream"); }
#else
        file_ = std::tmpfile();
        if (!file_) throw TraversalIoError("Cannot create traversal scratch file");
#endif
        // Every mutation reaches the OS before the caller can report success.
        // The bounded page cache below is read-through, never write-behind.
        if (std::setvbuf(file_, nullptr, _IONBF, 0) != 0) {
            std::fclose(file_); file_ = nullptr;
            throw TraversalIoError("Cannot configure traversal scratch stream");
        }
#ifdef JPEGSNOOP_TRAVERSAL_TESTING
        ++LiveFiles();
#endif
    }
    ~TemporaryFile() noexcept {
        if (file_) {
            std::fclose(file_);
#ifdef JPEGSNOOP_TRAVERSAL_TESTING
            --LiveFiles();
#endif
        }
    }
    void Seek(std::uint64_t offset) {
        FaultPoint();
        if (offset > static_cast<std::uint64_t>((std::numeric_limits<std::int64_t>::max)()))
            throw TraversalIoError("Traversal scratch seek overflow");
#ifdef _WIN32
        const int result = _fseeki64(file_, static_cast<__int64>(offset), SEEK_SET);
#else
        static_assert(sizeof(off_t) >= 8, "Traversal scratch requires 64-bit file offsets");
        const int result = ::fseeko(file_, static_cast<off_t>(offset), SEEK_SET);
#endif
        if (result != 0) throw TraversalIoError("Cannot seek traversal scratch file");
    }
    void Read(void* destination, std::size_t bytes) {
        FaultPoint();
        const std::size_t read = bytes ? std::fread(destination, 1, bytes, file_) : 0;
        if (metrics_) AddMetric(metrics_->readBytes, read);
        if (read != bytes)
            throw TraversalIoError("Cannot read traversal scratch file");
    }
    void Write(const void* source, std::size_t bytes) {
        FaultPoint();
#ifdef JPEGSNOOP_TRAVERSAL_TEST_FAULTS
        static std::atomic<bool> checked(false);
        if (!checked.exchange(true)) {
            const char* requested = std::getenv("JPEGSNOOP_TEST_TRAVERSAL_FAIL_ONCE");
            if (requested && requested[0] == '1')
                throw TraversalIoError("Injected first traversal scratch write failure");
        }
#endif
        const std::size_t written = bytes ? std::fwrite(source, 1, bytes, file_) : 0;
        if (metrics_) AddMetric(metrics_->writeBytes, written);
        if (written != bytes)
            throw TraversalIoError("Cannot write traversal scratch file");
    }
    void Flush() {
        FaultPoint();
        if (std::fflush(file_) != 0) throw TraversalIoError("Cannot flush traversal scratch file");
    }
    void ReadAt(std::uint64_t at, void* destination, std::size_t bytes) {
        Seek(at); Read(destination, bytes);
    }
    void WriteAt(std::uint64_t at, const void* source, std::size_t bytes) {
        Seek(at); Write(source, bytes); Flush();
    }
};

inline std::uint64_t Mix(std::uint64_t value) {
    value += UINT64_C(0x9e3779b97f4a7c15);
    value = (value ^ (value >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    value = (value ^ (value >> 27)) * UINT64_C(0x94d049bb133111eb);
    return value ^ (value >> 31);
}
template<std::size_t Words> struct KeyHash {
    std::size_t operator()(const std::array<std::uint64_t, Words>& key) const {
        std::uint64_t hash = UINT64_C(0x6a09e667f3bcc909);
        for (std::uint64_t word : key) hash = Mix(hash ^ Mix(word));
        return static_cast<std::size_t>(hash);
    }
    static std::uint64_t Full(const std::array<std::uint64_t, Words>& key) {
        std::uint64_t hash = UINT64_C(0x6a09e667f3bcc909);
        for (std::uint64_t word : key) hash = Mix(hash ^ Mix(word));
        return hash;
    }
};
} // namespace detail

#ifdef JPEGSNOOP_TRAVERSAL_TESTING
namespace Testing {
inline void FailAfter(long long operations) { detail::FaultCountdown() = operations; }
inline void ClearFault() { detail::FaultCountdown() = -1; }
inline std::uint64_t LiveTemporaryFiles() { return detail::LiveFiles(); }
}
#endif

template<std::size_t Words> class ExactMap {
public:
    using Key = std::array<std::uint64_t, Words>;
private:
    struct Slot { std::uint64_t state = 0; Key key{}; std::uint64_t value = 0; };
    struct DiskTable {
        static constexpr std::size_t SlotsPerPage = 64;
        struct Page { std::uint64_t number = 0; std::uint64_t age = 0; bool valid = false; };
        detail::TemporaryFile file;
        StorageMetrics& metrics;
        detail::Observer& observer;
        std::uint64_t capacity, count = 0, tombstones = 0, clock = 0;
        std::vector<Page> pages;
        std::vector<Slot> cache;
        DiskTable(std::uint64_t slots, std::size_t budget, StorageMetrics& counters,
            detail::Observer& progress) : file(&counters), metrics(counters), observer(progress), capacity(slots) {
            detail::CheckedBytes(capacity, sizeof(Slot));
            std::size_t pageCount = budget / (SlotsPerPage * sizeof(Slot) + sizeof(Page));
            if (pageCount < 1) pageCount = 1;
            if (pageCount > 16) pageCount = 16;
            pages.resize(pageCount);
            cache.resize(pageCount * SlotsPerPage);
            // Fixed-size zero page: no capacity-sized allocation, including rehash.
            std::vector<Slot> zeros(SlotsPerPage);
            for (std::uint64_t at = 0; at < capacity; at += SlotsPerPage) {
                observer.Notify("scratch-initialize", at, capacity, metrics);
                file.Write(zeros.data(), SlotsPerPage * sizeof(Slot));
            }
            file.Flush();
            observer.Notify("scratch-initialize", capacity, capacity, metrics);
        }
        Slot Read(std::uint64_t index) {
            const std::uint64_t number = index / SlotsPerPage;
            std::size_t victim = 0;
            for (std::size_t i = 0; i < pages.size(); ++i) {
                if (pages[i].valid && pages[i].number == number) {
                    pages[i].age = ++clock;
                    return cache[i * SlotsPerPage + index % SlotsPerPage];
                }
                if (!pages[i].valid || (pages[victim].valid && pages[i].age < pages[victim].age)) victim = i;
            }
            pages[victim].valid = false;
            file.ReadAt(detail::CheckedBytes(number * SlotsPerPage, sizeof(Slot)),
                &cache[victim * SlotsPerPage], SlotsPerPage * sizeof(Slot));
            pages[victim].number = number; pages[victim].age = ++clock; pages[victim].valid = true;
            return cache[victim * SlotsPerPage + index % SlotsPerPage];
        }
        void Write(std::uint64_t index, const Slot& slot) {
            file.WriteAt(detail::CheckedBytes(index, sizeof(Slot)), &slot, sizeof(slot));
            const std::uint64_t number = index / SlotsPerPage;
            for (std::size_t i = 0; i < pages.size(); ++i)
                if (pages[i].valid && pages[i].number == number)
                    cache[i * SlotsPerPage + index % SlotsPerPage] = slot;
        }
        bool Find(const Key& key, std::uint64_t& value) {
            std::uint64_t at = detail::KeyHash<Words>::Full(key) & (capacity - 1);
            for (std::uint64_t probed = 0; probed < capacity; ++probed) {
                const Slot slot = Read(at);
                if (!slot.state) return false;
                if (slot.state == 1 && slot.key == key) { value = slot.value; return true; }
                at = (at + 1) & (capacity - 1);
            }
            return false;
        }
        bool Put(const Key& key, std::uint64_t value, bool replace) {
            std::uint64_t at = detail::KeyHash<Words>::Full(key) & (capacity - 1), deleted = capacity;
            for (std::uint64_t probed = 0; probed < capacity; ++probed) {
                Slot slot = Read(at);
                if (slot.state == 1 && slot.key == key) {
                    if (replace) { slot.value = value; Write(at, slot); }
                    return false;
                }
                if (slot.state == 2 && deleted == capacity) deleted = at;
                if (!slot.state) {
                    if (deleted != capacity) at = deleted;
                    Slot added; added.state = 1; added.key = key; added.value = value;
                    Write(at, added); ++count;
                    if (deleted != capacity) --tombstones;
                    return true;
                }
                at = (at + 1) & (capacity - 1);
            }
            throw TraversalIoError("Traversal scratch hash table is full");
        }
        bool Erase(const Key& key) {
            std::uint64_t at = detail::KeyHash<Words>::Full(key) & (capacity - 1);
            for (std::uint64_t probed = 0; probed < capacity; ++probed) {
                Slot slot = Read(at);
                if (!slot.state) return false;
                if (slot.state == 1 && slot.key == key) {
                    slot.state = 2; Write(at, slot); --count; ++tombstones; return true;
                }
                at = (at + 1) & (capacity - 1);
            }
            return false;
        }
    };
    using MemoryMap = std::unordered_map<Key, std::uint64_t, detail::KeyHash<Words>>;
    std::size_t budget_, memoryLimit_;
    StorageMetrics metrics_;
    detail::Observer observer_;
    MemoryMap memory_;
    std::unique_ptr<DiskTable> disk_;
    static std::uint64_t GrownCapacity(std::uint64_t capacity) {
        if (capacity > static_cast<std::uint64_t>((std::numeric_limits<std::int64_t>::max)()) / (2 * sizeof(Slot)))
            throw TraversalIoError("Traversal scratch capacity overflow");
        return capacity * 2;
    }
    void Spill() {
        std::uint64_t capacity = 64;
        while (memory_.size() + 1 > capacity / 2) capacity = GrownCapacity(capacity);
        std::unique_ptr<DiskTable> next(new DiskTable(capacity, budget_, metrics_, observer_));
        std::uint64_t copied = 0;
        observer_.Notify("scratch-spill", 0, memory_.size(), metrics_);
        for (const auto& item : memory_) {
            next->Put(item.first, item.second, false);
            if (++copied % DiskTable::SlotsPerPage == 0)
                observer_.Notify("scratch-spill", copied, memory_.size(), metrics_);
        }
        disk_.swap(next);
        observer_.Notify("scratch-spill", copied, copied, metrics_);
        MemoryMap empty; memory_.swap(empty);
    }
    void MakeRoom() {
        // Compact only when the live population fits in a quarter of the file.
        // The half-full trigger then leaves at least capacity/4 insertions of
        // slack after compaction. Otherwise grow: compacting a half-full live
        // queue would rebuild the whole file on EVERY erase/insert pair.
        // Both tables have fixed caches; graph size never determines RAM use.
        if (disk_->count + disk_->tombstones + 1 <= disk_->capacity / 2) return;
        const std::uint64_t capacity = disk_->count + 1 <= disk_->capacity / 4 ?
            disk_->capacity : GrownCapacity(disk_->capacity);
        std::unique_ptr<DiskTable> next(new DiskTable(capacity, budget_, metrics_, observer_));
        for (std::uint64_t i = 0; i < disk_->capacity; ++i) {
            if (i % DiskTable::SlotsPerPage == 0)
                observer_.Notify("scratch-rehash", i, disk_->capacity, metrics_);
            const Slot slot = disk_->Read(i);
            if (slot.state == 1) next->Put(slot.key, slot.value, false);
        }
        disk_.swap(next);
        detail::AddMetric(metrics_.rehashes, 1);
        observer_.Notify("scratch-rehash", next->capacity, next->capacity, metrics_);
    }
    bool Store(const Key& key, std::uint64_t value, bool replace) {
        if (!disk_) {
            const auto found = memory_.find(key);
            if (found != memory_.end()) { if (replace) found->second = value; return false; }
            if (memory_.size() < memoryLimit_) { memory_.emplace(key, value); return true; }
            Spill();
        }
        std::uint64_t previous;
        if (disk_->Find(key, previous)) return disk_->Put(key, value, replace);
        MakeRoom();
        return disk_->Put(key, value, replace);
    }
public:
    explicit ExactMap(std::size_t budgetBytes = JPEGSNOOP_TRAVERSAL_RAM_BYTES) :
        budget_(budgetBytes), memoryLimit_(budgetBytes / (sizeof(Key) + sizeof(std::uint64_t) + 6 * sizeof(void*))) {
        if (!memoryLimit_) memoryLimit_ = 1;
    }
    // Disk files refer to these fixed-address counters and observer.
    ExactMap(const ExactMap&) = delete;
    ExactMap& operator=(const ExactMap&) = delete;
    ExactMap(ExactMap&&) = delete;
    ExactMap& operator=(ExactMap&&) = delete;
    bool Find(const Key& key, std::uint64_t& value) {
        if (disk_) return disk_->Find(key, value);
        const auto found = memory_.find(key);
        if (found == memory_.end()) return false;
        value = found->second; return true;
    }
    void Put(const Key& key, std::uint64_t value) { Store(key, value, true); }
    bool Insert(const Key& key, std::uint64_t value = 0) { return Store(key, value, false); }
    bool Erase(const Key& key) { return disk_ ? disk_->Erase(key) : memory_.erase(key) != 0; }
    std::uint64_t Size() const { return disk_ ? disk_->count : memory_.size(); }
    bool Spilled() const { return static_cast<bool>(disk_); }
    // Lifetime counters remain monotonic across Clear(); no graph data is kept.
    const StorageMetrics& Metrics() const { return metrics_; }
    void SetProgressObserver(StorageProgress callback, void* context) {
        observer_.callback = callback; observer_.context = context;
    }
    void Clear() { disk_.reset(); MemoryMap empty; memory_.swap(empty); }
};

class OffsetMap {
    ExactMap<1> map_;
public:
    explicit OffsetMap(std::size_t budgetBytes = JPEGSNOOP_TRAVERSAL_RAM_BYTES) : map_(budgetBytes) {}
    bool Find(std::uint64_t key, std::uint64_t& value) { return map_.Find({{key}}, value); }
    void Put(std::uint64_t key, std::uint64_t value) { map_.Put({{key}}, value); }
    bool Insert(std::uint64_t key, std::uint64_t value = 0) { return map_.Insert({{key}}, value); }
    bool Erase(std::uint64_t key) { return map_.Erase({{key}}); }
    std::uint64_t Size() const { return map_.Size(); }
    bool Spilled() const { return map_.Spilled(); }
    const StorageMetrics& Metrics() const { return map_.Metrics(); }
    void SetProgressObserver(StorageProgress callback, void* context) { map_.SetProgressObserver(callback, context); }
    void Clear() { map_.Clear(); }
};

class DescriptorSet {
    ExactMap<3> map_;
public:
    explicit DescriptorSet(std::size_t budgetBytes = JPEGSNOOP_TRAVERSAL_RAM_BYTES) : map_(budgetBytes) {}
    bool Insert(std::uint64_t a, std::uint64_t b, std::uint64_t c) { return map_.Insert({{a,b,c}}); }
    std::uint64_t Size() const { return map_.Size(); }
    bool Spilled() const { return map_.Spilled(); }
    const StorageMetrics& Metrics() const { return map_.Metrics(); }
    void SetProgressObserver(StorageProgress callback, void* context) { map_.SetProgressObserver(callback, context); }
    void Clear() { map_.Clear(); }
};

template<class Record> class SpillStack {
    static_assert(std::is_trivially_copyable<Record>::value, "Scratch stack records must be trivially copyable");
    std::size_t limit_;
    std::uint64_t count_ = 0;
    StorageMetrics metrics_;
    detail::Observer observer_;
    std::vector<Record> memory_;
    std::unique_ptr<detail::TemporaryFile> file_;
    void Spill() {
        std::unique_ptr<detail::TemporaryFile> next(new detail::TemporaryFile(&metrics_));
        observer_.Notify("scratch-spill", 0, memory_.size(), metrics_);
        if (!memory_.empty()) next->Write(memory_.data(), memory_.size() * sizeof(Record));
        next->Flush(); file_.swap(next);
        observer_.Notify("scratch-spill", memory_.size(), memory_.size(), metrics_);
        std::vector<Record> empty; memory_.swap(empty);
    }
public:
    explicit SpillStack(std::size_t budgetBytes = JPEGSNOOP_TRAVERSAL_RAM_BYTES) : limit_(budgetBytes / sizeof(Record)) {
        if (!limit_) limit_ = 1;
    }
    SpillStack(const SpillStack&) = delete;
    SpillStack& operator=(const SpillStack&) = delete;
    SpillStack(SpillStack&&) = delete;
    SpillStack& operator=(SpillStack&&) = delete;
    std::uint64_t Push(const Record& value) {
        if (!file_ && count_ >= limit_) Spill();
        const std::uint64_t index = count_;
        if (file_) file_->WriteAt(detail::CheckedBytes(index, sizeof(Record)), &value, sizeof(value));
        else memory_.push_back(value);
        ++count_; return index;
    }
    Record Read(std::uint64_t index) {
        if (index >= count_) throw std::out_of_range("Traversal scratch stack index");
        if (!file_) return memory_[static_cast<std::size_t>(index)];
        Record value;
        file_->ReadAt(detail::CheckedBytes(index, sizeof(Record)), &value, sizeof(value));
        return value;
    }
    void Update(std::uint64_t index, const Record& value) {
        if (index >= count_) throw std::out_of_range("Traversal scratch stack index");
        if (file_) file_->WriteAt(detail::CheckedBytes(index, sizeof(Record)), &value, sizeof(value));
        else memory_[static_cast<std::size_t>(index)] = value;
    }
    bool Pop(Record& value) {
        if (!count_) return false;
        value = Read(count_ - 1);
        if (!file_) memory_.pop_back();
        --count_; return true;
    }
    std::uint64_t Size() const { return count_; }
    bool Spilled() const { return static_cast<bool>(file_); }
    const StorageMetrics& Metrics() const { return metrics_; }
    void SetProgressObserver(StorageProgress callback, void* context) {
        observer_.callback = callback; observer_.context = context;
    }
    void Clear() { file_.reset(); std::vector<Record> empty; memory_.swap(empty); count_ = 0; }
};

} // namespace RecoveryTraversal
