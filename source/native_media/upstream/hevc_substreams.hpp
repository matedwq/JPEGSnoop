#pragma once
#include "hevc_picture.hpp"
namespace cpv {
struct HevcSubstream {
    std::size_t ebsp_offset{},ebsp_size{},rbsp_offset{},rbsp_size{};
};
// Offsets relative to NAL payload, excluding the two-byte NAL header.
// Includes last subset, whose length is inferred. No CABAC validation.
std::vector<HevcSubstream> map_hevc_substreams(const HevcNal& nal,const HevcIdrSlice& slice);
enum class HevcSampleClass:unsigned { outside=0,yuv420_8=1,yuv420_10=2,mono8=3,mono10=4 };
enum HevcScopeFlag:unsigned {
    scope_profile=1,scope_sublayers=2,scope_pcm=4,scope_scaling=8,
    scope_transform_skip=16,scope_bypass=32,scope_range_tools=64,
    scope_tiles=128,scope_wpp=256,scope_multi_slice=512,scope_field=1024,
    scope_sample=2048
};
struct HevcDecodeScope {
    HevcSampleClass sample{};
    unsigned deferred_flags{};
    // This is an initial development target, NOT a supported decoder/profile claim.
    bool initial_candidate()const noexcept{return sample!=HevcSampleClass::outside&&!deferred_flags;}
};
// The historical probe scope above remains stable for comparison.
bool hevc_intra_supported(const HevcPicture& picture) noexcept;
HevcDecodeScope inspect_hevc_scope(const HevcPicture& picture) noexcept;
}
