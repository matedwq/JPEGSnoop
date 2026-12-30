#pragma once
#include "av1_prefilter_frame.hpp"
#include "bmp.hpp"
namespace cpv {
// Default conversion preserves nonlinear SDR code values. Display mode
// accepts linear, PQ and HLG transfer for the SDR viewer. Unspecified matrix uses BT.601;
// unspecified chroma position uses centered samples (explicit policy).
struct Av1DisplayColor {unsigned primaries,transfer,matrix,full_range;};
Image av1_to_bgra(const Av1NativeRaster& raster,bool display=false,unsigned edge=0,unsigned workers=3,
                  const Av1DisplayColor* override_color=nullptr);
}
