# The pinned viewer revision and reversible edits are recorded in PROVENANCE.json.
include(Sources.cmake)
add_library(JpegsnoopNativeMedia STATIC ${VIEWER_SOURCES} IsoMedia.cpp MediaPixel.cpp Still.cpp)
target_compile_features(JpegsnoopNativeMedia PUBLIC cxx_std_23)
# Isolate the dependency closure from P5.1's previous viewer ABI.
target_compile_definitions(JpegsnoopNativeMedia PRIVATE cpv=jpegsnoop_media_viewer NOMINMAX)
if(MSVC)
  target_compile_options(JpegsnoopNativeMedia PRIVATE /W4 /utf-8 /fp:precise /permissive-)
else()
  # Match the P5.1 split between unmodified upstream and application code.
  target_compile_options(JpegsnoopNativeMedia PRIVATE -Wall -Wextra -Wpedantic -fno-fast-math -ffp-contract=off)
  set_source_files_properties(IsoMedia.cpp MediaPixel.cpp Still.cpp PROPERTIES COMPILE_OPTIONS -Werror)
endif()
if(JPEGSNOOP_CODEC_X64)
  target_sources(JpegsnoopNativeMedia PRIVATE MediaCpu.cpp)
  if(JPEGSNOOP_CODEC_AVX2)
    target_sources(JpegsnoopNativeMedia PRIVATE upstream/arch/amd64/yuv_avx2.cpp)
    target_compile_definitions(JpegsnoopNativeMedia PRIVATE JPEGSNOOP_MEDIA_AVX2=1)
    set_source_files_properties(upstream/arch/amd64/yuv_avx2.cpp PROPERTIES
      COMPILE_OPTIONS "$<IF:$<CXX_COMPILER_ID:MSVC>,/arch:AVX2,-mavx2>")
  endif()
endif()
target_link_libraries(JpegsnoopNativeMedia PRIVATE JpegsnoopNativeCodecs)
