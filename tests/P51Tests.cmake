# P5.1 isolated library tests; never links the MFC product or external codecs.
get_filename_component(P51_TEST_DIR "${CMAKE_CURRENT_LIST_DIR}" ABSOLUTE)
set(P51_CODEC_DIR "${P51_TEST_DIR}/../source/native_codecs")
add_library(P51DispatchShim OBJECT "${P51_TEST_DIR}/P51DispatchShim.cpp")
target_include_directories(P51DispatchShim PRIVATE "${P51_CODEC_DIR}/upstream")
add_library(P51JpegScalar STATIC "${P51_CODEC_DIR}/upstream/jpeg.cpp" "${P51_CODEC_DIR}/upstream/jpeg_idct.cpp" "${P51_CODEC_DIR}/upstream/jpeg_color.cpp")
target_include_directories(P51JpegScalar PRIVATE "${P51_CODEC_DIR}/upstream")
target_compile_definitions(P51JpegScalar PRIVATE CPV_JPEG_FORCE_SCALAR=1 decode_jpeg=decode_jpeg_scalar decode_checked_jpeg=decode_checked_jpeg_scalar decode_jpeg_tiff=decode_jpeg_tiff_scalar jpeg_idct=jpeg_idct_scalar jpeg_color=jpeg_color_scalar)
if(MSVC)
  target_compile_options(P51JpegScalar PRIVATE /W4 /utf-8 /fp:strict)
else()
  target_compile_options(P51JpegScalar PRIVATE -Wall -Wextra -Wpedantic -ffp-contract=off)
endif()
if(NOT JPEGSNOOP_CODEC_AVX2)
  add_library(P51ScalarKernelTraps OBJECT "${P51_TEST_DIR}/P51ScalarOnlyKernelStubs.cpp")
  target_include_directories(P51ScalarKernelTraps PRIVATE "${P51_CODEC_DIR}/upstream")
endif()
set(P51_UPSTREAM_TESTS
  apng_canvas_tests
  apng_tests
  bmp_tests
  deflate_tests
  gif_final_tests
  gif_playback_tests
  gif_tests
  jpeg_cmyk_oracle
  jpeg_cmyk_tests
  jpeg_color_tests
  jpeg_extended_tests
  jpeg_final_tests
  jpeg_idct_tests
  jpeg_multiscan_tests
  jpeg_progressive_tests
  jpeg_tests
  png_color_tests
  png_tests
  tiff_big_tests
  tiff_fax_tests
  tiff_lzw_tests
  tiff_packbits_tests
  tiff_predictor_tests
  tiff_tests
  webp_alpha_tests
  webp_animation_tests
  webp_canvas_tests
  webp_container_tests
  webp_lossless_tests
  webp_vp8_color_tests
  webp_vp8_filter_tests
  webp_vp8_reconstruct_tests
  webp_vp8_residual_tests
  webp_vp8_tests
)
foreach(test IN LISTS P51_UPSTREAM_TESTS)
  add_executable(P51_${test} "${P51_TEST_DIR}/P51Upstream/${test}.cpp")
  target_link_libraries(P51_${test} PRIVATE JpegsnoopNativeCodecs)
  if(test STREQUAL "png_color_tests" OR test STREQUAL "tiff_tests" OR test STREQUAL "tiff_big_tests")
    target_sources(P51_${test} PRIVATE $<TARGET_OBJECTS:P51DispatchShim>)
  endif()
  if(test STREQUAL "jpeg_final_tests")
    target_link_libraries(P51_${test} PRIVATE P51JpegScalar)
  endif()
  if(NOT JPEGSNOOP_CODEC_AVX2)
    target_sources(P51_${test} PRIVATE $<TARGET_OBJECTS:P51ScalarKernelTraps>)
  endif()
  if(MSVC)
    target_compile_options(P51_${test} PRIVATE /W4 /utf-8 /fp:strict)
  else()
    target_compile_options(P51_${test} PRIVATE -Wall -Wextra -Wpedantic -ffp-contract=off)
  endif()
  add_test(NAME P51_${test} COMMAND P51_${test})
endforeach()
foreach(name P51NativeCodecsTest P51NativeCodecsCli)
  add_executable(${name} "${P51_TEST_DIR}/${name}.cpp")
  target_link_libraries(${name} PRIVATE JpegsnoopNativeCodecs)
  if(MSVC)
    target_compile_options(${name} PRIVATE /W4 /WX /utf-8 /fp:strict)
  else()
    target_compile_options(${name} PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
endforeach()
add_test(NAME P51_adapter_contract COMMAND P51NativeCodecsTest)
