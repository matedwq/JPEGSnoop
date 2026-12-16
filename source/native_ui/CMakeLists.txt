cmake_minimum_required(VERSION 3.24)
project(JpegsnoopNativeFrontend LANGUAGES CXX RC)
if(NOT WIN32 OR NOT MSVC)
  message(FATAL_ERROR "The production frontend requires the Windows SDK and MSVC")
endif()
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
set(JPEGSNOOP_RUNTIME_TESTS OFF CACHE BOOL "Product build excludes observer executables" FORCE)
add_subdirectory(../native_runtime "${CMAKE_CURRENT_BINARY_DIR}/runtime")

# The generator is built for the machine executing the build. A cross ARM64
# product build on x64 must never attempt to run an ARM64 host utility.
if(CMAKE_HOST_SYSTEM_PROCESSOR MATCHES "^(ARM64|arm64|aarch64)$")
  set(resource_host ARM64)
else()
  set(resource_host x64)
endif()
set(resource_msbuild "${CMAKE_VS_MSBUILD_COMMAND}")
if(NOT resource_msbuild)
  unset(resource_msbuild)
  find_program(resource_msbuild NAMES MSBuild.exe msbuild REQUIRED)
endif()
set(resource_tool_dir "${CMAKE_CURRENT_BINARY_DIR}/resource-tool-${resource_host}")
set(resource_data_dir "${CMAKE_CURRENT_BINARY_DIR}/resource-data")
set(resource_generator "${CMAKE_CURRENT_SOURCE_DIR}/../build-tools/NativeUiResourceGenerator.vcxproj")
add_custom_command(OUTPUT "${resource_data_dir}/resources.stamp" "${resource_data_dir}/NativeUiResources.res"
  COMMAND "${resource_msbuild}" "${resource_generator}" /nologo /m:1
          /p:Configuration=Release "/p:Platform=${resource_host}"
          "/p:ResourceToolCache=${resource_tool_dir}" /v:minimal
  COMMAND "${resource_tool_dir}/NativeUiResourceGenerator.exe" "${resource_data_dir}"
  DEPENDS "${resource_generator}" ../build-tools/NativeUiResourceGenerator.cpp NativeResourceData.h
  VERBATIM)
add_custom_target(JpegsnoopNativeResources DEPENDS "${resource_data_dir}/resources.stamp" "${resource_data_dir}/NativeUiResources.res")

add_executable(JPEGsnoopNativeGUI WIN32
  ../NativeMain.cpp ../NativeJPEGsnoop.rc
  Application.cpp MainFrame.cpp
  NativeImageModel.cpp NativeImageRenderer.cpp NativeImageView.cpp
  DialogRuntime.cpp Dialogs.cpp MoreDialogs.cpp RemainingDialogs.cpp FormatSelectDialog.cpp)
add_dependencies(JPEGsnoopNativeGUI JpegsnoopNativeResources)
set_source_files_properties(../NativeJPEGsnoop.rc PROPERTIES
  OBJECT_DEPENDS "${resource_data_dir}/resources.stamp")
target_include_directories(JPEGsnoopNativeGUI PRIVATE "${resource_data_dir}")
target_compile_definitions(JPEGsnoopNativeGUI PRIVATE UNICODE _UNICODE NOMINMAX)
if(JPEGSNOOP_CODEC_ARM64)
  target_compile_definitions(JPEGsnoopNativeGUI PRIVATE JPEGSNOOP_ARM64)
endif()
target_compile_options(JPEGsnoopNativeGUI PRIVATE
  $<$<COMPILE_LANGUAGE:CXX>:/W4> $<$<COMPILE_LANGUAGE:CXX>:/WX>
  $<$<COMPILE_LANGUAGE:CXX>:/utf-8> $<$<COMPILE_LANGUAGE:CXX>:/permissive->
  $<$<COMPILE_LANGUAGE:CXX>:/fp:precise>
  $<$<AND:$<CONFIG:Release>,$<COMPILE_LANGUAGE:CXX>>:/Gy>
  $<$<AND:$<CONFIG:Release>,$<COMPILE_LANGUAGE:CXX>>:/Gw>)
target_link_libraries(JPEGsnoopNativeGUI PRIVATE "${resource_data_dir}/NativeUiResources.res" JpegsnoopNativeRuntime
  Comctl32 Comdlg32 User32 Gdi32 Shell32 Shlwapi Ole32 OleAut32 OleAcc Uuid UxTheme Advapi32)
target_link_options(JPEGsnoopNativeGUI PRIVATE /MANIFEST:EMBED
  "/MANIFESTINPUT:${CMAKE_CURRENT_SOURCE_DIR}/../../res/NativeJPEGsnoop.manifest")
set_property(TARGET JPEGsnoopNativeGUI APPEND PROPERTY LINK_DEPENDS "${resource_data_dir}/NativeUiResources.res")
set_target_properties(JPEGsnoopNativeGUI PROPERTIES
  OUTPUT_NAME JPEGsnoop
  RUNTIME_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/product"
  INTERPROCEDURAL_OPTIMIZATION_RELEASE TRUE)

# A fresh profile belongs to this exact complete executable. These are link
# options only: reference, instrumented and optimized links reuse the same
# /GL objects. Ordinary builds remain LTCG unless explicitly requested.
option(JPEGSNOOP_LINK_EVIDENCE "Retain map and actual selected-library evidence" OFF)
if(JPEGSNOOP_LINK_EVIDENCE)
  target_link_options(JPEGsnoopNativeGUI PRIVATE
    "/MAP:${CMAKE_CURRENT_BINARY_DIR}/product/JPEGsnoop.map" /VERBOSE:LIB)
endif()
set(JPEGSNOOP_PGO_MODE "OFF" CACHE STRING "OFF, INSTRUMENT or USE")
set_property(CACHE JPEGSNOOP_PGO_MODE PROPERTY STRINGS OFF INSTRUMENT USE)
set(JPEGSNOOP_PGO_DATABASE "" CACHE FILEPATH "Absolute database for this product profile")
if(NOT JPEGSNOOP_PGO_MODE MATCHES "^(OFF|INSTRUMENT|USE)$")
  message(FATAL_ERROR "Unsupported native product PGO mode")
endif()
if(NOT JPEGSNOOP_PGO_MODE STREQUAL "OFF")
  if(NOT IS_ABSOLUTE "${JPEGSNOOP_PGO_DATABASE}" OR
     JPEGSNOOP_PGO_DATABASE MATCHES "[;,\n\r]")
    message(FATAL_ERROR "PGO requires one absolute database filename")
  endif()
  if(JPEGSNOOP_PGO_MODE STREQUAL "INSTRUMENT")
    # The NOEXACT AMD64 cells completed the fixed ordinary-GUI observation.
    # This increment policy affects training probes only; a fresh profile and
    # unchanged product holdout gates still decide whether PGO is selected.
    # Keep the already completed ARM64 experiment's atomic increment policy.
    if(JPEGSNOOP_CODEC_X64 AND NOT JPEGSNOOP_CODEC_ARM64)
      set(jpegsnoop_profile_increment NOEXACT)
    elseif(JPEGSNOOP_CODEC_ARM64 AND NOT JPEGSNOOP_CODEC_X64)
      set(jpegsnoop_profile_increment EXACT)
    else()
      message(FATAL_ERROR "PGO requires one verified AMD64 or ARM64 target")
    endif()
    target_link_options(JPEGsnoopNativeGUI PRIVATE
      "$<$<CONFIG:Release>:/GENPROFILE:${jpegsnoop_profile_increment},COUNTER32,PGD=${JPEGSNOOP_PGO_DATABASE}>")
  else()
    if(NOT EXISTS "${JPEGSNOOP_PGO_DATABASE}")
      message(FATAL_ERROR "The native product training database does not exist")
    endif()
    target_link_options(JPEGsnoopNativeGUI PRIVATE
      "$<$<CONFIG:Release>:/USEPROFILE:PGD=${JPEGSNOOP_PGO_DATABASE}>")
  endif()
endif()
