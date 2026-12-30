#pragma once
#include <span>
#include <vector>
namespace cpv {
// Prepared references: top and left each contain 2*N samples, beginning
// immediately adjacent to the block. Corner is shared. No availability
// substitution or reference smoothing here; the caller prepares those.
std::vector<int> hevc_intra_predict(unsigned log2_size,unsigned bit_depth,
    unsigned component,unsigned mode,int corner,std::span<const int> top,
    std::span<const int> left);
}
