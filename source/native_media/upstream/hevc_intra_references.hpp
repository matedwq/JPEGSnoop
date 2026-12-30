#pragma once
#include <span>
#include <vector>
namespace cpv {
enum class HevcReferenceFilter { none, weak, strong };
struct HevcIntraReferences {
    int corner{};
    std::vector<int> top,left;
    HevcReferenceFilter filter{};
};
// -1 marks an unavailable sample; availability is determined by the caller.
// This stage covers monochrome and 4:2:0 only. Edges are in adjacent-first order.
HevcIntraReferences hevc_prepare_intra_references(unsigned log2_size,unsigned bit_depth,
    unsigned component,unsigned mode,bool strong_enabled,bool smoothing_disabled,
    int corner,std::span<const int> top,std::span<const int> left);
}
