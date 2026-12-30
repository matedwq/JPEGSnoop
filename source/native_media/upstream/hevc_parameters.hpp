#pragma once
#include "hevc_nal.hpp"
#include <optional>
namespace cpv {
struct HevcProfile {
    unsigned space{},idc{};bool tier{};
    std::uint32_t compatibility{};std::uint64_t constraints{};
};
struct HevcSubProfile {std::optional<HevcProfile> profile;std::optional<unsigned> level;};
struct HevcPtl {HevcProfile general;unsigned level{};std::vector<HevcSubProfile> sub;};
struct HevcOrdering {unsigned buffering_minus1{},reorder{},latency_plus1{};};
struct HevcVpsPrefix {
    unsigned id{},layers{},sublayers{};bool base_internal{},base_available{},nested{};
    HevcPtl ptl;std::vector<HevcOrdering> ordering;std::size_t consumed_bits{};
};
struct HevcSpsPrefix {
    unsigned vps_id{},sublayers{},id{},chroma{};bool nested{},separate_plane{};
    HevcPtl ptl;
    unsigned width{},height{},left{},right{},top{},bottom{},display_width{},display_height{};
    unsigned luma_depth{},chroma_depth{},poc_bits{};
    std::vector<HevcOrdering> ordering;
    unsigned min_cb_log2{},ctb_log2{},min_tb_log2{},max_tb_log2{},inter_depth{},intra_depth{};
    std::size_t consumed_bits{};
};
// Prefix parsers only: intentionally leave subsequent syntax unread.
HevcPtl read_hevc_ptl(HevcBits& bits,unsigned sublayers);
HevcVpsPrefix parse_hevc_vps_prefix(const HevcNal& nal);
HevcSpsPrefix parse_hevc_sps_prefix(const HevcNal& nal);
}
