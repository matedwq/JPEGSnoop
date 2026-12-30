#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
namespace cpv {
struct HevcCabacContext { unsigned state{}; bool mps{}; };
// Generic initValue mapping; syntax-element context tables belong to later stages.
HevcCabacContext init_hevc_cabac(unsigned init_value,int slice_qp);
class HevcCabac {
public:
    // Non-owning, byte-aligned RBSP subset; caller keeps it alive.
    explicit HevcCabac(std::span<const std::uint8_t> data);
    bool regular(HevcCabacContext& ctx);
    bool bypass();
    bool terminate();
    std::size_t bits_read() const noexcept {return bits_;}
    unsigned range() const noexcept {return range_;}
    bool finished() const noexcept {return finished_;}
private:
    std::span<const std::uint8_t> data_;
    std::size_t bits_{};
    unsigned range_{510},offset_{};
    bool finished_{},failed_{};
    unsigned bit();
    void ready() const;
    void normalize();
};
}
