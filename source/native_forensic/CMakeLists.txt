cmake_minimum_required(VERSION 3.20)
project(JpegsnoopNativeForensic LANGUAGES CXX)
add_library(JpegsnoopNativeForensic STATIC
    AnalysisSession.cpp
    General.cpp
    PsdDecoder.cpp
    DicomDecoder.cpp
    DicomTags.cpp
    ScanDecoder.cpp
    JpegDecoder.cpp
    SignatureDatabase.cpp
    TiffExport.cpp
    CpuFeatures.cpp
    ../native_core/RandomAccess.cpp
    ../native_core/ByteWindow.cpp
    ../native_core/ReadOnlyInput.cpp
)
target_compile_features(JpegsnoopNativeForensic PUBLIC cxx_std_23)
target_compile_definitions(JpegsnoopNativeForensic PRIVATE NDEBUG UNICODE _UNICODE NOMINMAX)
if(MSVC)
    set_property(TARGET JpegsnoopNativeForensic PROPERTY MSVC_RUNTIME_LIBRARY MultiThreaded)
    target_compile_options(JpegsnoopNativeForensic PRIVATE /utf-8 /fp:precise /permissive-)
    if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(AMD64|amd64|x86_64)$" AND NOT CMAKE_GENERATOR_PLATFORM MATCHES "ARM64")
        target_sources(JpegsnoopNativeForensic PRIVATE ../JpegIdctAvx2.cpp)
        set_source_files_properties(../JpegIdctAvx2.cpp PROPERTIES COMPILE_OPTIONS "/arch:AVX2")
    endif()
else()
    target_compile_options(JpegsnoopNativeForensic PRIVATE -fno-fast-math -ffp-contract=off)
endif()
