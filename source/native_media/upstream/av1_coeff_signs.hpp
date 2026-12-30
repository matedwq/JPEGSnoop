#pragma once
#include "av1_coeff_levels.hpp"
#include "av1_coeff_prefix.hpp"
namespace cpv {
struct Av1SignedCoefficients {
    unsigned tx_size{},tx_type{},eob{};
    std::vector<std::int32_t> values; // coded raster order, signed and masked to 20-bit magnitude
    Av1CoeffNeighbor neighbor; // cumulative level (0..63), DC category (0..2)
};
unsigned av1_dc_sign_context(const Av1CoeffContext&);
class Av1CoeffSignCdfs {
    std::array<std::array<std::array<std::uint16_t,3>,3>,2> dc_{};
public:
    Av1CoeffSignCdfs();
    Av1SignedCoefficients read(Av1RangeDecoder&,const Av1CoeffContext&,const Av1CoeffLevels&);
    const auto& dc_rows()const noexcept{return dc_;}
};
// Combined intra transform syntax. Caller handles block skip, plane geometry,
// adjacent context lifetime and pixel reconstruction; a skipped block must not
// call this function, since even all_zero is absent in its bitstream.
struct Av1ResidualCdfs {
    Av1CoeffPrefixCdfs prefix;
    Av1CoeffLevelCdfs levels;
    Av1CoeffSignCdfs signs;
    explicit Av1ResidualCdfs(unsigned base_q):prefix(base_q),levels(base_q){}
    Av1SignedCoefficients read(Av1RangeDecoder&,const Av1CoeffContext&,bool reduced,bool lossless,unsigned syntax_q,unsigned y_mode,int filter_mode,unsigned uv_mode);
    // Chroma inherits the collocated luma type, subject to its own allowed set.
    Av1SignedCoefficients read_inter(Av1RangeDecoder&,const Av1CoeffContext&,bool reduced,bool lossless,unsigned syntax_q,unsigned luma_type);
};
} // namespace cpv
