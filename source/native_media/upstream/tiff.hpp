#pragma once
#include "bmp.hpp"
#include <string_view>

namespace cpv {
// A memory view or an exact, random-access, read-only source. A short read
// must throw. Neither the source nor any borrowed span escapes a call.
struct TiffInput {
    std::span<const std::uint8_t> memory{};
    std::uint64_t length{};
    void* context{};
    void (*read)(void*,std::uint64_t,std::span<std::uint8_t>){};
    bool concurrent{}; // read callback serializes its own file position
    bool contiguousOnly{}; // fail closed before any general-purpose strip decode
    TiffInput(std::span<const std::uint8_t> data):memory(data),length(data.size()){}
    TiffInput(std::uint64_t size,void* object,decltype(read) reader):length(size),context(object),read(reader){}
};
struct TiffLevel {
    std::uint64_t offset{};
    unsigned width{},height{},orientation{};
    bool alpha{};
};
struct TiffPage {
    TiffLevel full;
    std::vector<TiffLevel> levels;
    unsigned epsg{};
};
std::vector<TiffPage> tiff_pages(TiffInput input,bool firstOnly=false,unsigned entryLimit=4096);
TiffLevel tiff_level(const TiffPage& page,unsigned edge);
// Half-open, oriented display coordinates. Zero dimensions mean full page.
// Optional reduction uses exact area integration, including fractional edges.
std::string_view tiff_format(TiffInput input) noexcept;
struct TiffRegion {
    unsigned x{},y{},width{},height{},targetWidth{},targetHeight{};
    bool premultiply{};
};
Image decode_tiff_region(TiffInput input,std::uint64_t directory,TiffRegion region={});
// Display fallback for a physically truncated, contiguous strip raster.
Image recover_tiff_rows(TiffInput input,std::uint64_t directory);
struct TiffCoding {unsigned compression,photometric,depth;};
TiffCoding tiff_coding(TiffInput input);
Image decode_tiff(std::span<const std::uint8_t> bytes);
}
namespace cpv {
// A bounded initial view. Keep page.full as the coordinate space for zoom.
Image tiff_overview(TiffInput input,const TiffPage& page);
}
