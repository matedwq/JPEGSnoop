// Supplemental recovery. The verdict for the original is immutable.
// GPL-2.0-or-later.
#pragma once
#include "../WebpRecovery.h"
#include "../ExtraImageRecovery.h"
#include <array>
#include <cstdio>
#include <map>
#include <mutex>

namespace jpegsnoop::app::review {
using Size=std::uint64_t;
struct Range { Size minimum=0, maximum=0; };
enum class State { rejected, saved, reused, outside, ioError };
struct Result {
    State state=State::rejected;
    std::wstring path;
    Size sourceBytes=0;
    unsigned frames=0;
    bool icon=false;
};
struct Index {
    struct Shard {
        std::mutex guard;
        std::map<std::pair<Size,Size>,std::vector<std::wstring>> entries;
    };
    std::array<Shard,32> shards;
};
Result Webp(const modernwebp::Recovered&,const std::wstring& target,Range);
Result Gif(const modernextra::Recovered&,const std::wstring& target,Range);
// The opaque DIB payload starts at the given source offset. The index
// belongs to the batch, never to a process-wide cache.
Result Dib(std::FILE*,Size offset,Size remaining,const std::wstring& bmp,
           const std::wstring& ico,Range,Index&);
}
