#pragma once
#include "asset_pack.hpp"
namespace cpv::deflate {
using pack::Bytes;using pack::View;
// RFC 1950 zlib stream; exact output size, bounded by pack::limit.
Bytes inflate_zlib(View input,std::size_t expected);
// RFC 1951 encoder: independently selectable block types or smallest stream.
enum class BlockMode {stored,fixed,dynamic,adaptive};
Bytes encode_zlib(View input,unsigned search_depth=128,BlockMode mode=BlockMode::adaptive);
}
