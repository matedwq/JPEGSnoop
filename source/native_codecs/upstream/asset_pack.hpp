#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>
namespace cpv::pack {
using Bytes=std::vector<std::uint8_t>;
using View=std::span<const std::uint8_t>;
constexpr std::size_t limit=64u*1024u*1024u;
enum class Method:std::uint8_t {raw=0,rle=1,lzss=2,huffman=3,lzss_huffman=4,deflate=5};
Bytes encode_rle(View input);
Bytes encode_lzss(View input,unsigned search_depth=128);
Bytes encode_huffman(View input);
Bytes decode_huffman(View input,std::size_t expected);
Bytes wrap_lzss_huffman(View lzss);
Bytes decode_lzss_huffman(View input,std::size_t expected);
Bytes decode_lzss(View input,std::size_t expected);
Bytes decode(Method method,View input,std::size_t expected);
}
