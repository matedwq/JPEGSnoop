#pragma once
#include "heif_typed.hpp"
#include "bmp.hpp"

#include <array>
#include <memory>
namespace cpv {
// Normalized source samples to linear sRGB for higher precision decoders.
struct RgbLut;
// Straight ink coverage, 0 for paper and 1 for solid ink. Store only BGR.
struct CmykIcc {
    std::shared_ptr<const RgbLut> lut;
    explicit operator bool()const noexcept{return bool(lut);}
    void store(std::uint8_t* dst,double c,double m,double y,double k)const;
};
CmykIcc read_cmyk_icc(std::span<const std::uint8_t> bytes);
// Assemble complete, ordered APP2 ICC chunks, including out-of-order streams.
std::vector<std::uint8_t> jpeg_profile(std::span<const std::uint8_t> bytes);
void manage_jpeg(Image& image,std::span<const std::uint8_t> bytes);
struct MatrixIcc {
    std::shared_ptr<const RgbLut> lut;
    std::array<double,3> lookup(std::array<double,3> rgb)const;
    std::array<std::array<double,3>,3> columns{};
    std::array<std::array<double,4097>,3> curves{};
};
bool gray_icc(std::span<const std::uint8_t>) noexcept;
void read_matrix_icc(MatrixIcc& dst,std::span<const std::uint8_t> profile,bool gray);
// HEIF RGB matrix/TRC profiles with D50 XYZ connection space. Convert
// straight BGRA in place, leaving opacity untouched.
void heif_icc_to_srgb(Image& im,std::span<const std::uint8_t> bytes,const HeifColor* profile,unsigned workers=1,bool allow_matrix_fallback=false);
}
