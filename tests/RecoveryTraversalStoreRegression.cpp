// Standalone C++14; build with g++/clang++ or cl. No MFC or image codecs.
#ifdef NDEBUG
#undef NDEBUG
#endif
#define JPEGSNOOP_TRAVERSAL_TESTING
#include "../source/RecoveryTraversalStore.h"
#include <algorithm>
#include <cassert>
#include <iostream>
#include <map>
#include <random>
#include <set>
#ifndef _WIN32
#include <dirent.h>
#endif

using namespace RecoveryTraversal;

struct Follow {
    std::uint64_t at, link;
    unsigned linkSize;
    bool next;
};

static void MapCases() {
    OffsetMap ordinary;
    for (std::uint64_t i = 0; i < 20; ++i) assert(ordinary.Insert(i, i + 9));
    assert(!ordinary.Spilled());
    std::uint64_t value = 0;
    assert(ordinary.Find(0, value) && value == 9);

    OffsetMap map(1); // one in-memory item, then spill; no entry cutoff
    std::map<std::uint64_t, std::uint64_t> reference;
    std::vector<std::uint64_t> collisions;
    // All keys start in the same bucket even after several table doublings.
    for (std::uint64_t key = 0; collisions.size() < 150; ++key)
        if ((detail::KeyHash<1>::Full({{key}}) & 4095) == 17) collisions.push_back(key);
    for (std::uint64_t key : collisions) {
        assert(map.Insert(key, ~key)); reference[key] = ~key;
    }
    assert(map.Spilled());
    for (std::uint64_t key : collisions) {
        assert(map.Find(key, value) && value == ~key);
        assert(!map.Insert(key, 77)); // duplicate insertion must retain original value
    }
    for (std::size_t i = 0; i < collisions.size(); i += 2) {
        assert(map.Erase(collisions[i])); reference.erase(collisions[i]);
    }
    for (std::uint64_t key : collisions) {
        const auto found = reference.find(key);
        assert(map.Find(key, value) == (found != reference.end()));
        if (found != reference.end()) assert(value == found->second);
    }

    std::mt19937_64 random(0x159b2);
    for (unsigned i = 0; i < 12000; ++i) {
        const std::uint64_t key = (i % 7 == 0) ? random() : random() % 2500;
        const std::uint64_t proposed = random();
        switch (random() % 4) {
        case 0: assert(map.Erase(key) == (reference.erase(key) != 0)); break;
        case 1: assert(map.Insert(key, proposed) == reference.emplace(key, proposed).second); break;
        default: map.Put(key, proposed); reference[key] = proposed; break;
        }
        assert(map.Size() == reference.size());
    }
    for (const auto& item : reference) assert(map.Find(item.first, value) && value == item.second);
    assert(map.Insert(UINT64_MAX, UINT64_MAX));
    assert(map.Find(UINT64_MAX, value) && value == UINT64_MAX);
    map.Clear(); assert(!map.Spilled() && map.Size() == 0);
    assert(map.Insert(0, 0));
}

static void DescriptorCases() {
    DescriptorSet set(32);
    for (std::uint64_t i = 0; i < 2500; ++i) {
        assert(set.Insert(i, i ^ UINT64_MAX, (i << 32) + 3));
        assert(!set.Insert(i, i ^ UINT64_MAX, (i << 32) + 3));
    }
    assert(set.Spilled() && set.Size() == 2500);
    // Every descriptor word participates in exact equality.
    assert(set.Insert(9, 8, 7)); assert(set.Insert(9, 8, 6));
    assert(set.Insert(9, 7, 7)); assert(set.Insert(8, 8, 7));
    set.Clear(); assert(set.Size() == 0 && !set.Spilled());
    assert(set.Insert(9, 8, 7));
}

struct ProgressProbe {
    std::uint64_t calls = 0, readBytes = 0, writeBytes = 0, rehashes = 0;
    static void Observe(void* context, const StorageActivity& activity) {
        ProgressProbe& probe = *static_cast<ProgressProbe*>(context);
        assert(activity.stage && activity.done <= activity.total);
        assert(activity.metrics.readBytes >= probe.readBytes);
        assert(activity.metrics.writeBytes >= probe.writeBytes);
        assert(activity.metrics.rehashes >= probe.rehashes);
        ++probe.calls;
        probe.readBytes = activity.metrics.readBytes;
        probe.writeBytes = activity.metrics.writeBytes;
        probe.rehashes = activity.metrics.rehashes;
    }
};

static void SteadyQueueCases() {
    OffsetMap queue(1);
    ProgressProbe probe;
    queue.SetProgressObserver(&ProgressProbe::Observe, &probe);
    // The first disk table has 64 slots. Fill exactly half of them, then
    // maintain that live population while replacing queued targets.
    for (std::uint64_t i = 0; i < 32; ++i) queue.Put(i, i + 700);
    const StorageMetrics before = queue.Metrics();
    constexpr std::uint64_t replacements = 512;
    for (std::uint64_t i = 0; i < replacements; ++i) {
        assert(queue.Erase(i));
        queue.Put(i + 32, i + 732);
        assert(queue.Size() == 32);
        std::uint64_t value;
        assert(!queue.Find(i, value));
        assert(queue.Find(i + 32, value) && value == i + 732);
    }
    for (std::uint64_t i = replacements; i < replacements + 32; ++i) {
        std::uint64_t value;
        assert(queue.Find(i, value) && value == i + 700);
    }
    const StorageMetrics after = queue.Metrics();
    // Regression: the old half-full policy rebuilt the entire table 512 times.
    // Assert work, not timing; a slow disk must not change this result.
    assert(after.rehashes - before.rehashes <= 1 + replacements / 16);
    assert(after.writeBytes - before.writeBytes < 256 * 1024);
    assert(after.readBytes > before.readBytes && probe.calls > 0);

    const StorageMetrics saved = queue.Metrics();
    queue.Clear();
    assert(queue.Metrics().writeBytes == saved.writeBytes);
    // Failure of optional UI reporting cannot truncate graph traversal.
    queue.SetProgressObserver([](void*, const StorageActivity&) {
        throw std::runtime_error("Injected observer failure");
    }, nullptr);
    for (std::uint64_t i = 0; i < 100; ++i) queue.Put(i, i * 3);
    std::uint64_t value;
    assert(queue.Find(99, value) && value == 297);
}

static void StackCases() {
    SpillStack<Follow> stack(2 * sizeof(Follow));
    assert(stack.Push({1, 0, 0, false}) == 0);
    assert(stack.Push({2, 0, 0, false}) == 1);
    assert(!stack.Spilled());
    for (std::uint64_t i = 2; i < 5000; ++i)
        assert(stack.Push({i + 1, 0, 0, false}) == i);
    assert(stack.Spilled());
    // Promoting a queued SubIFD changes its repair link without changing order.
    stack.Update(1, {2, UINT64_MAX, 8, true});
    const Follow promoted = stack.Read(1);
    assert(promoted.at == 2 && promoted.link == UINT64_MAX && promoted.next);
    Follow job{};
    for (std::uint64_t i = 5000; i > 0; --i) {
        assert(stack.Pop(job) && job.at == i);
        assert(job.next == (i == 2));
    }
    assert(!stack.Pop(job));
    assert(stack.Push({73, 12, 4, true}) == 0);
    assert(stack.Pop(job) && job.at == 73 && job.link == 12);
    bool rejected = false;
    try { stack.Update(0, job); } catch (const std::out_of_range&) { rejected = true; }
    assert(rejected);
    stack.Clear(); assert(!stack.Spilled() && stack.Size() == 0);
}

#ifndef _WIN32
static std::size_t OpenDescriptors() {
    DIR* directory = opendir("/proc/self/fd");
    if (!directory) return 0;
    std::size_t count = 0;
    while (readdir(directory)) ++count;
    closedir(directory); return count;
}
#endif

static void FaultCases() {
#ifndef _WIN32
    const std::size_t before = OpenDescriptors();
#endif
    unsigned failures = 0;
    for (long long failure = 0; failure < 220; ++failure) {
        Testing::FailAfter(failure);
        try {
            OffsetMap map(1);
            for (std::uint64_t i = 0; i < 150; ++i) map.Put(i, i * 7);
            std::uint64_t value;
            for (std::uint64_t i = 0; i < 150; ++i) assert(map.Find(i, value) && value == i * 7);
        } catch (const TraversalIoError&) { ++failures; }
        Testing::ClearFault();
        assert(Testing::LiveTemporaryFiles() == 0);
    }
    assert(failures == 220);
    for (long long failure = 0; failure < 45; ++failure) {
        Testing::FailAfter(failure);
        try {
            SpillStack<Follow> stack(1);
            for (std::uint64_t i = 0; i < 20; ++i) stack.Push({i, i + 10, 8, true});
            stack.Update(0, {88, 99, 4, false});
            Follow job;
            while (stack.Pop(job)) {}
        } catch (const TraversalIoError&) { ++failures; }
        Testing::ClearFault();
        assert(Testing::LiveTemporaryFiles() == 0);
    }
    // A failed large candidate cannot poison later small candidates.
    OffsetMap later;
    assert(later.Insert(42, 71));
    std::uint64_t value;
    assert(later.Find(42, value) && value == 71 && !later.Spilled());
#ifndef _WIN32
    assert(OpenDescriptors() == before);
#endif
}

static void WideOffsets() {
    assert(detail::CheckedBytes(UINT64_C(1) << 32, 24) == (UINT64_C(24) << 32));
    bool rejected = false;
    try { detail::CheckedBytes(UINT64_MAX, 40); } catch (const TraversalIoError&) { rejected = true; }
    assert(rejected);
#ifndef _WIN32
    // Sparse on POSIX. Do not create a physically allocated 4-GiB Windows file.
    detail::TemporaryFile file;
    const std::uint64_t at = (UINT64_C(1) << 32) + 37;
    const std::uint64_t written = UINT64_C(0x1827364554637281);
    std::uint64_t read = 0;
    file.WriteAt(at, &written, sizeof(written));
    file.ReadAt(at, &read, sizeof(read));
    assert(read == written);
#endif
}

#ifdef _WIN32
static std::wstring NativeAbsolute(const std::wstring& path) {
    if (path.compare(0, 4, L"\\\\?\\") == 0) return path;
    if (path.compare(0, 2, L"\\\\") == 0) return L"\\\\?\\UNC\\" + path.substr(2);
    return L"\\\\?\\" + path;
}

static void LongTemporaryDirectory() {
    wchar_t base[32768] = {};
    const DWORD copied = GetTempPathW(32768, base);
    assert(copied && copied < 32768);
    const DWORD oldSize = GetEnvironmentVariableW(L"TMP", nullptr, 0);
    std::vector<wchar_t> old(oldSize ? oldSize : 1);
    if (oldSize) assert(GetEnvironmentVariableW(L"TMP", old.data(), oldSize));
    std::vector<std::wstring> directories;
    std::wstring path = std::wstring(base, copied) + L"jpegsnoop-store-path-" +
        std::to_wstring(GetCurrentProcessId());
    directories.push_back(path);
    for (unsigned i = 0; i < 2; ++i) {
        path += L"\\" + std::wstring(100, static_cast<wchar_t>(L'a' + i));
        directories.push_back(path);
    }
    for (const auto& directory : directories)
        assert(CreateDirectoryW(NativeAbsolute(directory).c_str(), nullptr));
    assert(path.size() + 40 > MAX_PATH);
    assert(SetEnvironmentVariableW(L"TMP", (path + L"\\").c_str()));
    {
        OffsetMap map(1);
        for (std::uint64_t i = 0; i < 200; ++i) map.Put(i, i + 9);
        assert(map.Spilled());
        std::uint64_t value;
        assert(map.Find(199, value) && value == 208);
    }
    assert(SetEnvironmentVariableW(L"TMP", oldSize ? old.data() : nullptr));
    // The directories can only be removed if all DELETE_ON_CLOSE scratch files
    // from migration and rehash have really disappeared, not just lost a handle.
    for (auto i = directories.rbegin(); i != directories.rend(); ++i)
        assert(RemoveDirectoryW(NativeAbsolute(*i).c_str()));
}
#endif

int main() {
    MapCases(); DescriptorCases(); SteadyQueueCases(); StackCases(); FaultCases(); WideOffsets();
#ifdef _WIN32
    LongTemporaryDirectory();
#endif
    assert(Testing::LiveTemporaryFiles() == 0);
    std::cout << "Recovery traversal exact storage: PASS\n";
}
