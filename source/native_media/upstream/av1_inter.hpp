#pragma once
#include "av1_prefilter_frame.hpp"
#include <memory>
#include "av1_grain_header.hpp"

namespace cpv {
struct Av1SavedCdfs;
struct Av1MotionSample {
    Av1Displacement mv;
    int denominator{};
};
struct Av1Picture {
    Av1NativeRaster raster;
    Av1GrainHeader grain;
    Av1Quantization quant;
    Av1FilterHeader filter;
    std::vector<unsigned char> segments;
    std::shared_ptr<Av1SavedCdfs> entropy;
    bool showable{},key{};
    std::array<unsigned, 7> hints{};
    std::vector<Av1MotionSample> field;
};
// A decoder owns eight slots. Slots refreshed by the same frame share the
// immutable planar picture. A displayed picture lives through the next call
// only if retained by the caller or referenced by the bitstream.
class Av1Video {
    std::array<std::shared_ptr<const Av1Picture>, 8> slots_{};
    std::weak_ptr<const Av1Picture> shownKey_;
    std::vector<std::uint8_t> header_;
    std::uint64_t work_{};
    std::shared_ptr<const Av1Picture> decode_sample(std::span<const std::uint8_t>,bool,unsigned,bool);

  public:
    std::shared_ptr<const Av1Picture> decode(std::span<const std::uint8_t>, bool layered = false,unsigned point=0);
    // A reference-only alpha sample updates the slots but has no new display.
    std::shared_ptr<const Av1Picture> decode_mask(std::span<const std::uint8_t> bytes){
        return decode_sample(bytes,true,0,true);
    }
};
struct Av1VideoFrame {
    // Shared still-image pipeline receives geometry only. Display order,
    // prediction references and entropy inheritance are tracked separately.
    Av1FramePrefix geometry;
    Av1GrainHeader grain;
    Av1Quantization quant;
    Av1FilterHeader loop;
    std::array<unsigned,7> ref_slot{};
    std::vector<unsigned char> segments;
    Av1TileExtent tile{};
    unsigned context_tile{};
    std::shared_ptr<Av1SavedCdfs> saved, initial;
    bool inside(unsigned row,unsigned col)const{
        return row>=tile.mi_y0&&row<tile.mi_y1&&col>=tile.mi_x0&&col<tile.mi_x1;
    }
    bool inter{}, show{}, showable{}, motion_switch{}, temporal{}, integer{}, high_precision{};
    bool warped_motion{}, compound{}, skip_mode{};
    std::array<unsigned, 2> skip_pair{};
    bool read_skip(Av1RangeDecoder &, const Av1PartitionLeaf &);
    unsigned refresh{255}, primary{7}, filter{};
    std::array<const Av1Picture *, 7> refs{};
    std::shared_ptr<Av1SavedCdfs> entropy;
    struct Motion {
        Av1Displacement mv;
        unsigned char width{}, height{};
        bool explicit_mv{}, skip{}, blended{}, masked{}, weighted{}, global{};
        unsigned char second{};
        Av1Displacement mv2{};
    };
    std::vector<Motion> motion;
    std::vector<Av1MotionSample> projected;
    void project_field(unsigned hint_bits);
    void save_field(Av1Picture &, unsigned hint_bits) const;
    std::vector<unsigned char> neighbors;
    std::vector<std::array<unsigned char, 2>> filters;
    void prepare(const Av1TileLayout &, const Av1Quantization &, const Av1FilterHeader &);
    void begin(Av1TileResidualReader &,const Av1TileExtent &);
    void finish(Av1TileResidualReader &);
    void modes(Av1RangeDecoder &, Av1LeafPrefix &, Av1IntraModeCdfs &, const Av1Sequence &, const Av1FramePrefix &,
               int, int);
};
Av1NativeRaster present_av1_picture(const Av1Picture &);
Av1NativeRaster decode_av1_video_frame(std::span<const std::uint8_t>, Av1VideoFrame &);
void av1_blend_reference(const Av1PredictionPlane &, const Av1Sequence &, const Av1LeafPrefix &,
                         const Av1ResidualTx &, std::span<std::uint16_t>);
bool av1_warp_samples(const Av1VideoFrame &, Av1LeafPrefix &);
void av1_validate_warp(Av1LeafPrefix::Warp&);
void av1_warp_predict(const Av1Sequence &, const Av1LeafPrefix &, const Av1ResidualTx &, std::span<std::uint16_t>,int* compound=nullptr);
void av1_predict_reference(const Av1Sequence &, const Av1FramePrefix &, const Av1LeafPrefix &,
                           const Av1ResidualTx &, std::span<std::uint16_t>);
} // namespace cpv
