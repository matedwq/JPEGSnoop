cmake_minimum_required(VERSION 3.24)
project(JpegsnoopNativeRuntime LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
option(JPEGSNOOP_RUNTIME_TESTS "Build integration probes, without changing product dispatch" ON)
set(JPEGSNOOP_CODEC_TESTS OFF CACHE BOOL "Standalone foundation gates remain separate" FORCE)

# Do not edit these qualified source/build snapshots to combine their owners.
add_subdirectory(../native_forensic "${CMAKE_CURRENT_BINARY_DIR}/forensic")
add_subdirectory(../native_app "${CMAKE_CURRENT_BINARY_DIR}/configuration")
add_subdirectory(../native_codecs/tiff_pages "${CMAKE_CURRENT_BINARY_DIR}/tiff_pages")
add_subdirectory(../native_codecs/psd "${CMAKE_CURRENT_BINARY_DIR}/psd")

add_subdirectory(../native_media "${CMAKE_CURRENT_BINARY_DIR}/media")

# Keep ISA-specific objects separate. The baseline x64 path, including
# CPUID and OSXSAVE checks, is compiled without /arch:AVX2.
target_compile_features(JpegsnoopNativeCodecs PUBLIC cxx_std_23)
option(JPEGSNOOP_WEBP_SIMD "Use available VP8 color kernels" ON)
if(JPEGSNOOP_WEBP_SIMD AND JPEGSNOOP_CODEC_X64 AND JPEGSNOOP_CODEC_AVX2)
  target_sources(JpegsnoopNativeCodecs PRIVATE ../native_codecs/WebpAvx2.cpp)
  target_compile_definitions(JpegsnoopNativeCodecs PRIVATE JPEGSNOOP_WEBP_AVX2=1)
  set_source_files_properties(../native_codecs/WebpAvx2.cpp TARGET_DIRECTORY JpegsnoopNativeCodecs
    PROPERTIES COMPILE_OPTIONS "$<IF:$<CXX_COMPILER_ID:MSVC>,/arch:AVX2,-mavx2>")
elseif(JPEGSNOOP_WEBP_SIMD AND JPEGSNOOP_CODEC_ARM64)
  target_sources(JpegsnoopNativeCodecs PRIVATE ../native_codecs/WebpNeon.cpp)
  target_compile_definitions(JpegsnoopNativeCodecs PRIVATE JPEGSNOOP_WEBP_NEON=1)
endif()

add_library(JpegsnoopRecoveryModules STATIC
  ../JpegCarver.cpp ../JpegIntegrity.cpp ../JpegRepair.cpp
  ../PngRecovery.cpp ../WebpRecovery.cpp ../TiffDngRecovery.cpp
  ../CameraRawRecovery.cpp ../HeifAvifRecovery.cpp ../HeifBuiltinDecoder.cpp
  ../ExtraImageRecovery.cpp ../VideoRecovery.cpp ../UnifiedSignatureScanner.cpp)
target_compile_features(JpegsnoopRecoveryModules PUBLIC cxx_std_23)
target_compile_definitions(JpegsnoopRecoveryModules PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)
if(MSVC)
  target_compile_options(JpegsnoopRecoveryModules PRIVATE /W4 /utf-8 /fp:precise /permissive-)
  if(JPEGSNOOP_CODEC_X64)
    target_sources(JpegsnoopRecoveryModules PRIVATE ../JpegAvx2.cpp)
    set_source_files_properties(../JpegAvx2.cpp PROPERTIES COMPILE_OPTIONS /arch:AVX2)
  endif()
else()
  target_compile_options(JpegsnoopRecoveryModules PRIVATE -Wall -Wextra -fno-fast-math -ffp-contract=off)
  target_link_libraries(JpegsnoopRecoveryModules PUBLIC ${CMAKE_DL_LIBS})
endif()
# This probe exercises ownership composition only; native batch parity is a
# separate frozen-product comparison in the integration workflow.
if(JPEGSNOOP_RUNTIME_TESTS)
  add_executable(N33AvifProbe ../../tests/N33AvifProbe.cpp)
  target_link_libraries(N33AvifProbe PRIVATE JpegsnoopNativeMedia)
  target_compile_definitions(N33AvifProbe PRIVATE cpv=jpegsnoop_media_viewer NOMINMAX)
  if(MSVC)
    target_compile_options(N33AvifProbe PRIVATE /W4 /WX /utf-8 /fp:precise)
  else()
    target_compile_options(N33AvifProbe PRIVATE -Wall -Wextra -Werror)
  endif()
  foreach(probe IN ITEMS N11IndexedBmpTest N11GifTest N11PngTest N11ApngTest N12JpegTest N12ProductTest N13WebpTest N14Vp8Test N21TiffTest N22RawTest N23PsdTest N31IsoTest N41StillTest)
    add_executable(${probe} ../../tests/${probe}.cpp)
    target_link_libraries(${probe} PRIVATE JpegsnoopNativeRuntime)
    target_compile_definitions(${probe} PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)
    if(MSVC)
      target_compile_options(${probe} PRIVATE /W4 /WX /utf-8 /fp:precise)
    else()
      target_compile_options(${probe} PRIVATE -Wall -Wextra -Werror)
    endif()
  endforeach()
  add_executable(NativeApplicationValidationTest ../../tests/NativeApplicationValidationTest.cpp)
  target_link_libraries(NativeApplicationValidationTest PRIVATE JpegsnoopNativeRuntime)
  target_compile_definitions(NativeApplicationValidationTest PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)
  if(MSVC)
    target_compile_options(NativeApplicationValidationTest PRIVATE /W4 /utf-8 /fp:precise)
  endif()
  add_executable(NativeApplicationOwnerTest ../../tests/NativeApplicationOwnerTest.cpp)
  target_link_libraries(NativeApplicationOwnerTest PRIVATE JpegsnoopNativeRuntime)
  target_compile_definitions(NativeApplicationOwnerTest PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)
  if(MSVC)
    target_compile_options(NativeApplicationOwnerTest PRIVATE /W4 /utf-8 /fp:precise)
  endif()
  if(WIN32)
    add_executable(NativeApplicationBatchCli ../../tests/NativeApplicationBatchCli.cpp)
    target_link_libraries(NativeApplicationBatchCli PRIVATE JpegsnoopNativeRuntime)
    target_compile_definitions(NativeApplicationBatchCli PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)
    if(MSVC)
      target_compile_options(NativeApplicationBatchCli PRIVATE /W4 /utf-8 /fp:precise)
    endif()
    add_executable(NativeApplicationCommandLineCli ../../tests/NativeApplicationCommandLineCli.cpp)
    target_link_libraries(NativeApplicationCommandLineCli PRIVATE JpegsnoopNativeRuntime)
    target_compile_definitions(NativeApplicationCommandLineCli PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)
    if(MSVC)
      target_compile_options(NativeApplicationCommandLineCli PRIVATE /W4 /utf-8 /fp:precise)
    endif()
  endif()
endif()
if(WIN32)
  # Preserve every existing decoder fallback. A missing restored archive is a
  # configure failure, never a silently reduced codec build.
  set(webp_root "${CMAKE_CURRENT_SOURCE_DIR}/../../third_party/libwebp/lib")
  if(JPEGSNOOP_CODEC_ARM64)
    set(webp_root "${webp_root}/ARM64")
    set(webp_names libwebp libwebpdemux libsharpyuv)
  else()
    set(webp_names libwebp libwebpdemux)
  endif()
  foreach(name IN LISTS webp_names)
    set(archive "${webp_root}/${name}.lib")
    if(NOT EXISTS "${archive}")
      message(FATAL_ERROR "Missing preserved fallback ${archive}; run Restore_WebP.ps1 for this architecture")
    endif()
    target_link_libraries(JpegsnoopRecoveryModules PUBLIC "${archive}")
  endforeach()
  target_compile_definitions(JpegsnoopRecoveryModules PRIVATE WEBP_BUNDLED_CODEC)
  target_link_libraries(JpegsnoopRecoveryModules PUBLIC windowscodecs ole32)
endif()

add_library(JpegsnoopNativeRuntime STATIC
  ../native_app/Document.cpp ../native_app/BatchCatalog.cpp
  ../native_app/LegacyBatchDecoder.cpp ../native_app/Batch.cpp
  ../native_app/SignatureStore.cpp ../native_app/CommandLine.cpp
  ../native_app/ThreadRuntime.cpp ../native_app/FileDiagnostics.cpp
  ../native_app/ImageValidation.cpp ../native_app/CameraIndex.cpp ../native_app/PsdDocument.cpp)
target_compile_features(JpegsnoopNativeRuntime PUBLIC cxx_std_23)
target_compile_definitions(JpegsnoopNativeRuntime PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)
target_include_directories(JpegsnoopNativeRuntime PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/../native_app")
target_link_libraries(JpegsnoopNativeRuntime PUBLIC JpegsnoopNativeForensic
  JpegsnoopNativeConfiguration JpegsnoopRecoveryModules
  JpegsnoopNativeTiffPages JpegsnoopNativePsd JpegsnoopNativeMedia)
if(MSVC)
  target_compile_options(JpegsnoopNativeRuntime PRIVATE /W4 /utf-8 /fp:precise /permissive-)
else()
  find_package(Threads REQUIRED)
  target_link_libraries(JpegsnoopNativeRuntime PUBLIC Threads::Threads)
  target_compile_options(JpegsnoopNativeRuntime PRIVATE -Wall -Wextra -Werror -fno-fast-math -ffp-contract=off)
endif()
# Keep a single CRT choice across the aggregate without mutating historical
# component build files (which used a fixed Release CRT for their own probes).
if(MSVC)
  foreach(target JpegsnoopNativeForensic JpegsnoopNativeConfiguration JpegsnoopRecoveryModules
                 JpegsnoopNativeRuntime JpegsnoopNativeCodecs JpegsnoopNativeTiffPages JpegsnoopNativePsd JpegsnoopNativeMedia)
    set_property(TARGET ${target} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
    set_property(TARGET ${target} PROPERTY INTERPROCEDURAL_OPTIMIZATION_RELEASE TRUE)
    target_compile_options(${target} PRIVATE $<$<CONFIG:Release>:/Gy> $<$<CONFIG:Release>:/Gw>)
    if(JPEGSNOOP_CODEC_X64)
      target_compile_options(${target} PRIVATE $<$<CONFIG:Release>:/Os>)
    endif()
  endforeach()
  # Match the original product's Release /GL, /Gy, /Gw and linker folding
  # across the final executable as well as its separately owned archives.
  target_link_options(JpegsnoopNativeRuntime INTERFACE
    $<$<CONFIG:Release>:/LTCG> $<$<CONFIG:Release>:/OPT:REF> $<$<CONFIG:Release>:/OPT:ICF>)
endif()
