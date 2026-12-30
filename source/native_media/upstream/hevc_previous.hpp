#pragma once
#include "hevc_visible.hpp"
namespace cpv {
// Low-delay single-reference streams. The collocated motion field is
// sampled on a 16x16 grid. Both temporal distances are one picture.
struct HevcPrevious {
    struct Vector {int x{},y{};bool valid{};};
    std::vector<Vector> field;
    HevcVisiblePicture image;
    void decode(const HevcPicture&);
};
}
