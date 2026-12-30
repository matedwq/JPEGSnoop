// N1.2 test-only reference reader for the Linux replay. Never linked into JPEGsnoop.
#include <cstdio>
#include <cstddef>
#include <string_view>
#include <jpeglib.h>

int main(int argc, char** argv) {
    const bool four = argc == 2 && std::string_view(argv[1]) == "--cmyk";
    const bool sequential = argc == 2 && std::string_view(argv[1]) == "--sequential";
    if (argc != 1 && !four && !sequential) return 1;
    jpeg_decompress_struct frame{};
    jpeg_error_mgr error{};
    frame.err = jpeg_std_error(&error);
    jpeg_create_decompress(&frame);
    jpeg_stdio_src(&frame, stdin);
    if (jpeg_read_header(&frame, TRUE) != JPEG_HEADER_OK || frame.arith_code ||
        frame.data_precision != 8 || frame.image_width > 8192 || frame.image_height > 8192 ||
        frame.image_width * frame.image_height > 8u * 1024u * 1024u) return 1;
    int color = frame.jpeg_color_space == JCS_RGB;
    if (four) {
        if (frame.num_components != 4) return 1;
        if (!frame.saw_Adobe_marker && frame.jpeg_color_space == JCS_CMYK) {
            for (int i = 0; i < 4; ++i)
                if (frame.comp_info[i].component_id != "CMYK"[i]) return 1;
            color = 2;
        } else if (frame.saw_Adobe_marker && frame.Adobe_transform == 0 && frame.jpeg_color_space == JCS_CMYK) {
            color = 3;
        } else if (frame.saw_Adobe_marker && frame.Adobe_transform == 2 && frame.jpeg_color_space == JCS_YCCK) {
            color = 4;
        } else return 1;
    } else if (bool(frame.progressive_mode) == sequential || (frame.num_components != 1 && frame.num_components != 3) ||
        (frame.jpeg_color_space != JCS_GRAYSCALE && frame.jpeg_color_space != JCS_YCbCr &&
         frame.jpeg_color_space != JCS_RGB)) return 1;

    auto* arrays = jpeg_read_coefficients(&frame);
    if (!arrays) return 2;
    std::printf("%u %u %d %d %d\n", frame.image_width, frame.image_height, frame.num_components,
                color, frame.input_scan_number);
    for (int i = 0; i < frame.num_components; ++i) {
        const auto& p = frame.comp_info[i];
        if (!p.quant_table) return 3;
        std::printf("%d %d %u %u\n", p.h_samp_factor, p.v_samp_factor, p.width_in_blocks, p.height_in_blocks);
        for (auto q : p.quant_table->quantval) std::printf("%d ", int(q));
        std::putchar('\n');
        for (JDIMENSION y = 0; y < p.height_in_blocks; ++y) {
            auto row = (*frame.mem->access_virt_barray)(reinterpret_cast<j_common_ptr>(&frame), arrays[i], y, 1, FALSE);
            for (JDIMENSION x = 0; x < p.width_in_blocks; ++x) {
                for (auto value : row[0][x]) std::printf("%d ", int(value));
                std::putchar('\n');
            }
        }
    }
    if (!jpeg_finish_decompress(&frame) || frame.err->num_warnings) return 4;
    jpeg_destroy_decompress(&frame);
}
