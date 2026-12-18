cmake_minimum_required(VERSION 3.24)
project(JpegsnoopNativeCodecs LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
include(CheckCXXSourceCompiles)
check_cxx_source_compiles("
#if !defined(_M_X64) && !defined(__x86_64__) && !defined(__amd64__)
#error not x64
#endif
static_assert(sizeof(void*) == 8);
int main(){return 0;}" JPEGSNOOP_CODEC_X64)
check_cxx_source_compiles("
#if !defined(_M_ARM64) && !defined(__aarch64__)
#error not ARM64
#endif
static_assert(sizeof(void*) == 8);
int main(){return 0;}" JPEGSNOOP_CODEC_ARM64)
if(NOT JPEGSNOOP_CODEC_X64 AND NOT JPEGSNOOP_CODEC_ARM64)
  message(FATAL_ERROR "The bounded native codec profile admits x64 and ARM64 only")
endif()
option(JPEGSNOOP_CODEC_AVX2 "Build separately dispatched x64 AVX2 kernels" ${JPEGSNOOP_CODEC_X64})
option(JPEGSNOOP_CODEC_TESTS "Build the isolated P5.1 tests (no product integration)" ON)
if(JPEGSNOOP_CODEC_AVX2 AND NOT JPEGSNOOP_CODEC_X64)
  message(FATAL_ERROR "AVX2 kernels may only be compiled for x64")
endif()
add_library(JpegsnoopNativeCodecs STATIC
  Validation.cpp
  upstream/apng.cpp
  upstream/apng_canvas.cpp
  upstream/bmp.cpp
  upstream/deflate.cpp
  upstream/gif.cpp
  upstream/gif_playback.cpp
  upstream/jpeg.cpp
  upstream/jpeg_color.cpp
  upstream/jpeg_idct.cpp
  upstream/png.cpp
  upstream/tiff.cpp
  upstream/tiff_fax.cpp
  upstream/tiff_lzw.cpp
  upstream/tiff_packbits.cpp
  upstream/tiff_predictor.cpp
  upstream/webp_alpha.cpp
  upstream/webp_animation.cpp
  upstream/webp_canvas.cpp
  upstream/webp_container.cpp
  upstream/webp_lossless.cpp
  upstream/webp_vp8.cpp
  upstream/webp_vp8_color.cpp
  upstream/webp_vp8_filter.cpp
  upstream/webp_vp8_reconstruct.cpp
  upstream/webp_vp8_residual.cpp
)
target_include_directories(JpegsnoopNativeCodecs PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}" "${CMAKE_CURRENT_SOURCE_DIR}/upstream")
if(MSVC)
  target_compile_options(JpegsnoopNativeCodecs PRIVATE /W4 /utf-8 /fp:strict)
  set_source_files_properties(Validation.cpp PROPERTIES COMPILE_OPTIONS /WX)
else()
  target_compile_options(JpegsnoopNativeCodecs PRIVATE -Wall -Wextra -Wpedantic -ffp-contract=off)
  set_source_files_properties(Validation.cpp PROPERTIES COMPILE_OPTIONS -Werror)
endif()
if(JPEGSNOOP_CODEC_AVX2)
  target_sources(JpegsnoopNativeCodecs PRIVATE upstream/jpeg_idct_avx2.cpp upstream/jpeg_color_avx2.cpp)
  if(MSVC)
    set_source_files_properties(upstream/jpeg_idct_avx2.cpp upstream/jpeg_color_avx2.cpp PROPERTIES COMPILE_OPTIONS /arch:AVX2)
  else()
    set_source_files_properties(upstream/jpeg_idct_avx2.cpp upstream/jpeg_color_avx2.cpp PROPERTIES COMPILE_OPTIONS -mavx2)
  endif()
else()
  target_compile_definitions(JpegsnoopNativeCodecs PRIVATE CPV_JPEG_FORCE_SCALAR=1)
endif()
if(JPEGSNOOP_CODEC_TESTS)
  enable_testing()
  include("${CMAKE_CURRENT_SOURCE_DIR}/../../tests/P51Tests.cmake")
endif()
