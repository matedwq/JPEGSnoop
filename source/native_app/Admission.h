// Process-wide recovery resource admission. GPL-2.0-or-later.
#pragma once
#include "../native_codecs/Validation.h"
#include "ValidationRoutes.h"
#include <atomic>
#include <array>
#include <cstdint>
#include <mutex>
#include <span>
#include <vector>

namespace jpegsnoop::app { struct JpegVerification; struct RasterVerification; }
namespace jpegsnoop::app::admission {
using Size=std::uint64_t;
using codecs::MiB;

struct Charge {
    Size bytes=0,work=0;
};
// One synchronous Batch file owns this sink. Other workers and the
// interactive document must never contribute to that file's measurements.
struct DecoderMetrics {
    Size waits=0, waitNs=0, profileReads=0, profileBytes=0;
    Size grants=0,exclusive=0,exclusiveWaitNs=0;
    Size jpegLargeReuses=0, jpegReusedBytes=0, jpegCompareMisses=0, jpegDecodes=0;
    Size jpegReuses=0, jpegWaitNs=0, pngWaitNs=0, webpWaitNs=0, resourceWaitNs=0;
};
inline thread_local DecoderMetrics* activeMetrics=nullptr;

struct Statistics {
    Charge held{},peak{};
    unsigned active=0,maximum=0,waiting=0;
    Size granted=0,withdrawn=0;
};

// Small proofs retain their own budget. Larger JPEGs only occupy spare
// decoder memory and cannot displace the small raster/JPEG allowance.
inline constexpr Size SmallInput=2*MiB, SmallBudget=8*MiB, LargeJpegBudget=64*MiB;

class Permit;
class StoredInput;
class Pool final {
    friend class Permit;
    friend class StoredInput;
    struct Waiter;
    Waiter *head_=nullptr,*tail_=nullptr;
    const Charge capacity_;
    const unsigned slots_;
    std::mutex mutex_;
    Statistics counters_;
    // Retained compressed bytes are charged to the same ceiling and are
    // discarded before a decoder would have to wait for them.
    Size retained_=0, large_=0;
    struct Slot {
        const StoredInput* owner=nullptr;
        std::vector<std::uint8_t> bytes;
    };
    // Multiple thumbnails can accompany one photograph. Slot metadata
    // is fixed. Both compressed-data budgets count against capacity_.
    std::array<Slot,64> saved_{};
    void Discard(Slot& slot) noexcept;
    bool Fits(Charge cost) const noexcept;
    void Remove(Waiter& node) noexcept;
public:
    Pool(Charge capacity,unsigned slots) noexcept : capacity_(capacity),slots_(slots) {}
    Statistics Snapshot();
};

// A single worker owns each key and proof. Only the compressed bytes
// live in the shared pool, which can evict them at any admission.
class StoredInput {
    // Only the owner updates this hint. Check ownership under the lock
    // on every use because admission may already have recycled the slot.
    static constexpr unsigned none=~0u;
    unsigned slot_=none;
    unsigned hits_=0;
    void RemoveLocked(Pool& pool) noexcept;
protected:
    StoredInput()=default;
    StoredInput(const StoredInput&)=delete;
    StoredInput& operator=(const StoredInput&)=delete;
    ~StoredInput();
    bool Prefix(std::span<const std::uint8_t> prefix,Size length) const noexcept;
    bool Equal(const std::vector<std::uint8_t>& bytes) noexcept;
    bool Save(std::vector<std::uint8_t>&& bytes,bool largeJpeg=false) noexcept;
public:
    unsigned Hits() const noexcept {return hits_;}
};

class RasterMemo final : private StoredInput {
    friend struct jpegsnoop::app::RasterVerification;
    ValidationRoute route_=ValidationRoute::excluded;
    unsigned width_=0,height_=0;
    codecs::Result proof_{};
public:
    using StoredInput::Hits;
};

// The two carvers can emit a photograph and thumbnails in different
// orders. Retain at most four complete proofs for this one source.
class JpegMemo final {
    friend struct jpegsnoop::app::JpegVerification;
    struct Entry final : StoredInput {
        using StoredInput::Save;
        using StoredInput::Equal;
        using StoredInput::Prefix;
        codecs::Result proof{};
        unsigned scans=0;
        Size frameLimit=0;
    };
    std::array<Entry,4> entries_;
    unsigned next_=0;
public:
    unsigned Hits() const noexcept {
        unsigned sum=0;
        for (const auto& entry:entries_) sum+=entry.Hits();
        return sum;
    }
private:
    bool Possible(std::span<const std::uint8_t> prefix,Size length,Size limit) const noexcept;
    bool Match(const std::vector<std::uint8_t>& input,Size limit,
               codecs::Result& proof,unsigned& scans) noexcept;
    void Remember(std::vector<std::uint8_t>&& input,Size limit,
                  const codecs::Result& proof,unsigned scans) noexcept;
};

// Non-transferable. A thread can own a worker slot and then one decoder
// reservation. No code acquires another reservation from the same pool.
class Permit final {
    Pool* pool_=nullptr;
    Charge cost_{};
    Permit* prior_=nullptr;
    static thread_local Permit* current_;
    bool Acquire(Pool&,Charge,bool wait,const std::atomic<bool>*) noexcept;
public:
    Permit()=default;
    Permit(const Permit&)=delete;
    Permit& operator=(const Permit&)=delete;
    ~Permit();
    bool Try(Pool& pool,Charge cost) noexcept {return Acquire(pool,cost,false,nullptr);}
    bool Wait(Pool& pool,Charge cost,const std::atomic<bool>* stop=nullptr) noexcept {
        return Acquire(pool,cost,true,stop);
    }
};

inline constexpr Charge DecodeLimit{768*MiB,512*MiB};
inline constexpr unsigned DecoderCount=8;
inline constexpr Charge Primary{192*MiB,64*MiB};
inline constexpr Size SharedCopy=8*MiB;
inline constexpr Charge Worker{192*1024,1};
inline constexpr Charge WorkerLimit{128*Worker.bytes,128};
Pool& Workers() noexcept;
Pool& Decoders() noexcept;

// Narrow before multiplication. A job above the concurrent allocation
// profile needs the entire pool. Individual decoder limits still apply.
constexpr Charge JpegCost(Size input,Size frame,bool sequential=false) noexcept {
    if (!input || !frame || input>codecs::Limits{}.input_bytes ||
        frame>codecs::Limits{}.frame_bytes) return DecodeLimit;
    // prepareSequential uses at most four byte planes plus BGRA. Both
    // JPEG paths enforce the 256 MiB combined pixel/plane/coefficient
    // ceiling before allocating. The older 12x estimate also applies to
    // small progressive frames. Never increase the decoder's frame limit.
    const Size estimate=(sequential ? 2 : 12)*frame;
    const Charge cost{8*MiB+2*input+(estimate<256*MiB ? estimate : 256*MiB),input+frame};
    return cost.bytes>=DecodeLimit.bytes || cost.work>=DecodeLimit.work ? DecodeLimit : cost;
}
} // namespace jpegsnoop::app::admission
