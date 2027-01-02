// FIFO resource accounting shared by all document and Batch owners.
#include "Admission.h"
#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <utility>

namespace jpegsnoop::app::admission {
Pool& Workers() noexcept {
    static Pool workers(WorkerLimit,128);
    return workers;
}
Pool& Decoders() noexcept {
    static Pool decoders(DecodeLimit,DecoderCount);
    return decoders;
}
thread_local Permit* Permit::current_=nullptr;

struct Pool::Waiter {
    Waiter* prior=nullptr;
    Waiter* next=nullptr;
    std::condition_variable ready;
};
bool Pool::Fits(Charge c) const noexcept {
    return counters_.active<slots_ && c.bytes<=capacity_.bytes-counters_.held.bytes &&
           c.work<=capacity_.work-counters_.held.work;
}
void Pool::Remove(Waiter& node) noexcept {
    if (node.next) node.next->prior=node.prior;
    else tail_=node.prior;
    if (node.prior) node.prior->next=node.next;
    else head_=node.next;
    --counters_.waiting;
    if (head_) head_->ready.notify_one();
}
Statistics Pool::Snapshot() {
    std::lock_guard lock(mutex_);
    auto result=counters_;
    result.held.bytes+=retained_;
    return result;
}

void Pool::Discard(Slot& slot) noexcept {
    retained_-=slot.bytes.capacity();
    if (slot.bytes.capacity()>SmallInput) large_-=slot.bytes.capacity();
    std::vector<std::uint8_t>().swap(slot.bytes);
    slot.owner=nullptr;
}
void StoredInput::RemoveLocked(Pool& pool) noexcept {
    if (slot_!=none && pool.saved_[slot_].owner==this) pool.Discard(pool.saved_[slot_]);
    slot_=none;
}
StoredInput::~StoredInput() {
    if (slot_==none) return;
    auto& pool=Decoders();
    std::lock_guard lock(pool.mutex_);
    RemoveLocked(pool);
}
bool StoredInput::Prefix(std::span<const std::uint8_t> prefix,Size length) const noexcept {
    if (slot_==none || prefix.size()>length) return false;
    auto& pool=Decoders();
    std::lock_guard lock(pool.mutex_);
    const auto& slot=pool.saved_[slot_];
    return slot.owner==this && slot.bytes.size()==length &&
           std::equal(prefix.begin(),prefix.end(),slot.bytes.begin());
}
bool StoredInput::Equal(const std::vector<std::uint8_t>& input) noexcept {
    if (slot_==none || input.empty()) return false;
    auto& pool=Decoders();
    // A large comparison must release the admission lock regularly.
    // Eviction is a miss. Only this worker can save under this key.
    constexpr std::size_t block=64*1024;
    for (std::size_t at=0;at<input.size();at+=block) {
        const auto n=(std::min)(block,input.size()-at);
        std::lock_guard lock(pool.mutex_);
        const auto& slot=pool.saved_[slot_];
        if (slot.owner!=this || slot.bytes.size()!=input.size() ||
            !std::equal(input.data()+at,input.data()+at+n,slot.bytes.data()+at)) return false;
    }
    ++hits_;
    return true;
}
bool StoredInput::Save(std::vector<std::uint8_t>&& input,bool largeJpeg) noexcept {
    if (input.empty() || input.capacity()>(largeJpeg ? LargeJpegBudget : SmallInput)) return false;
    auto& pool=Decoders();
    std::lock_guard lock(pool.mutex_);
    RemoveLocked(pool);
    const auto needed=input.capacity();
    auto& stats=pool.counters_;
    // A waiting job can evict these bytes at admission. Disabling the
    // proof whenever any decoder waits forces duplicate JPEG engines to
    // decode the same pixels again precisely under maximum contention.
    const bool large=needed>SmallInput;
    const Size available=large ? LargeJpegBudget-pool.large_ :
                                 SmallBudget-(pool.retained_-pool.large_);
    if (needed>available ||
        needed>pool.capacity_.bytes-stats.held.bytes-pool.retained_) return false;
    for (auto& slot:pool.saved_) if (!slot.owner) {
        slot.owner=this;
        slot.bytes.swap(input);
        slot_=static_cast<unsigned>(&slot-pool.saved_.data());
        if (large) pool.large_+=needed;
        pool.retained_+=needed;
        const auto total=stats.held.bytes+pool.retained_;
        if (total>stats.peak.bytes) stats.peak.bytes=total;
        return true;
    }
    return false;
}
bool JpegMemo::Possible(std::span<const std::uint8_t> prefix,Size length,Size limit) const noexcept {
    for (const auto& entry:entries_) {
        if (entry.frameLimit==limit && entry.proof.coverage.supplied_bytes==length &&
            entry.Prefix(prefix,length)) return true;
    }
    return false;
}
bool JpegMemo::Match(const std::vector<std::uint8_t>& input,Size limit,
                     codecs::Result& proof,unsigned& scans) noexcept {
    for (auto& entry:entries_) {
        if (entry.frameLimit!=limit || entry.proof.coverage.supplied_bytes!=input.size() ||
            !entry.Equal(input)) continue;
        proof=entry.proof;
        scans=entry.scans;
        if (activeMetrics) {
            ++activeMetrics->jpegReuses;
            activeMetrics->jpegReusedBytes+=input.size();
            if (input.size()>SmallInput) ++activeMetrics->jpegLargeReuses;
        }
        return true;
    }
    return false;
}
void JpegMemo::Remember(std::vector<std::uint8_t>&& input,Size limit,
                        const codecs::Result& proof,unsigned scans) noexcept {
    auto& entry=entries_[next_];
    if (proof.complete() && proof.format==codecs::Format::JPEG && scans &&
        input.size()==proof.coverage.supplied_bytes && entry.Save(std::move(input),true)) {
        entry.proof=proof;
        entry.scans=scans;
        entry.frameLimit=limit;
        next_=(next_+1u)%static_cast<unsigned>(entries_.size());
    }
}

bool Permit::Acquire(Pool& pool,Charge cost,bool wait,const std::atomic<bool>* stop) noexcept {
    if (pool_ || !cost.bytes || !cost.work || !pool.slots_ ||
        cost.bytes>pool.capacity_.bytes || cost.work>pool.capacity_.work) return false;
    for (auto p=current_;p;p=p->prior_) if (p->pool_==&pool) return false;
    try {
        std::unique_lock lock(pool.mutex_);
        auto& stats=pool.counters_;
        auto cancelled=[&] {return stop && stop->load(std::memory_order_acquire);};
        if (cancelled()) {++stats.withdrawn;return false;}
        // A new small job cannot jump an older whole-pool request.
        if (pool.head_ || !pool.Fits(cost)) {
            if (!wait) return false;
            Pool::Waiter node;
            node.prior=pool.tail_;
            if (node.prior) node.prior->next=&node;
            else pool.head_=&node;
            pool.tail_=&node;
            ++stats.waiting;
            const bool measure=activeMetrics && &pool==&Decoders();
            using Clock=std::chrono::steady_clock;
            const auto start=measure ? Clock::now() : Clock::time_point{};
            try {
                while (!cancelled() && (pool.head_!=&node || !pool.Fits(cost))) {
                    if (stop) node.ready.wait_for(lock,std::chrono::milliseconds(8));
                    else node.ready.wait(lock);
                }
            } catch (...) {
                pool.Remove(node);
                throw;
            }
            pool.Remove(node);
            if (measure) {
                ++activeMetrics->waits;
                const auto duration=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start);
                activeMetrics->waitNs+=static_cast<Size>(duration.count());
                if (cost.bytes==DecodeLimit.bytes || cost.work==DecodeLimit.work)
                    activeMetrics->exclusiveWaitNs+=static_cast<Size>(duration.count());
            }
            if (cancelled()) {++stats.withdrawn;return false;}
        }
        const auto spare=pool.capacity_.bytes-stats.held.bytes-cost.bytes;
        if (pool.retained_>spare) {
            for (auto& slot:pool.saved_) {
                if (slot.owner) pool.Discard(slot);
                if (pool.retained_<=spare) break;
            }
        }
        stats.held.bytes+=cost.bytes;
        stats.held.work+=cost.work;
        ++stats.granted;
        if (activeMetrics && &pool==&Decoders()) {
            ++activeMetrics->grants;
            if (cost.bytes==DecodeLimit.bytes || cost.work==DecodeLimit.work)
                ++activeMetrics->exclusive;
        }
        ++stats.active;
        if (stats.active>stats.maximum) stats.maximum=stats.active;
        const auto total=stats.held.bytes+pool.retained_;
        if (total>stats.peak.bytes) stats.peak.bytes=total;
        if (stats.held.work>stats.peak.work) stats.peak.work=stats.held.work;
        cost_=cost;
        pool_=&pool;
        prior_=current_;
        current_=this;
        return true;
    } catch (...) {
        return false;
    }
}
Permit::~Permit() {
    if (!pool_) return;
    auto** p=&current_;
    while (*p!=this) p=&(*p)->prior_;
    *p=prior_;
    std::lock_guard lock(pool_->mutex_);
    auto& stats=pool_->counters_;
    --stats.active;
    stats.held.bytes-=cost_.bytes;
    stats.held.work-=cost_.work;
    if (pool_->head_) pool_->head_->ready.notify_one();
}
} // namespace jpegsnoop::app::admission
