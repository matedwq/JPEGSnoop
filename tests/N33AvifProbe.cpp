// Direct viewer qualification before the application admission check.
#include "../source/native_media/upstream/avif_raster.hpp"
#include "../source/native_media/upstream/decode_policy.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace fs=std::filesystem;
namespace {
void save(fs::path path,const char* ext,const void* data,std::size_t size) {
    std::ofstream out(path.replace_extension(ext),std::ios::binary);
    out.write(static_cast<const char*>(data),static_cast<std::streamsize>(size));
    out.close();
    if (!out.good()) throw std::runtime_error("AVIF output");
}

void probe(const fs::path& path) {
    std::ifstream in(path,std::ios::binary);
    if (!in) throw std::runtime_error("AVIF input");
    const std::vector<std::uint8_t> data{std::istreambuf_iterator<char>(in),{}};
    cpv::ScopedDecodePolicy scope({true,false,false});
    const auto graph=cpv::parse_heif_properties(data);
    auto info=cpv::inspect_avif_image(data);
    const auto im=cpv::decode_avif_image_primary(data);
    if (im.width!=info.output_width || im.height!=info.output_height || info.base_preview ||
        !im.width || !im.height || im.pixels.size()!=std::size_t(im.width)*im.height*4)
        throw std::runtime_error("AVIF geometry");
    std::vector<std::uint16_t> samples;
    for (const auto& item:graph.items.items) if (item.type==cpv::fourcc('a','v','0','1')) {
        auto primary=cpv::parse_avif_item(data,graph,item.id,item.id==info.alpha_id);
        auto raster=cpv::decode_avif_item_raster(primary);
        for (const auto& plane:raster.planes)
            samples.insert(samples.end(),plane.samples.begin(),plane.samples.end());
    }
    if (samples.empty()) throw std::runtime_error("missing AV1 samples");
    save(path,".bgra",im.pixels.data(),im.pixels.size());
    save(path,".yuv",samples.data(),samples.size()*sizeof(samples.front()));
}
}
#ifdef _WIN32
int wmain(int argc,wchar_t** argv) {
#else
int main(int argc,char** argv) {
#endif
    try {
        if (argc!=2) throw std::runtime_error("expected AVIF folder");
        unsigned count=0;
        for (auto& f:fs::directory_iterator(fs::path(argv[1]))) if (f.path().extension()==".iso") {
            try { probe(f.path()); ++count; }
            catch (const std::exception& e) { std::cerr << f.path() << " " << e.what() << '\n'; }
        }
        if (count!=86) throw std::runtime_error("AVIF viewer count");
    } catch (const std::exception& e) {std::cerr << e.what() << '\n';return 1;}
    return 0;
}
