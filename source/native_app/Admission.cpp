// FIFO resource accounting shared by all document and Batch owners.
#include "Admission.h"
#include <chrono>
#include <condition_variable>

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
    return counters_;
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
            if (cancelled()) {++stats.withdrawn;return false;}
        }
        stats.held.bytes+=cost.bytes;
        stats.held.work+=cost.work;
        ++stats.granted;
        ++stats.active;
        if (stats.active>stats.maximum) stats.maximum=stats.active;
        if (stats.held.bytes>stats.peak.bytes) stats.peak.bytes=stats.held.bytes;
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
