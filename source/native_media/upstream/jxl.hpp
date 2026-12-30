#pragma once
#include "bmp.hpp"
#include <memory>
namespace cpv {
struct JxlInfo {
    unsigned width{},height{},depth{8},alpha{},orientation{1};
    bool gray{},xyb{true},animated{},modular{},associated{},ycbcr{};
    unsigned transfer{13},primaries{1},tps{100},den{1},loops{};
    bool timecodes{},icc{};
    unsigned exponent{},alphaExponent{},extras{},alphaIndex{},previewW{},previewH{};
    bool premultiplied[8]{};
    unsigned extraDepth[8]{},extraExponent[8]{},dimShift[8]{};
    unsigned blackIndex{8};
    float gamma{};
    unsigned customWeights{},spots{},spotIndex[8]{};
    float weights[280]{},spot[8][4]{};
    unsigned spotDepth[8]{},spotExponent[8]{};
    bool customMatrix{};
    float matrix[9]{},bias[3]{},quant[4]{.945349927f,.929945501f,.950064897f,.145f};
    unsigned frames{},sections{};
    std::uint64_t work{};
};
class JxlPlayback {
    struct Stream;
    std::unique_ptr<Stream> stream_;
    Image frame_;
    JxlPlayback(std::span<const std::uint8_t>,bool,bool,std::vector<std::uint8_t>*);
    void prepare();
    bool refining_{};
    std::vector<std::uint32_t> delays_;
    std::size_t current_{};
    std::uint64_t plays_{};
    unsigned loops_{};
    bool done_{};
public:
    explicit JxlPlayback(std::span<const std::uint8_t> bytes,bool poster=false,bool progressive=false);
    explicit JxlPlayback(std::vector<std::uint8_t>&& bytes,bool poster=false,bool progressive=false);
    JxlPlayback(JxlPlayback&&) noexcept;
    JxlPlayback& operator=(JxlPlayback&&) noexcept;
    ~JxlPlayback();
    const Image& image()const noexcept{return frame_;}
    Image release_image(){return std::move(frame_);}
    std::size_t index()const noexcept{return current_;}
    std::size_t count()const noexcept{return delays_.size();}
    std::uint64_t completed_plays()const noexcept{return plays_;}
    bool finished()const noexcept{return done_;}
    std::uint32_t delay_ms()const noexcept{return refining_?16:delays_[current_];}
    bool advance();
};
bool has_jxl_signature(std::span<const std::uint8_t>) noexcept;
JxlInfo jxl_info(std::span<const std::uint8_t>);
// Decode only the first useful image, preserving the shell's independent budgets.
Image jxl_thumbnail(std::span<const uint8_t> bytes,unsigned edge,unsigned maxAxis,
    std::uint64_t pixels,unsigned frames,JxlInfo& info,bool& preview,
    std::vector<int>& gray,std::uint64_t grayLimit);
// Read one independent modular DNG segment at the original precision.
// Sensor codes must never go through the 8-bit display transform.
std::vector<std::uint16_t> jxl_sensor(std::span<const std::uint8_t>,unsigned width,unsigned height,
                                      unsigned channels,unsigned depth);
Image decode_jxl(std::span<const std::uint8_t>);
}
