#include "avif_transform.hpp"
#include "avif_container.hpp"
#include "heif_raster.hpp"
#include <utility>
namespace cpv {
namespace {
constexpr std::size_t budget=256u*1024u*1024u;
[[noreturn]] void malformed(const char* s){throw std::runtime_error(s);}
[[noreturn]] void unsupported(const char* s){throw AvifUnsupported(s);}
std::size_t raster_bytes(std::uint32_t width,std::uint32_t height){
    if(!width||!height)malformed("AVIF transform empty raster");
    if(width>65536||height>65536||std::uint64_t(width)*height>budget/4)
        unsupported("AVIF transform raster budget");
    return std::size_t(width)*height*4;
}
void kernel_bounds(const HeifSpatial& size){
    if(size.width>30000||size.height>30000)
        unsupported("AVIF geometric transform axis budget");
}
void crop_origin(std::uint32_t size,std::uint32_t extent,
    std::int32_t offset,std::uint32_t denominator){
    // The caller has checked extent <= size and a nonzero denominator.
    // With size <= 65536, each product is below 2^49, even for UINT32_MAX
    // denominators and INT32_MIN offsets. Cast before either multiplication.
    const auto distance=std::int64_t(size-extent);
    const auto numerator=distance*denominator+2*std::int64_t(offset);
    const auto divisor=2*std::int64_t(denominator);
    if(numerator<0||numerator>distance*divisor)
        malformed("AVIF clap origin outside raster");
    if(numerator%divisor)unsupported("AVIF fractional clap origin");
}
HeifSpatial crop_size(HeifSpatial size,const HeifAperture& aperture){
    if(!aperture.width_n||!aperture.width_d||!aperture.height_n||
       !aperture.height_d||!aperture.horizontal_d||!aperture.vertical_d)
        malformed("AVIF clap zero rational");
    if(aperture.width_n%aperture.width_d||aperture.height_n%aperture.height_d)
        unsupported("AVIF fractional clap extent");
    const auto width=aperture.width_n/aperture.width_d;
    const auto height=aperture.height_n/aperture.height_d;
    if(width>size.width||height>size.height)
        malformed("AVIF clap extent outside raster");
    crop_origin(size.width,width,aperture.horizontal_n,aperture.horizontal_d);
    crop_origin(size.height,height,aperture.vertical_n,aperture.vertical_d);
    kernel_bounds(size);
    return {width,height};
}
void once(unsigned& seen,unsigned kind){
    if(seen&kind)malformed("AVIF duplicate transform kind");
    seen|=kind;
}
} // namespace
HeifSpatial validate_avif_transforms(std::uint32_t width,std::uint32_t height,
    std::span<const HeifValue> transforms){
    (void)raster_bytes(width,height);
    if(transforms.size()>4)malformed("AVIF transform count");
    HeifSpatial size{width,height};unsigned seen=0;
    for(const auto& value:transforms){
        if(const auto* aperture=std::get_if<HeifAperture>(&value)){
            once(seen,1);size=crop_size(size,*aperture);
        }else if(const auto* rotation=std::get_if<HeifRotation>(&value)){
            once(seen,2);
            if(rotation->quarter_turns_ccw>3)malformed("AVIF irot reserved value");
            if(rotation->quarter_turns_ccw)kernel_bounds(size);
            if(rotation->quarter_turns_ccw&1)std::swap(size.width,size.height);
        }else if(const auto* mirror=std::get_if<HeifMirror>(&value)){
            once(seen,4);
            if(mirror->axis>1)malformed("AVIF imir reserved value");
            kernel_bounds(size);
        }else if(const auto* aspect=std::get_if<HeifAspect>(&value)){
            once(seen,8);
            if(!aspect->horizontal||!aspect->vertical)malformed("AVIF pasp zero spacing");
            if(aspect->horizontal!=aspect->vertical)unsupported("AVIF nonsquare pixel aspect");
        }else malformed("AVIF non-transform value in transform list");
    }
    return size;
}
Image apply_avif_transforms(Image image,std::span<const HeifValue> transforms){
    const auto expected=validate_avif_transforms(image.width,image.height,transforms);
    if(image.pixels.size()!=raster_bytes(image.width,image.height))
        malformed("AVIF transform raster size");
    for(const auto& value:transforms){
        if(const auto* aperture=std::get_if<HeifAperture>(&value))
            image=heif_crop(std::move(image),*aperture);
        else if(const auto* rotation=std::get_if<HeifRotation>(&value)){
            if(rotation->quarter_turns_ccw)image=heif_rotate(std::move(image),*rotation);
        }else if(const auto* mirror=std::get_if<HeifMirror>(&value))
            image=heif_mirror(std::move(image),*mirror);
    }
    if(image.width!=expected.width||image.height!=expected.height||
       image.pixels.size()!=raster_bytes(expected.width,expected.height))
        malformed("AVIF transform result geometry");
    return image;
}
} // namespace cpv
