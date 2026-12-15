#pragma once
// JPEGSnoop P5 portability admission. Original codec algorithms are unchanged.
// See ../PROVENANCE.json and ../patches/arm64-portability.patch.
#if defined(_M_X64) || defined(__x86_64__) || defined(__amd64__)
namespace cpv { inline constexpr char build_architecture[] = "x64"; }
#elif defined(_M_ARM64) || defined(__aarch64__)
// No x86 intrinsic object or runtime probe is compiled for ARM64.
#ifndef CPV_JPEG_FORCE_SCALAR
#define CPV_JPEG_FORCE_SCALAR 1
#endif
namespace cpv { inline constexpr char build_architecture[] = "ARM64"; }
#else
#error JPEGSnoop native codecs require an x64 or ARM64 target.
#endif
static_assert(sizeof(void*) == 8, "JPEGSnoop native codecs require 64-bit pointers");
