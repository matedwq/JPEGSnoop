#pragma once
#include "P51Report.h"
#include "../source/native_codecs/tiff_pages/TiffPages.h"

namespace p52 {
inline void report(std::ostream& out, const jpegsnoop::codecs::tiff_pages::Result& r) {
    using jpegsnoop::codecs::name;
    out << std::boolalpha << "{\"summary\":"; p51::report(out, r.summary);
    out << ",\"main_chain_pages\":" << r.main_chain_pages
        << ",\"subifd_only_pages\":" << r.subifd_only_pages
        << ",\"edges_examined\":" << r.edges_examined
        << ",\"shared_references\":" << r.shared_references
        << ",\"entries_examined\":" << r.entries_examined
        << ",\"directory_graph_complete\":" << r.directory_graph_complete
        << ",\"private_image_data_present\":" << r.private_image_data_present
        << ",\"pages\":[";
    bool first = true;
    for (const auto& p : r.pages) {
        if (!first) out << ',';
        first = false;
        out << "{\"ifd_offset\":" << p.ifd_offset << ",\"main_chain\":" << p.main_chain
            << ",\"source_width\":" << p.source_width << ",\"source_height\":" << p.source_height
            << ",\"width\":" << p.width << ",\"height\":" << p.height
            << ",\"status\":"; p51::quoted(out, name(p.status));
        out << ",\"reason\":"; p51::quoted(out, name(p.reason));
        out << ",\"decode_attempted\":" << p.decode_attempted
            << ",\"decoded_pixel_bytes\":" << p.decoded_pixel_bytes << ",\"digest\":" << p.digest << '}';
    }
    out << "]}";
}
}
