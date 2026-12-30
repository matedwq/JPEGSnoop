#pragma once
#include "hevc_slice.hpp"
namespace cpv {
struct HevcPictureSlice {
    HevcNal nal;
    HevcIdrSlice header;
    unsigned first_ctb_ts{},end_ctb_ts{}; // expected interval, not decoded coverage
};
struct HevcPicture {
    HevcVps vps;
    HevcSps sps;
    HevcPps pps;
    unsigned ctb_width{},ctb_height{};
    std::vector<HevcPictureSlice> slices;
};
// Direct hvc1 item, one independent IDR picture. Parameter sets in hvcC;
// no in-band replacements, inter/dependent slices or separate colour planes.
// All returned storage is owned. No pixel decode or proof of CTB coverage yet.
HevcPicture parse_hevc_picture(std::span<const std::uint8_t> bytes,const HeifItem& item,const HevcConfig& config,bool intra_track=false);
}
