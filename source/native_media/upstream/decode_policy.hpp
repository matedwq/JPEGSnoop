#pragma once
namespace cpv {
// Per-call overrides are inherited by codec helpers only. Explorer and the
// viewer keep their ordinary dispatch even during a benchmark.
struct DecodePolicy {
    bool serial=false, scalar=false, disable512=false;
};
inline thread_local DecodePolicy decode_policy{};
class ScopedDecodePolicy {
    DecodePolicy saved=decode_policy;
public:
    explicit ScopedDecodePolicy(DecodePolicy p) noexcept {decode_policy=p;}
    ~ScopedDecodePolicy(){decode_policy=saved;}
    ScopedDecodePolicy(const ScopedDecodePolicy&)=delete;
    ScopedDecodePolicy& operator=(const ScopedDecodePolicy&)=delete;
};
}
