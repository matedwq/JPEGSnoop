#pragma once
#include "webp_container.hpp"
#include "bmp.hpp"
namespace cpv {
// RFC 6386 boolean arithmetic decoder, bounded to one partition.
class Vp8Bool {
    std::span<const std::uint8_t> bytes_;
    std::size_t bit_{8};
    unsigned range_{255},value_{};
public:
    explicit Vp8Bool(std::span<const std::uint8_t> bytes);
    bool read(unsigned probability=128);
    unsigned literal(unsigned bits);
    int signed_literal(unsigned bits);
};
struct Vp8Header {
    unsigned width{},height{},version{},horizontal_scale{},vertical_scale{};
    bool color_space{},clamping{},segmented{},update_map{},update_features{},absolute{};
    std::array<int,4> segment_quant{},segment_filter{};
    std::array<unsigned,3> segment_prob{255,255,255};
    bool simple_filter{},filter_deltas{},update_filter_deltas{};
    unsigned filter_level{},sharpness{},quantizer{};
    std::array<int,4> ref_delta{},mode_delta{};
    std::array<int,5> quant_delta{};
    bool refresh_entropy{};
    WebpRange control;
    std::vector<WebpRange> coefficients;
};
// Read only key-frame control prefix through refresh_entropy and partition bounds.
// Probability updates, macroblock syntax, coefficients and pixels are deferred.
Vp8Header read_vp8_header(std::span<const std::uint8_t> payload);
// RFC 6386 enum ordering; 4 = per-4x4 luma prediction.
enum class Vp8Mode : std::uint8_t { dc=0,vertical=1,horizontal=2,true_motion=3,blocks=4 };
struct Vp8Macroblock {
    std::uint8_t segment{};
    bool skip{};
    Vp8Mode y{},uv{};
    // RFC 4x4 ordering: DC, TM, VE, HE, LD, RD, VR, VL, HD, HU.
    std::array<std::uint8_t,16> subblock{};
};
struct Vp8KeyframeModes {
    Vp8Header header;
    unsigned mb_width{},mb_height{};
    // Flattened [type][band][context][node] = [4][8][3][11].
    std::array<std::uint8_t,1056> coefficient_probabilities{};
    bool use_skip{};
    unsigned skip_probability{};
    std::vector<Vp8Macroblock> macroblocks;
};
Vp8KeyframeModes read_vp8_modes(std::span<const std::uint8_t> payload);
using Vp8Coefficients=std::array<std::int16_t,16>;
struct Vp8QuantMatrix {
    unsigned y_dc{},y_ac{},y2_dc{},y2_ac{},uv_dc{},uv_ac{};
};
struct Vp8Residual {
    bool has_y2{};
    // Raster order within each block (zig-zag unpacked); Y2, Y[16], U[4], V[4].
    std::array<Vp8Coefficients,25> blocks{};
};
struct Vp8ResidualFrame {
    Vp8KeyframeModes modes;
    std::array<Vp8QuantMatrix,4> quant;
    std::vector<Vp8Residual> residuals;
};
Vp8QuantMatrix vp8_quant_matrix(const Vp8Header& h,unsigned segment);
std::array<std::int32_t,16> vp8_dequantize(const Vp8Coefficients& block,unsigned dc,unsigned ac);
Vp8ResidualFrame read_vp8_residuals(std::span<const std::uint8_t> payload);
using Vp8TransformBlock=std::array<std::int32_t,16>;
Vp8TransformBlock vp8_inverse_dct(const Vp8TransformBlock& block);
Vp8TransformBlock vp8_inverse_wht(const Vp8TransformBlock& block);
std::array<std::uint8_t,16> vp8_predict4(unsigned mode,
    const std::array<std::uint8_t,8>& top,const std::array<std::uint8_t,4>& left,std::uint8_t corner);
struct Vp8Plane {
    unsigned width{},height{},stride{},padded_height{};
    std::vector<std::uint8_t> pixels;
};
struct Vp8Yuv {
    Vp8Plane y,u,v;
};
// Reconstruction BEFORE loop filtering. Planes retain macroblock padding.
Vp8Yuv reconstruct_vp8(const Vp8ResidualFrame& frame);
Vp8Yuv decode_vp8_unfiltered(std::span<const std::uint8_t> payload);
struct Vp8FilterStrength {unsigned level{},interior{},limit{},hev{};};
Vp8FilterStrength vp8_filter_strength(const Vp8Header& header,unsigned segment,bool intra4);
void vp8_loop_filter(Vp8Yuv& yuv,const Vp8ResidualFrame& frame);
Vp8Yuv decode_vp8_filtered(std::span<const std::uint8_t> payload);
// Centered chroma interpolation and opaque BGRA (studio-range BT.601).
enum class Vp8Path { scalar, avx2, neon };
Vp8Path vp8_color_path(unsigned width) noexcept;
Image vp8_to_bgra_scalar(const Vp8Yuv& yuv);
namespace detail {
// Called only for complete groups strictly after the first pixel.
// For n blocks the caller guarantees 16*n luma and 8*n+1 chroma samples.
void vp8_blocks(unsigned n,const std::uint8_t* y,const std::uint8_t* u,const std::uint8_t* u2,
                const std::uint8_t* v,const std::uint8_t* v2,std::uint8_t* out) noexcept;
}
Image vp8_to_bgra(const Vp8Yuv& yuv);
Image decode_vp8(std::span<const std::uint8_t> payload);
}
