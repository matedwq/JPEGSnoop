// Decoder-only adaptation of the qualified native inflater; see PROVENANCE.
#pragma once
#include "../upstream/deflate.hpp"

namespace cpv::deflate {
inline constexpr std::size_t prefix_input_limit = pack::limit + pack::limit / 4 + 65536;
struct InflatedPrefix {
    Bytes bytes;
    std::size_t consumed = 0; // zlib header, final DEFLATE block and Adler-32
};
// Decodes the leading RFC1950 stream. Its footer is located from BFINAL and
// the actual consumed bit count; following bytes are never guessed away.
// The same output and input limits / generic error contract as inflate_zlib.
InflatedPrefix inflate_zlib_prefix(View input, std::size_t expected);
} // namespace cpv::deflate
