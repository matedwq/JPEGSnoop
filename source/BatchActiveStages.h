// Bounded, screen-only state for active batch workers (GPL-2.0-or-later).
#pragma once
#include <cstddef>
#include <map>
#include <mutex>

template<class Text> class BatchActiveStages {
    struct Entry { Text label; };
    std::mutex mutex_;
    std::map<unsigned long, Entry> workers_;
public:
    struct Snapshot { Text label; std::size_t count = 0; };
    void Start(unsigned long worker, const Text& label) {
        std::lock_guard<std::mutex> lock(mutex_);
        workers_[worker] = {label};
    }
    void Update(unsigned long worker, const Text& label) {
        std::lock_guard<std::mutex> lock(mutex_);
        const auto found = workers_.find(worker);
        if (found != workers_.end()) found->second.label = label;
    }
    void Finish(unsigned long worker) {
        std::lock_guard<std::mutex> lock(mutex_);
        workers_.erase(worker);
    }
    Snapshot Read(unsigned long preferredWorker) {
        std::lock_guard<std::mutex> lock(mutex_);
        Snapshot result;
        result.count = workers_.size();
        if (!workers_.empty()) {
            const auto found = workers_.find(preferredWorker);
            result.label = (found == workers_.end() ? workers_.begin() : found)->second.label;
        }
        return result;
    }
};
