#pragma once
#include "../source/native_codecs/Validation.h"
#include <iostream>
#include <string_view>
namespace p51 {
inline void quoted(std::ostream& out, std::string_view s) {
    out << '"';
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') out << '\\' << static_cast<char>(c);
        else if (c >= 32 && c < 127) out << static_cast<char>(c);
        else { constexpr char hex[] = "0123456789abcdef"; out << "\\u00" << hex[c >> 4] << hex[c & 15]; }
    }
    out << '"';
}
inline void report(std::ostream& out, const jpegsnoop::codecs::Result& r) {
    using jpegsnoop::codecs::name;
    const auto& c = r.coverage;
    out << std::boolalpha << "{\"status\":"; quoted(out, name(r.status)); out << ",\"reason\":"; quoted(out, name(r.reason));
    out << ",\"format\":"; quoted(out, name(r.format)); out << ",\"inspection\":"; quoted(out, name(r.inspection));
    out << ",\"width\":" << r.width << ",\"height\":" << r.height << ",\"decode_attempted\":" << r.decode_attempted
        << ",\"supplied_bytes\":" << c.supplied_bytes << ",\"container_bytes\":" << c.container_bytes
        << ",\"container_extent_known\":" << c.container_extent_known << ",\"unexamined_trailing_bytes\":" << c.unexamined_trailing_bytes
        << ",\"expected_frames\":" << c.expected_frames << ",\"decoded_frames\":" << c.decoded_frames
        << ",\"composited_frames\":" << c.composited_frames << ",\"frame_count_known\":" << c.frame_count_known
        << ",\"poster_present\":" << c.poster_present << ",\"poster_decoded\":" << c.poster_decoded
        << ",\"untraversed_image_graph\":" << c.untraversed_image_graph << ",\"decoded_pixel_bytes\":" << r.decoded_pixel_bytes
        << ",\"composited_pixel_bytes\":" << r.composited_pixel_bytes << ",\"rectangle_digest\":" << r.rectangle_digest
        << ",\"canvas_digest\":" << r.canvas_digest << ",\"diagnostic\":";
    quoted(out, r.diagnostic.data()); out << '}';
}
}
