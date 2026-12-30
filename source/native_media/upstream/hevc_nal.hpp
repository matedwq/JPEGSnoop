#pragma once
#include "heif_typed.hpp"
#include <functional>
namespace cpv {
struct HevcNal {
    std::uint8_t type{},layer_id{},temporal_id{};
    std::vector<std::uint8_t> rbsp;
    // Positions in the EBSP payload, excluding the two-byte header.
    std::vector<std::uint32_t> prevention_offsets;
};
HevcNal decode_hevc_nal(std::span<const std::uint8_t> nal);
// HEIF length-prefixed sample, potentially split at any byte across extents.
// Callback receives one NAL at a time. A later malformed NAL can throw.
void visit_hevc_sample(std::span<const std::uint8_t> bytes,const HeifItem& item,
                       unsigned length_bytes,const std::function<void(HevcNal&&)>& visitor);
class HevcBits {
public:
    explicit HevcBits(std::span<const std::uint8_t> rbsp);
    std::size_t position()const noexcept{return bit_;}
    std::size_t remaining()const noexcept{return data_.size()*8-bit_;}
    std::uint32_t read(unsigned n);
    bool flag(){return read(1)!=0;}
    std::uint32_t ue();
    std::int32_t se();
    // Parameter-set trailing bits only; slice cabac_zero_word handled later.
    void trailing_bits();
private:
    std::span<const std::uint8_t> data_;
    std::size_t bit_{};
};
}
