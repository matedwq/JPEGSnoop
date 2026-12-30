// Process-wide recovery resource admission. GPL-2.0-or-later.
#pragma once
#include "../native_codecs/Validation.h"
#include <atomic>
#include <cstdint>
#include <mutex>

namespace jpegsnoop::app::admission {
using Size=std::uint64_t;
using codecs::MiB;

struct Charge {
    Size bytes=0,work=0;
};
struct Statistics {
    Charge held{},peak{};
    unsigned active=0,maximum=0,waiting=0;
    Size granted=0,withdrawn=0;
};

class Permit;
class Pool final {
    friend class Permit;
    struct Waiter;
    Waiter *head_=nullptr,*tail_=nullptr;
    const Charge capacity_;
    const unsigned slots_;
    std::mutex mutex_;
    Statistics counters_;
    bool Fits(Charge cost) const noexcept;
    void Remove(Waiter& node) noexcept;
public:
    Pool(Charge capacity,unsigned slots) noexcept : capacity_(capacity),slots_(slots) {}
    Statistics Snapshot();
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
constexpr Charge JpegCost(Size input,Size frame) noexcept {
    if (!input || !frame || input>codecs::Limits{}.input_bytes ||
        frame>codecs::Limits{}.frame_bytes) return DecodeLimit;
    const Charge cost{8*MiB+2*input+12*frame,input+frame};
    return cost.bytes>=DecodeLimit.bytes || cost.work>=DecodeLimit.work ? DecodeLimit : cost;
}
} // namespace jpegsnoop::app::admission
