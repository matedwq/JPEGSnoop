#pragma once
#include "decode_policy.hpp"
#include "build_architecture.hpp"
#include <algorithm>
#include <array>
#include <atomic>
#include <exception>
#include <system_error>
#include <thread>
#ifdef __APPLE__
#include <dispatch/dispatch.h>
#endif

namespace cpv {
#ifdef CPV_ARM64
unsigned arm_decode_capacity() noexcept;
#endif
// Share spare lanes across nested image decoders and concurrent requests
// in one module. Never queue or wait for a permit (nested calls cannot deadlock).
class DecodeLanes {
    inline static std::atomic<unsigned> busy{};
    unsigned held=0;
public:
    explicit DecodeLanes(unsigned wanted) noexcept {
        if(wanted<2||decode_policy.serial)return;
#ifdef CPV_ARM64
        static const unsigned cap=arm_decode_capacity()-1;
#else
        static const unsigned cap=std::clamp(std::thread::hardware_concurrency(),1u,6u)-1;
#endif
        auto n=busy.load(std::memory_order_relaxed);
        while(n<cap){
            const auto take=std::min(wanted-1,cap-n);
            if(busy.compare_exchange_weak(n,n+take,std::memory_order_relaxed)){held=take;break;}
        }
    }
    DecodeLanes(const DecodeLanes&)=delete;
    DecodeLanes& operator=(const DecodeLanes&)=delete;
    unsigned count()const noexcept{return 1+held;}
    ~DecodeLanes(){if(held)busy.fetch_sub(held,std::memory_order_relaxed);}
};
// Independent tiles or strips only. The caller participates and all helpers
// finish before an exception escapes or the borrowed input can be released.
template<bool frameBatch=false,class Function>
void heif_parallel_for(std::size_t first,std::size_t end,unsigned workers,Function task){
    constexpr unsigned limit=6;
    if(first>=end)return;
    DecodeLanes lanes(std::min({workers,limit,static_cast<unsigned>(end-first)}));
    workers=lanes.count();
    if(workers<2){
        for(auto i=first;i<end;++i)task(i);
        return;
    }
    // Reserve consecutive rows in a single operation for long raster jobs.
    // Keep tile and frame queues dynamic when decoding costs vary widely.
    const std::size_t grain=!frameBatch&&end-first>=workers*64u?8u:1u;
    std::atomic_size_t next{first};
    std::array<std::exception_ptr,limit> errors{};
    auto run=[&,policy=decode_policy](unsigned slot){
        ScopedDecodePolicy scope(policy);
        try{
            for(;;){
                auto i=next.fetch_add(grain,std::memory_order_relaxed);
                if(i>=end)break;
                const auto last=i+std::min(grain,end-i);
                do{task(i);}while(++i<last);
            }
        }catch(...){
            errors[slot]=std::current_exception();
            next.store(end,std::memory_order_relaxed);
        }
    };
#ifdef __APPLE__
    // Also reuse the pool for short strip, tile and thumbnail batches.
    // Spawning fresh threads for each stage dominates small jobs. The
    // lane reservation above bounds concurrency across nested batches.
    {
        dispatch_apply_f(workers,DISPATCH_APPLY_AUTO,&run,[](void* p,std::size_t i){
            (*static_cast<decltype(run)*>(p))(unsigned(i));
        });
    }
#else
    {
        std::array<std::jthread,limit-1> helpers;
        for(unsigned i=1;i<workers;++i){
            try{helpers[i-1]=std::jthread(run,i);}
            catch(const std::system_error&){break;} // Fewer threads are sufficient.
        }
        run(0);
    }
#endif
    for(const auto& error:errors)if(error)std::rethrow_exception(error);
}
}
